"""offline self-test for nightsmart.py (stage 40, smart touch back leg first). No exchange.
Run: BOT_HOME=<tmp> python selftest_smart.py"""
import os, sys, json, math, tempfile, datetime as dt
tmp = tempfile.mkdtemp(); os.makedirs(os.path.join(tmp, "state")); os.environ["BOT_HOME"] = tmp
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
json.dump(dict(max_order_btc=0.5, max_open_btc=3.0, daily_loss_usd=200), open(os.path.join(tmp, "state", "limits.json"), "w"))
json.dump(dict(on=False), open(os.path.join(tmp, "state", "night_touch.json"), "w"))
json.dump(dict(mode="off"), open(os.path.join(tmp, "state", "night_l3.json"), "w"))
import guard, nightsmart as SM, nighttouch as NT
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
EXP = int(dt.datetime(2026, 12, 11, 17, 30, tzinfo=IST).timestamp())
T0 = dt.datetime(2026, 12, 10, 23, 30, tzinfo=IST)
def is_full(o, full): return o["strike"] in full
def px(typ, k, spot):
    intr = max(0.0, spot - k) if typ == "CE" else max(0.0, k - spot)
    return round(intr + 300 * math.exp(-abs(k - spot) / 1000.0), 1)
def chain(spot):
    ch = []
    for k in range(30000, 76001, 200):
        for typ in ("CE", "PE"):
            p = px(typ, k, spot)
            ch.append(dict(typ=typ, strike=k, exp=EXP, sym="%s-BTC-%d-111226" % (typ[0], k), bid=p, ask=round(p * 1.05 + 0.5, 1)))
    return ch
class Fake:
    def __init__(self, wing_fill=True):
        self.S = dict(night="2026-12-10", exp=EXP, full=[], next_id=100, sale_spot=50000.0, sale_spot_n="2026-12-10", legs=[
            dict(id=1, set="trend", kind="main", side="CE", sym="C-BTC-52000-111226", strike=52000, qty=0.112, dir="S", entry=10.0, t="2026-12-10T23:30:20+05:30", closed=False),
            dict(id=2, set="wing", kind="wing", side="CE", sym="C-BTC-54000-111226", strike=54000, qty=0.112, dir="B", entry=4.0, t="2026-12-10T23:30:40+05:30", closed=False),
            dict(id=3, set="opp", kind="extra", side="PE", sym="P-BTC-42000-111226", strike=42000, qty=0.05, dir="S", entry=12.0, t="2026-12-10T23:31:00+05:30", closed=False),
            dict(id=4, set="wing", kind="wing", side="PE", sym="P-BTC-39600-111226", strike=39600, qty=0.05, dir="B", entry=5.0, t="2026-12-10T23:31:20+05:30", closed=False)])
        self.cfg = dict(armed=True, wing=0.04, wing_max_put=0.3, wing_max=0.5)
        self.avail = 1e6; self.lab = "TEST"; self.msgs = []; self.opened = []; self.wing_fill = wing_fill; self.cap_fail = False; self.saves = 0
        class CL: pass
        self.cl = CL(); self.cl.positions = lambda: {}
    def _avail(self): return self.avail
    def notify(self, a, b=""): self.msgs.append(a + " | " + b)
    def save(self): self.saves += 1
    def log(self, s): self.msgs.append("LOG " + s)
    def hedge_ok(self, o, spot): return True
    def _night_cap(self, side, n, add=False):
        if self.cap_fail: raise guard.LimitBreach("night cap")
    def _open(self, now, spot, key, kind, side, o, qty, d, note=""):
        self.opened.append((key, kind, side, o["strike"], round(qty, 3), d, self.cfg["wing"], now))
        leg = dict(id=self.S["next_id"], set=key, kind=kind, side=side, sym=o["sym"], strike=o["strike"], qty=round(qty, 3), dir="S", entry=o["bid"], t=now.isoformat(), closed=False)
        self.S["next_id"] += 1; self.S["legs"].append(leg)
        if self.wing_fill:
            k = o["strike"] + 1600 if side == "CE" else o["strike"] - 1600
            self.S["legs"].append(dict(id=self.S["next_id"], set="wing", kind="wing", side=side, sym="W", strike=k, qty=round(qty, 3), dir="B", entry=3.0, t=now.isoformat(), closed=False))
            self.S["next_id"] += 1
        return leg
IND = dict(hv14=0.5)
ok = 0
def check(c, name):
    global ok
    assert c, name; ok += 1; print("ok", ok, name)
def run(f, path, start_min=0):
    """path: list of BTC prices, one per minute from 23:30 + start_min"""
    for i, sp in enumerate(path):
        now = T0 + dt.timedelta(minutes=start_min + i)
        NT.tick(f, now, sp, chain(sp), IND, guard, is_full, 10.0)
def ramp(a, b, n): return [a + (b - a) * i / (n - 1) for i in range(n)]
# 0. switch off by default -> nothing at all
f = Fake(); run(f, ramp(50000, 54000, 120)); check(not f.opened and "smart" not in f.S, "switch off (default): nothing")
json.dump(dict(on=True), open(SM.CFG_F, "w"))
# 1. quiet night, no touch -> not armed, nothing sold
f = Fake(); run(f, [50000 + 50 * math.sin(i / 7.0) for i in range(300)]); check(not f.opened and f.S["smart"]["side"] is None, "no touch: not armed, nothing")
# 2. touch only (52,100) and BTC stays -> armed, nothing sold (L1 not reached)
f = Fake(); run(f, ramp(50000, 52100, 60) + [52100] * 120)
check(f.S["smart"]["side"] == "CE" and not f.opened and any("armed" in m for m in f.msgs), "touch: armed, nothing sold below L1")
# 3. steady fast run up to 54,200 -> L1 reached but still speeding -> waits; then BTC flattens -> back leg (PUT) sold, full size
f = Fake(); run(f, ramp(50000, 52000, 60) + ramp(52000, 54200, 40))
check(not f.opened and any("waiting for BTC to slow" in m for m in f.msgs), "L1 reached while BTC accelerates: waits (pause)")
run(f, [54200] * 40, 100)
check(len(f.opened) == 1 and f.opened[0][2] == "PE" and f.opened[0][0] == "smart" and f.opened[0][1] == "touch" and abs(f.opened[0][4] - 0.112) < 1e-9,
      "after slowdown: back leg PUT sold, set smart / kind touch, full 0.112 (%s)" % (f.opened[:1],))
check(f.opened[0][6] == 0.03 and f.cfg["wing"] == 0.04, "own protection 3 % during the sale, normal setting restored")
check(f.opened[0][3] <= 54200 * (1 - 0.003) and f.opened[0][3] < 54200, "put strike below BTC (%s)" % f.opened[0][3])
check(any("all legs in place" in m for m in f.msgs), "recheck: sold option and its protection both in place")
check(f.S["smart"]["phase"] == 1 and not f.S["smart"]["done"], "phase 2 (trend leg) now watching")
# 4. no further run -> trend leg never sold (L3 not reached), stops 2 h before expiry
run(f, [54200] * 30, 140); n1 = len(f.opened)
check(n1 == 1, "L3 not reached: trend leg not sold")
NT.tick(f, dt.datetime(2026, 12, 11, 15, 45, tzinfo=IST), 54200, chain(54200), IND, guard, is_full, 10.0)
check(len(f.opened) == 1 and any("stopped" in m for m in f.msgs), "under 2 h to expiry: nothing more, told")
# 5. big run to L3 -> trend leg CALL sold after its own slowdown; once only
f = Fake(); run(f, ramp(50000, 52000, 60) + ramp(52000, 54200, 40) + [54200] * 40)
run(f, ramp(54200, 57600, 40), 140)
check(len(f.opened) == 1, "L3 reached while running: trend leg waits")
run(f, [57600] * 40, 180)
check(len(f.opened) == 2 and f.opened[1][2] == "CE" and f.opened[1][3] > 57600, "after slowdown: trend leg CALL sold above BTC (%s)" % (f.opened[1][3],))
check(f.S["smart"]["done"], "both phases done")
run(f, ramp(57600, 60000, 30) + [60000] * 30, 220); check(len(f.opened) == 2, "nothing more tonight")
# 6. protection not bought -> recheck reports PROTECTION SHORT
f = Fake(wing_fill=False); run(f, ramp(50000, 52000, 60) + ramp(52000, 54200, 40) + [54200] * 40)
check(len(f.opened) == 1 and any("PROTECTION SHORT" in m for m in f.msgs), "recheck: missing protection reported")
# 7. levels use only tonight's v7 protections (smart's own wings excluded)
f = Fake(); run(f, ramp(50000, 52000, 60) + ramp(52000, 54200, 40) + [54200] * 40)
lv = SM.levels(f.S["legs"], "CE", set(f.S["smart"]["ids"])); check(lv[3] == 54000 and abs(lv[2] - 52006) < 1e-6, "L1 breakeven 52006, L3 protection 54000 (%s)" % (lv,))
# 8. old touch strangle ON -> smart stays quiet
json.dump(dict(on=True), open(NT.CFG_F, "w"))
f = Fake(); f.S["legs"] = f.S["legs"]
import nighttouch
orig = nighttouch._tick_touch; nighttouch._tick_touch = lambda *a, **k: False
run(f, ramp(50000, 52000, 60) + ramp(52000, 54200, 40) + [54200] * 40)
nighttouch._tick_touch = orig
check(not f.opened, "old touch strangle on: smart does nothing")
json.dump(dict(on=False), open(NT.CFG_F, "w"))
# 9. money: covers part -> sells part, rest retried
f = Fake(); f.avail = 0.112 * 54200 * 0.03 * 1.15 * 1.1 * 0.5      # about half
run(f, ramp(50000, 52000, 60) + ramp(52000, 54200, 40) + [54200] * 40)
check(len(f.opened) >= 1 and f.opened[0][4] < 0.112 and any("free money covers" in m for m in f.msgs), "money check: part sold (%s)" % (f.opened[:1],))
f = Fake(); f.avail = 0.0; run(f, ramp(50000, 52000, 60) + ramp(52000, 54200, 40) + [54200] * 40)
check(not f.opened and any("does not cover" in m for m in f.msgs), "no free money: nothing sold, told")
# 10. size limit / night cap -> waits
f = Fake(); f.cap_fail = True; run(f, ramp(50000, 52000, 60) + ramp(52000, 54200, 40) + [54200] * 40)
check(not f.opened and any("size limit" in m for m in f.msgs), "night cap: waits, told")
# 11. touched leg bought back before L1 -> ends
f = Fake(); run(f, ramp(50000, 52100, 60)); f.S["legs"][0]["closed"] = True
run(f, ramp(52100, 54200, 40) + [54200] * 40, 60)
check(not f.opened and f.S["smart"]["done"], "sold leg already closed: ends, nothing sold")
# 12. halted / disarmed -> nothing
f = Fake(); f.cfg["armed"] = False; run(f, ramp(50000, 52000, 60) + ramp(52000, 54200, 40) + [54200] * 40)
check(not f.opened, "bot disarmed: nothing")
# 13. put side mirror: BTC falls through the sold put -> back leg is a CALL
f = Fake(); run(f, ramp(50000, 42000, 60) + ramp(42000, 39800, 40) + [39800] * 60)
check(f.S["smart"]["side"] == "PE" and len(f.opened) == 1 and f.opened[0][2] == "CE" and f.opened[0][3] > 39800, "put touched: back leg is a CALL above BTC (%s)" % (f.opened[:1],))
# ---- stage 42: trend leg waits after the back leg (default 30 min; 60 used here so the wait is visible on this path)
PATH42 = ramp(50000, 52000, 60) + ramp(52000, 54200, 40) + [54200] * 20 + ramp(54200, 58000, 6) + [58000] * 25   # back ~min 104, L3 + slow ~min 145
json.dump(dict(on=True, trend_gap_min=60), open(SM.CFG_F, "w"))
f = Fake(); run(f, PATH42)
tb = f.S["smart"].get("t_back"); check(tb and len(f.opened) == 1 and any("waits 60 min" in m for m in f.msgs), "stage 42: L3 + slowdown inside the wait -> trend leg waits, told")
run(f, [58000] * 30, len(PATH42))
check(len(f.opened) == 2 and f.opened[1][2] == "CE" and (f.opened[1][7].timestamp() - tb) >= 3600, "stage 42: trend leg sold once the wait is over")
json.dump(dict(on=True, trend_gap_min=0), open(SM.CFG_F, "w"))
f = Fake(); run(f, PATH42)
check(len(f.opened) == 2, "stage 42: trend_gap_min 0 = stage 40 behaviour (sold at once)")
json.dump(dict(on=True), open(SM.CFG_F, "w"))
check(SM.scfg()["trend_gap_min"] == 30, "stage 42: default wait 30 min")
# ---- stage 41: smart THIRD LEG (own switch night_smart3.json, default off)
json.dump(dict(on=True), open(SM.CFG_F, "w"))
BIG = ramp(50000, 52000, 60) + ramp(52000, 54200, 40) + [54200] * 40 + ramp(54200, 57600, 40) + [57600] * 40
f = Fake(); run(f, BIG + ramp(57600, 66000, 60) + [66000] * 60)
check(len(f.opened) == 2 and "smart3" not in f.S, "third leg switch off (default): nothing beyond the smart touch")
json.dump(dict(on=True), open(SM.CFG3_F, "w"))
f = Fake(); run(f, BIG)
check(len(f.opened) == 2 and (f.S.get("smart3") or {}).get("side") is None, "third leg: not armed before a smart-touch strike is touched")
tk = f.opened[1][3]
run(f, ramp(57600, tk + 100, 20), 220)
check(f.S["smart3"]["side"] == "CE" and len(f.opened) == 2, "third leg armed when BTC touches the smart-touch call %d" % tk)
lv = SM.levels(f.S["legs"], "CE", set(), lambda l: l.get("set") == "smart" and l.get("kind") == "touch", lambda l: l.get("id") in set(f.S["smart"]["ids"]))
check(lv and abs(lv[1] - tk) < 1e-6 and lv[3] == tk + 1600, "third leg levels from the smart-touch call and its own protection (%s)" % (lv,))
run(f, ramp(tk + 100, tk + 2600, 30) + [tk + 2600] * 40, 240)
check(len(f.opened) == 3 and f.opened[2][0] == "smart3" and f.opened[2][2] == "PE", "third leg back leg (PUT) sold with set smart3 (%s)" % (f.opened[2:],))
run(f, ramp(tk + 2600, tk + 6000, 40) + [tk + 6000] * 40, 310)
check(len(f.opened) == 4 and f.opened[3][0] == "smart3" and f.opened[3][2] == "CE" and f.S["smart3"]["done"], "third leg trend leg (CALL) sold at its L3 after slowdown (%s)" % (f.opened[3:],))
# old third leg on -> smart third leg quiet
json.dump(dict(mode="on"), open(os.path.join(tmp, "state", "night_l3.json"), "w"))
import nightl3; orig3 = nightl3.tick; nightl3.tick = lambda *a, **k: False
f = Fake(); run(f, BIG + ramp(57600, 66000, 60) + [66000] * 60)
nightl3.tick = orig3
check(len(f.opened) == 2 and (f.S.get("smart3") or {}).get("side") is None, "old third leg on: smart third leg does nothing")
json.dump(dict(mode="off"), open(os.path.join(tmp, "state", "night_l3.json"), "w"))
# smart touch trend leg not sold -> third leg never arms
f = Fake(); run(f, ramp(50000, 52000, 60) + ramp(52000, 54200, 40) + [54200] * 120)
check(len(f.opened) == 1 and "smart3" not in f.S, "smart touch trend leg not sold: third leg not armed")
json.dump(dict(on=False), open(SM.CFG3_F, "w"))
# 14. switch off again -> nothing new
json.dump(dict(on=False), open(SM.CFG_F, "w"))
f = Fake(); run(f, ramp(50000, 52000, 60) + ramp(52000, 54200, 40) + [54200] * 40); check(not f.opened, "switch off: nothing")
print("ALL %d SMART TOUCH CHECKS PASSED" % ok)
