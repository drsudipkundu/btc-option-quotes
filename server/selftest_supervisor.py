"""offline self-test for supervisor.py (fake readings, no network, no Telegram/email)"""
import os, sys, json, tempfile, datetime as dt
TMP = tempfile.mkdtemp(); os.makedirs(os.path.join(TMP, "state")); os.environ["BOT_HOME"] = TMP
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import supervisor as SV
IST = SV.IST
ok = 0


def check(c, name, detail=""):
    global ok
    assert c, "%s %s" % (name, detail); ok += 1; print("ok", ok, name)


class Fake(SV.Env):
    def __init__(self, now, S, pos=None, orders=None, spot=60000, active=True, mage=30, lim=None, paused=False, cfg=None):
        self._now, self._S, self._pos, self._ord, self._spot = now, S, pos, orders or [], spot
        self._act, self._mage, self._lim, self._pz = active, mage, lim, paused
        self._cfg = cfg or dict(armed=True, wing=0.04)
    def now(self): return self._now
    def state(self): return self._S
    def cfg(self): return self._cfg
    def service_active(self, n): return self._act
    def margin_log_age(self): return self._mage
    def limits_mtime(self): return self._lim if self._lim is not None else self._now.timestamp()
    def paused(self): return self._pz
    def positions(self): return self._pos if self._pos is not None else SV.expected(self._S)
    def open_orders(self): return self._ord
    def spot(self): return self._spot


def T(h, m, day=6):
    return dt.datetime(2026, 12, day, h, m, tzinfo=IST)


def leg(i, side, k, d, kind, q, e, t, cover=None):
    l = dict(id=i, side=side, strike=float(k), sym="%s-BTC-%d-071226" % ("C" if side == "CE" else "P", k), dir=d, kind=kind, qty=q, entry=e,
             t=t.isoformat(), closed=False)
    if cover: l["cover"] = cover
    return l


def run(E, st=None):
    st = st if st is not None else {}
    return SV.run_checks(E, st), st


EXP = T(17, 30, 7).timestamp()
sold = leg(1, "CE", 63000, "S", "main", 0.05, 20.0, T(23, 31))
wing = leg(2, "CE", 65400, "B", "wing", 0.05, 6.0, T(23, 32), cover=1)
good = dict(night="2026-12-06", exp=EXP, legs=[sold, wing], fired=["trend"])
tp = [dict(product_symbol=sold["sym"], side="buy")]
# all fine at 01:00
P, _ = run(Fake(T(1, 0, 7), good, orders=tp))
check(P == {}, "healthy night: no problem", P)
# S1 down / frozen
P, _ = run(Fake(T(1, 0, 7), good, orders=tp, active=False)); check("S1-down" in P, "bot not running reported")
P, _ = run(Fake(T(1, 0, 7), good, orders=tp, mage=400)); check("S1-frozen" in P, "frozen bot reported")
P, _ = run(Fake(T(23, 32), good, orders=tp, mage=50000)); check("S1-frozen" not in P, "9-Dec grace: sale 2 min ago and an old margin log -> not called frozen")
P, _ = run(Fake(T(23, 37), good, orders=tp, mage=50000)); check("S1-frozen" in P, "9-Dec grace: still old 7 min after the sale -> frozen reported")
# S2 mismatch only on the 2nd look
st = {}
P, st = run(Fake(T(1, 0, 7), good, orders=tp, pos={sold["sym"]: -40, wing["sym"]: 50}), st); check("S2-mismatch" not in P, "first mismatch look: wait")
P, st = run(Fake(T(1, 1, 7), good, orders=tp, pos={sold["sym"]: -40, wing["sym"]: 50}), st); check("S2-mismatch" in P, "second look: mismatch reported", P.get("S2-mismatch"))
# S3 sizing not written after 23:20
P, _ = run(Fake(T(23, 26), dict(good, night="2026-12-05"), orders=tp, lim=T(18, 0).timestamp())); check("S3-size" in P, "sizing not run reported")
# S4 unprotected 10 min after the sale
bare = dict(good, legs=[sold])
P, _ = run(Fake(T(23, 45), bare, orders=tp)); check("S4-1" in P, "unprotected sold leg reported")
P, _ = run(Fake(T(23, 35), bare, orders=tp)); check("S4-1" not in P, "within 10 min: not yet")
# S5 decision did not run / reasons
P, _ = run(Fake(T(23, 45), dict(good, night="2026-12-05", legs=[]), orders=[])); check("S5-nodecision" in P, "23:30 decision missing reported")
P, _ = run(Fake(T(23, 45), dict(good, night="2026-12-05", legs=[]), orders=[], paused=True)); check("S5-nodecision" not in P, "paused: no problem")
# S6 / S7 after 02:40
S67 = dict(good, oppf=dict(night="2026-12-06", done=False, sold=0.0, Q=0.025), v7=dict(night="2026-12-06", dead=False, sold=0.05, Q=0.1))
P, _ = run(Fake(T(2, 45, 7), S67, orders=tp)); check("S6-oppf" in P and "S7-v7" in P, "opposite / v7 not finished reported")
P, _ = run(Fake(T(2, 45, 7), dict(S67, oppf=dict(night="2026-12-06", done=True), v7=dict(night="2026-12-06", dead=True, sold=0.05, Q=0.1)), orders=tp)); check("S6-oppf" not in P and "S7-v7" not in P, "finished: fine")
# S8 touch without strangle after 5 min (old touch strangle switched on for these checks)
json.dump(dict(on=True), open(os.path.join(TMP, "state", "night_touch.json"), "w"))
st = {}
P, st = run(Fake(T(3, 0, 7), good, orders=tp, spot=63100), st); check("S8-1" not in P, "touch just seen: wait 5 min")
P, st = run(Fake(T(3, 6, 7), good, orders=tp, spot=63100), st); check("S8-1" in P, "touch, no strangle after 5 min: reported")
P, _ = run(Fake(T(3, 6, 7), dict(good, touch=dict(night="2026-12-06", trig={"sym": "x"})), orders=tp, spot=63100)); check("S8-1" not in P, "strangle armed: fine")
# 11-Dec-2026: smart touch on, old off -> S8 watches the smart touch; neither on -> no S8
json.dump(dict(on=False), open(os.path.join(TMP, "state", "night_touch.json"), "w"))
json.dump(dict(on=True), open(os.path.join(TMP, "state", "night_smart.json"), "w"))
P, st2 = run(Fake(T(3, 0, 7), good, orders=tp, spot=63100)); P, st2 = run(Fake(T(3, 6, 7), good, orders=tp, spot=63100), st2)
check("S8-1" in P and "smart touch" in P["S8-1"], "smart touch on, not armed after 5 min: reported as smart touch")
P, _ = run(Fake(T(3, 6, 7), dict(good, smart=dict(night="2026-12-06", side="CE")), orders=tp, spot=63100), st2); check("S8-1" not in P, "smart touch armed: fine")
json.dump(dict(on=False), open(os.path.join(TMP, "state", "night_smart.json"), "w"))
P, st3 = run(Fake(T(3, 0, 7), good, orders=tp, spot=63100)); P, st3 = run(Fake(T(3, 6, 7), good, orders=tp, spot=63100), st3)
check("S8-1" not in P, "no touch rule on: no S8 alarm")
# S9 no resting buy-back
P, _ = run(Fake(T(1, 0, 7), good, orders=[])); check("S9-1" in P, "missing resting buy-back reported")
# S10 no-profit pair still open after 02:35
npS = dict(good, legs=[sold, dict(wing, entry=21.0)])
P, _ = run(Fake(T(1, 0, 7), npS, orders=tp)); check("S10-1" not in P, "no-profit pair before 02:30: allowed")
P, _ = run(Fake(T(2, 45, 7), npS, orders=tp)); check("S10-1" in P, "no-profit pair after 02:35 reported")
# S11 new sale under a halt
st = {"legs_seen": [1]}
new = leg(5, "CE", 63400, "S", "main", 0.01, 15.0, T(1, 0, 7))
P, st = run(Fake(T(1, 1, 7), dict(good, halt="mismatch", legs=[sold, wing, new, leg(6, "CE", 65800, "B", "wing", 0.01, 3.0, T(1, 0, 7), 5)]), orders=tp + [dict(product_symbol=new["sym"], side="buy")]), st)
check("S11-5" in P, "new sale during a halt reported")
# S12 exit not done, S13 not flat
P, _ = run(Fake(T(17, 27, 7), good, orders=tp)); check("S12-exit" in P, "17:20 exit missing reported")
P, _ = run(Fake(T(17, 45, 7), dict(good, legs=[]), pos={"C-BTC-63000-071226": -50})); check("S13-flat" in P and "S2-mismatch" not in P or "S13-flat" in P, "not flat after expiry reported")
# main(): message once, cleared once, summary at 17:45
sent = []
snd = lambda s, b: sent.append(s)
SV.main(Fake(T(1, 0, 7), good, orders=[]), snd)
SV.main(Fake(T(1, 1, 7), good, orders=[]), snd)
check(sum("PROBLEM S9" in s for s in sent) == 1, "problem sent once", sent)
SV.main(Fake(T(1, 2, 7), good, orders=tp), snd)
check(any("cleared S9" in s for s in sent), "cleared message sent")
SV.main(Fake(T(17, 46, 7), dict(good, legs=[]), orders=[]), snd)
check(any(s.startswith("night report") for s in sent), "night report sent at 17:45")
json.dump(dict(on=False), open(SV.CFG_F, "w")); n0 = len(sent)
SV.main(Fake(T(1, 0, 7), good, orders=[]), snd); check(len(sent) == n0, "switched off: silent")
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "supervisor.py")).read()
check(".place(" not in src and ".cancel(" not in src and '"POST"' not in src and '"DELETE"' not in src, "report-only: no order code in supervisor.py")
print("ALL %d CHECKS PASS" % ok)
