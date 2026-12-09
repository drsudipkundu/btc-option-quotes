"""offline self-test for nighttouch.py (no exchange). Run: BOT_HOME=<tmp> python selftest_touch.py"""
import os, sys, json, tempfile, datetime as dt
tmp = tempfile.mkdtemp(); os.makedirs(os.path.join(tmp, "state")); os.environ["BOT_HOME"] = tmp
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
json.dump(dict(max_order_btc=0.5, max_open_btc=3.0, daily_loss_usd=200), open(os.path.join(tmp, "state", "limits.json"), "w"))
import guard, nighttouch as NT
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
EXP = int(dt.datetime(2026, 12, 5, 17, 30, tzinfo=IST).timestamp())
def is_full(o, full): return o["strike"] in full
def chain(put_wings=True):
    ch = []
    for k in range(40000, 56001, 200):
        bidc = max(15.0, 600 - abs(k - 46000) * 0.15); bidp = bidc
        ch.append(dict(typ="CE", strike=k, exp=EXP, sym="C-BTC-%d-051226" % k, bid=bidc, ask=bidc + 10))
        if put_wings or k >= 43600:
            ch.append(dict(typ="PE", strike=k, exp=EXP, sym="P-BTC-%d-051226" % k, bid=bidp, ask=bidp + 10))
    return ch
class Fake:
    def __init__(self, legs, armed=True, put_wing=True):
        self.S = dict(night="2026-12-04", exp=EXP, legs=legs, full=[], next_id=100)
        self.cfg = dict(armed=True if armed else False, wing=0.04, wing_max_put=0.5, wing_max=0.5)
        self.avail = 1e6
        self.lab = "TEST"; self.msgs = []; self.opened = []; self.put_wing = put_wing; self.call_wing = True; self.wing_seen = []; self.cap_fail = False
        class CL: pass
        self.cl = CL(); self.cl.positions = lambda: {"P-BTC-46000-051226": -50, "C-BTC-54000-051226": -112}
    def _avail(self): return self.avail
    def notify(self, a, b=""): self.msgs.append(a + " | " + b)
    def save(self): pass
    def log(self, s): self.msgs.append(s)
    def hedge_ok(self, o, spot):
        self.wing_seen.append(self.cfg["wing"])
        return not ((o["typ"] == "PE" and not self.put_wing) or (o["typ"] == "CE" and not self.call_wing))
    def _night_cap(self, side, n, add=False):
        if self.cap_fail: raise guard.LimitBreach("night cap")
    def _open(self, now, spot, key, kind, side, o, qty, d, note=""):
        self.opened.append((key, kind, side, o["strike"], qty, d, self.cfg["wing"])); return dict(sym=o["sym"])
def legs():
    return [dict(id=1, set="trend", kind="main", side="CE", sym="C-BTC-54000-051226", strike=54000, qty=0.112, dir="S", t="2026-12-04T23:30:57", closed=True),
            dict(id=2, set="trend", kind="main", side="CE", sym="C-BTC-52200-051226", strike=52200, qty=0.113, dir="S", t="2026-12-05T02:40:08", closed=True),
            dict(id=3, set="extra", kind="extra", side="PE", sym="P-BTC-46000-051226", strike=46000, qty=0.05, dir="S", t="2026-12-04T23:32:34", closed=False),
            dict(id=4, set="wing", kind="wing", side="CE", sym="C-BTC-56200-051226", strike=56200, qty=0.112, dir="B", t="2026-12-04T23:31:30", closed=True)]
IND = dict(hv14=0.753, atr=2500)
def at(h, m, d=5): return dt.datetime(2026, 12, d if h < 18 else 4, h, m, tzinfo=IST)
ok = 0
def check(c, name):
    global ok
    assert c, name; ok += 1; print("ok", ok, name)
G = guard
f = Fake(legs()); r = NT.tick(f, at(1, 0), 47000, chain(), IND, G, is_full); check(not r and not f.opened, "no touch -> nothing")
f = Fake(legs()); NT.tick(f, at(4, 17), 45762.6, chain(), IND, G, is_full)
check(len(f.opened) == 2 and [x[2] for x in f.opened] == ["CE", "PE"], "opposite touch: both sides sold")
check(all(x[0] == "touch" and x[1] == "touch" and x[5] == "S" and abs(x[4] - 0.05) < 1e-9 for x in f.opened), "set/kind touch, size 0.05")
check(f.opened[0][3] == 47800 and f.opened[1][3] == 43600, "strikes 47800 / 43600 (got %s)" % [x[3] for x in f.opened])
check(all(x[6] == 0.03 for x in f.opened) and f.cfg["wing"] == 0.04, "wing 0.03 during sale, restored")
n0 = len(f.opened); NT.tick(f, at(5, 0), 44000, chain(), IND, G, is_full); check(len(f.opened) == n0, "each side once per night")
# independent sides: put protection missing -> only call sold, put waits; later protection appears -> put sold at the THEN price
f = Fake(legs(), put_wing=False); NT.tick(f, at(4, 17), 45762.6, chain(), IND, G, is_full)
check([x[2] for x in f.opened] == ["CE"] and not f.S["touch"]["PE"]["done"], "no put protection: call sold alone, put keeps watching")
m0 = len(f.msgs); NT.tick(f, at(4, 30), 45500, chain(), IND, G, is_full); check(len(f.msgs) == m0, "waiting message told only once")
f.put_wing = True; NT.tick(f, at(6, 0), 44000, chain(), IND, G, is_full)
check([x[2] for x in f.opened] == ["CE", "PE"] and f.opened[1][3] < 44000 * 0.97, "put sold later when protection appears, strike from the later price (%s)" % f.opened[1][3])
# no protection on either side -> nothing sold, both keep watching until 2 h before expiry, then stop
f = Fake(legs(), put_wing=False); f.call_wing = False; NT.tick(f, at(4, 17), 45762.6, chain(), IND, G, is_full)
check(not f.opened and f.S["touch"]["trig"] is not None, "no protection either side: nothing sold, armed")
NT.tick(f, at(15, 45), 45000, chain(), IND, G, is_full); check(not f.opened, "after 15:30 nothing")
# too late for a first touch
f = Fake(legs()); r = NT.tick(f, at(15, 45), 45000, chain(), IND, G, is_full); check(not r and not f.opened, "touch after 15:30 -> nothing")
# trend touch size and size_mult
f = Fake(legs()); NT.tick(f, at(3, 0), 52300, chain(), IND, G, is_full); check(abs(f.opened[0][4] - 0.225) < 1e-9, "trend touch size 0.225")
json.dump(dict(size_mult=0.5), open(NT.CFG_F, "w"))
f = Fake(legs()); NT.tick(f, at(3, 0), 52300, chain(), IND, G, is_full); check(abs(f.opened[0][4] - 0.112) < 1e-9, "size_mult 0.5 -> 0.112")
os.remove(NT.CFG_F)
# limits: open-total too small for both -> one side fits, other waits
json.dump(dict(max_order_btc=0.5, max_open_btc=0.162 + 0.1, daily_loss_usd=200), open(os.path.join(tmp, "state", "limits.json"), "w"))
f = Fake(legs()); NT.tick(f, at(4, 17), 45762.6, chain(), IND, G, is_full)
check(len(f.opened) == 2, "open limit checked per side (fake positions do not grow): both fit 0.262")
json.dump(dict(max_order_btc=0.5, max_open_btc=0.2, daily_loss_usd=200), open(os.path.join(tmp, "state", "limits.json"), "w"))
f = Fake(legs()); NT.tick(f, at(4, 17), 45762.6, chain(), IND, G, is_full); check(not f.opened and any("size limit" in m for m in f.msgs), "open limit -> waits, told")
json.dump(dict(max_order_btc=0.5, max_open_btc=3.0, daily_loss_usd=200), open(os.path.join(tmp, "state", "limits.json"), "w"))
f = Fake(legs()); f.cap_fail = True; NT.tick(f, at(4, 17), 45762.6, chain(), IND, G, is_full); check(not f.opened, "night cap -> waits")
f = Fake(legs(), armed=False); NT.tick(f, at(4, 17), 45762.6, chain(), IND, G, is_full); check(not f.opened, "not armed -> nothing")
f = Fake(legs()); f.S["halt"] = True; NT.tick(f, at(4, 17), 45762.6, chain(), IND, G, is_full); check(not f.opened, "halted -> nothing")
json.dump(dict(on=False), open(NT.CFG_F, "w")); f = Fake(legs()); NT.tick(f, at(4, 17), 45762.6, chain(), IND, G, is_full); check(not f.opened, "on=false -> nothing"); os.remove(NT.CFG_F)
# failed sale -> retry after 5 min, give up after 3
f = Fake(legs()); f._open = lambda *a, **k: None; NT.tick(f, at(4, 17), 45762.6, chain(), IND, G, is_full)
check(f.S["touch"]["CE"]["tries"] == 1 and not f.S["touch"]["CE"]["done"], "unfilled sale -> retry later")
# new night; touch legs never trigger
f = Fake(legs()); NT.tick(f, at(4, 17), 45762.6, chain(), IND, G, is_full); f.opened.clear()
f.S["night"] = "2026-12-05"; f.S["exp"] = EXP + 86400
f.S["legs"] = [dict(id=9, set="touch", kind="touch", side="PE", sym="x", strike=46000, qty=0.05, dir="S", t="2026-12-05T23:40:00")]
ch2 = [dict(o, exp=EXP + 86400) for o in chain()]
NT.tick(f, dt.datetime(2026, 12, 5, 23, 50, tzinfo=IST), 45000, ch2, IND, G, is_full); check(not f.opened, "touch legs do not trigger")
f.S["legs"].append(dict(id=10, set="extra", kind="extra", side="PE", sym="y", strike=45500, qty=0.05, dir="S", t="2026-12-05T23:41:00"))
NT.tick(f, dt.datetime(2026, 12, 5, 23, 55, tzinfo=IST), 45000, ch2, IND, G, is_full); check(len(f.opened) == 2, "new night -> fires again")
# 9-Dec stage 34: money check before each side
f = Fake(legs()); f.avail = None; NT.tick(f, at(4, 17), 45762.6, chain(), IND, G, is_full)
check(not f.opened and any("cannot be read" in m for m in f.msgs), "money: balance unreadable -> nothing sold, told")
f = Fake(legs()); f.avail = 0.5; NT.tick(f, at(4, 17), 45762.6, chain(), IND, G, is_full)
check(not f.opened and any("free money" in m for m in f.msgs), "money: almost none -> nothing sold, told")
f = Fake(legs()); q0 = None
f.avail = 1e6; NT.tick(f, at(4, 17), 45762.6, chain(), IND, G, is_full); full_q = f.opened[0][4]
f = Fake(legs()); f.avail = 40.0; NT.tick(f, at(4, 17), 45762.6, chain(), IND, G, is_full)
part = [x[4] for x in f.opened]
check(f.opened and all(0 < x < full_q for x in part) and not f.S["touch"]["CE"]["done"], "money: some -> each side sells only what the money covers, side stays open (%s of %.3f)" % (part, full_q))
f.avail = 1e6; f.opened.clear()
for sd in ("CE", "PE"): f.S["touch"][sd]["next"] = 0
NT.tick(f, at(4, 25), 45762.6, chain(), IND, G, is_full)
tot = {sd: round(f.S["touch"][sd]["sold"], 3) for sd in ("CE", "PE")}
check(all(abs(tot[sd] - full_q) < 1e-9 and f.S["touch"][sd]["done"] for sd in ("CE", "PE")), "money: arrives later -> the rest is sold, sides done (%s)" % tot)
json.dump(dict(money_check=False), open(NT.CFG_F, "w")); f = Fake(legs()); f.avail = None; NT.tick(f, at(4, 17), 45762.6, chain(), IND, G, is_full)
check(len(f.opened) == 2, "money_check false -> old way (no balance needed)"); os.remove(NT.CFG_F)
print("ALL %d CHECKS PASS" % ok)
