"""offline self-test for oppfirst.py (no exchange). Run: python selftest_oppfirst.py"""
import os, sys, json, tempfile, datetime as dt, time
tmp = tempfile.mkdtemp(); os.makedirs(os.path.join(tmp, "state")); os.environ["BOT_HOME"] = tmp
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
# 8-Dec-2026: this unit test covers the 5-Dec path (pair/keep off); the chain-aware pair is tested in selftest_pair.py
json.dump(dict(pair=False, keep=False), open(os.path.join(tmp, "state", "night_oppfirst.json"), "w"))
import oppfirst as OF
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
C = 0.001
class Fake:
    def __init__(self, wing_avail=50, sell_fill=1.0):
        self.S = dict(night="2026-12-05", exp=1, legs=[], full=[], next_id=100)
        self.cfg = dict(armed=True)
        self.lab = "T"; self.msgs = []; self.wing_avail = wing_avail; self.sell_fill = sell_fill; self.wing_calls = []; self.opens = []
    def notify(self, a, b=""): self.msgs.append(a)
    def save(self): pass
    def log(self, s): pass
    def _buy_wings(self, now, spot, sold):
        for s in sold:
            want = int(round(s["qty"] / C)); f = min(want, self.wing_avail); self.wing_calls.append((s["strike"], want, s["entry"]))
            if want > f: self.notify("T HEDGE NOT COMPLETE for x")
            if f:
                self.wing_avail -= f
                self.S["legs"].append(dict(id=self.S["next_id"], set="wing", kind="wing", side=s["side"], sym="W", strike=s["strike"] - 2000, qty=round(f * C, 3), dir="B", closed=False, cover=s["id"]))
                self.S["next_id"] += 1
    def _open(self, now, spot, key, kind, side, o, qty, d, note=""):
        # _open must not buy protection again: the module disables _buy_wings during the sale
        self._buy_wings(now, spot, [])
        n = int(round(qty / C * self.sell_fill)); self.opens.append((o["strike"], qty))
        if not n: return None
        leg = dict(id=self.S["next_id"], set=key, kind=kind, side=side, sym=o["sym"], strike=o["strike"], qty=round(n * C, 3), dir="S", closed=False)
        self.S["next_id"] += 1; self.S["legs"].append(leg); return leg
P = dict(key="extra", kind="extra", side="PE", pk="m")
O = dict(typ="PE", strike=46000, sym="P-46000", bid=187.0, exp=1)
now = dt.datetime(2026, 12, 5, 23, 31, tzinfo=IST)
ok = 0
def check(c, name):
    global ok
    assert c, name; ok += 1; print("ok", ok, name)
# full protection -> full sale, wings point at the sold leg, no second protection buy
f = Fake(wing_avail=100); OF.start(f, now, 50000, [], {}, P, O, 0.05, "")
check([l["qty"] for l in f.S["legs"] if l["dir"] == "S"] == [0.05], "protected 50 -> sold 50")
sold = [l for l in f.S["legs"] if l["dir"] == "S"][0]
check(all(l["cover"] == sold["id"] for l in f.S["legs"] if l["kind"] == "wing"), "protection re-pointed at the sold leg")
check(len(f.wing_calls) == 1 and f.wing_calls[0] == (46000, 50, 187.0), "protection bought once, before the sale, limit from the bid")
check(f.S["oppf"]["done"] and any("fully protected" in m for m in f.msgs), "done + told")
check(not any("HEDGE NOT COMPLETE" in m for m in f.msgs), "no HEDGE NOT COMPLETE mail")
# no protection -> nothing sold, waits, told once
f = Fake(wing_avail=0); OF.start(f, now, 50000, [], {}, P, O, 0.05, "")
check(not [l for l in f.S["legs"] if l["dir"] == "S"] and not f.opens, "no protection -> nothing sold")
check(not f.S["oppf"]["done"] and sum("waiting" in m for m in f.msgs) == 1, "waiting, told once")
# partial protection 20 -> sell 20; later 30 more appears -> sell 30
f = Fake(wing_avail=20); OF.start(f, now, 50000, [], {}, P, O, 0.05, "")
check(abs(f.S["oppf"]["sold"] - 0.02) < 1e-9, "20 protected -> 20 sold (lot by lot)")
f.wing_avail = 100; f.S["oppf"]["next"] = 0
import nightlogic as NL
NL.make_picks = lambda spot, hv, ch, full, far=True: {"pe_m": 45000}
NL.find = lambda ch, side, k: dict(typ="PE", strike=45000, sym="P-45000", bid=150.0, exp=1)
OF.tick(f, dt.datetime(2026, 12, 6, 0, 10, tzinfo=IST), 49000, [], dict(hv14=0.7))
check(abs(f.S["oppf"]["sold"] - 0.05) < 1e-9 and f.S["oppf"]["done"], "later try: rest 30 sold, new strike from the price now")
check(f.wing_calls[-1] == (45000, 30, 150.0), "later protection only for the missing 30, at the new strike")
# retry timer respected
f = Fake(wing_avail=0); OF.start(f, now, 50000, [], {}, P, O, 0.05, "")
n = len(f.wing_calls); OF.tick(f, dt.datetime(2026, 12, 6, 0, 0, tzinfo=IST), 49000, [], dict(hv14=0.7)); check(len(f.wing_calls) == n, "no retry before 5 min")
# window ends at 02:30 -> rest not sold, told
f.S["oppf"]["next"] = 0
OF.tick(f, dt.datetime(2026, 12, 6, 2, 31, tzinfo=IST), 49000, [], dict(hv14=0.7))
check(f.S["oppf"]["done"] and len(f.wing_calls) == n and any("OPPOSITE LEG: 0.000" in m for m in f.msgs), "after 02:30: stop, rest not sold, told")
# sale fills less than protection -> spare protection reused next try (no new protection bought)
f = Fake(wing_avail=50, sell_fill=0.4); OF.start(f, now, 50000, [], {}, P, O, 0.05, "")
check(abs(f.S["oppf"]["sold"] - 0.02) < 1e-9, "sale filled 20 of 50")
f.sell_fill = 1.0; f.S["oppf"]["next"] = 0; nw = len(f.wing_calls)
OF.tick(f, dt.datetime(2026, 12, 6, 0, 10, tzinfo=IST), 49000, [], dict(hv14=0.7))
check(len(f.wing_calls) == nw and abs(f.S["oppf"]["sold"] - 0.05) < 1e-9, "spare protection used for the rest, none bought")
# not armed / halt / stopped / off
f = Fake(wing_avail=100); f.cfg["armed"] = False; OF.start(f, now, 50000, [], {}, P, O, 0.05, ""); check(not f.wing_calls, "not armed -> nothing")
f = Fake(wing_avail=100); f.S["halt"] = True; OF.start(f, now, 50000, [], {}, P, O, 0.05, ""); check(not f.wing_calls, "halt -> nothing")
f = Fake(wing_avail=0); OF.start(f, now, 50000, [], {}, P, O, 0.05, ""); f.S["oppf"]["next"] = 0; n = len(f.wing_calls)
OF.tick(f, dt.datetime(2026, 12, 6, 0, 10, tzinfo=IST), 49000, [], dict(hv14=0.7), stopped=True); check(len(f.wing_calls) == n, "stopped -> no retry")
json.dump(dict(on=False), open(OF.CFG_F, "w")); check(not OF.on(), "on=false read"); os.remove(OF.CFG_F); check(OF.on(), "default on")
# low bid -> nothing
f = Fake(wing_avail=100); OF.start(f, now, 50000, [], {}, P, dict(O, bid=5.0), 0.05, ""); check(not f.wing_calls, "bid below floor -> nothing")
# new night -> old state ignored
f = Fake(wing_avail=0); OF.start(f, now, 50000, [], {}, P, O, 0.05, ""); f.S["night"] = "2026-12-06"; f.S["oppf"]["next"] = 0
check(OF.tick(f, dt.datetime(2026, 12, 7, 0, 10, tzinfo=IST), 49000, [], dict(hv14=0.7)) is False, "other night's state ignored")
check(not hasattr(f.__dict__, "_buy_wings") and "_buy_wings" not in f.__dict__, "_buy_wings restored after the sale")
print("ALL %d CHECKS PASS" % ok)
