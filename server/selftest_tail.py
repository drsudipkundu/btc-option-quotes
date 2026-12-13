"""offline self-test for nighttail.py (stage 43 tail buy). No exchange. Run: python selftest_tail.py"""
import os, sys, json, math, tempfile, datetime as dt
tmp = tempfile.mkdtemp(); os.makedirs(os.path.join(tmp, "state")); os.environ["BOT_HOME"] = tmp
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nighttail as TL
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
EXP = int(dt.datetime(2026, 12, 11, 17, 30, tzinfo=IST).timestamp())
def at(h, m): return dt.datetime(2026, 12, 11 if h < 18 else 10, h, m, tzinfo=IST)
def chain(spot):
    ch = []
    for k in range(30000, 66001, 500):
        for typ in ("CE", "PE"):
            intr = max(0.0, spot - k) if typ == "CE" else max(0.0, k - spot)
            p = intr + 300 * math.exp(-abs(k - spot) / 1000.0)
            ch.append(dict(typ=typ, strike=k, exp=EXP, sym="%s-BTC-%d-111226" % (typ[0], k), bid=round(p * 0.93, 1), ask=round(p * 1.07 + 0.2, 1)))
    return ch
class Fake:
    def __init__(self):
        self.S = dict(night="2026-12-10", exp=EXP, full=[], next_id=100, legs=[
            dict(id=1, set="trend", kind="main", side="CE", sym="C-BTC-52000-111226", strike=52000, qty=1.12, dir="S", entry=10.0, t="2026-12-10T23:30:20+05:30", closed=False),
            dict(id=2, set="wing", kind="wing", side="CE", sym="C-BTC-54000-111226", strike=54000, qty=1.12, dir="B", entry=5.0, t="2026-12-10T23:30:40+05:30", closed=False, cover=1),
            dict(id=3, set="opp", kind="extra", side="PE", sym="P-BTC-42000-111226", strike=42000, qty=0.5, dir="S", entry=12.0, t="2026-12-10T23:31:00+05:30", closed=False),
            dict(id=4, set="wing", kind="wing", side="PE", sym="P-BTC-39500-111226", strike=39500, qty=0.5, dir="B", entry=5.4, t="2026-12-10T23:31:20+05:30", closed=False, cover=3)])
        self.cfg = dict(armed=True); self.lab = "TEST"; self.msgs = []; self.opened = []; self.avail = 1e6; self.capfail = False
    def _avail(self): return self.avail
    def notify(self, a, b=""): self.msgs.append(a + " | " + b)
    def save(self): pass
    def log(self, s): self.msgs.append(s)
    def _night_cap(self, side, n, add=False):
        if self.capfail: raise Exception("night cap")
    def _open(self, now, spot, key, kind, side, o, q, d, note=""):
        self.opened.append((key, kind, side, o["strike"], round(q, 3), d)); return dict(sym=o["sym"])
IND = dict(hv14=0.5)
ok = 0
def check(c, name):
    global ok
    assert c, name; ok += 1; print("ok", ok, name)
f = Fake(); r = TL.tick(f, at(3, 0), 54500, chain(54500), IND, guard=None); check(not r and not f.opened, "switch off (default): nothing")
json.dump(dict(on=True), open(TL.CFG_F, "w"))
f = Fake(); TL.tick(f, at(3, 0), 53500, chain(53500), IND); check(not f.opened, "below the last protection (54,000): nothing")
f = Fake(); ch = chain(54200); TL.tick(f, at(3, 0), 54200, ch, IND)
check(len(f.opened) == 1 and f.opened[0][2] == "CE" and f.opened[0][5] == "B" and f.opened[0][0] == "tail", "past the last protection: one CALL bought (%s)" % f.opened)
check(f.opened[0][3] == 54000, "strike nearest BTC 54,200 -> 54,000 (%s)" % f.opened[0][3])
# legs x10 so the size is above 0.001 BTC. locked = (2000 - (10-5)) x 1.12 = 2234.4 USD; prem = 11.2 + 6 - 5.6 - 2.7 = 8.9 USD
T = f.S["tail"]; ask = T["ask"]
check(abs(T["locked"] - 2234.4) < 0.01 and abs(T["prem"] - 8.9) < 0.01, "locked loss 2234.4 USD, net premium 8.9 USD (%s, %s)" % (T["locked"], T["prem"]))
qexp = TL.floor_c(min(2234.4 / max(T["em"] - ask, 0.25 * T["em"]), 0.5 * 8.9 / ask))
check(abs(f.opened[0][4] - qexp) < 1e-9, "quantity = min(locked / (move - price), 0.5 x premium / price) = %.3f (%s)" % (qexp, f.opened[0][4]))
n0 = len(f.opened); TL.tick(f, at(4, 0), 56000, chain(56000), IND); check(len(f.opened) == n0, "once per night")
f = Fake(); f.S["legs"] = [dict(l, qty=l["qty"] / 10) for l in f.S["legs"]]; TL.tick(f, at(3, 0), 54200, chain(54200), IND)
check(not f.opened and any("below 0.001" in m for m in f.msgs), "small night (premium 0.89 USD): size below 0.001 BTC -> skipped, told")
f = Fake(); f.avail = 0.0; TL.tick(f, at(3, 0), 54200, chain(54200), IND); check(not f.opened and any("skipped" in m for m in f.msgs), "no free money: skipped, told")
f = Fake(); TL.tick(f, at(16, 45), 54200, chain(54200), IND); check(not f.opened, "less than 1 h to expiry: nothing")
f = Fake(); f.capfail = True; TL.tick(f, at(3, 0), 54200, chain(54200), IND, guard=object()); check(not f.opened and any("size limit" in m for m in f.msgs), "night cap: skipped, told")
# put side
f = Fake(); TL.tick(f, at(3, 0), 39300, chain(39300), IND); check(len(f.opened) == 1 and f.opened[0][2] == "PE" and f.opened[0][3] == 39500, "falling past 39,500: PUT bought (%s)" % f.opened)
# sold leg already closed -> that side has nothing to protect
f = Fake(); f.S["legs"][0]["closed"] = True; TL.tick(f, at(3, 0), 54200, chain(54200), IND); check(not f.opened, "call side already closed: nothing")
# trigger B (money short for the next smart strangle)
f = Fake(); TL.want_b(f, "CE"); TL.tick(f, at(3, 0), 53000, chain(53000), IND)
check(len(f.opened) == 1 and f.opened[0][2] == "CE" and "paid for" in f.S["tail"]["why"], "trigger B: CALL bought before the protection is passed (%s)" % f.opened)
json.dump(dict(on=True, trig_b=False), open(TL.CFG_F, "w"))
f = Fake(); TL.want_b(f, "CE"); TL.tick(f, at(3, 0), 53000, chain(53000), IND); check(not f.opened, "trig_b off: no buy")
json.dump(dict(on=True, trig_a=False), open(TL.CFG_F, "w"))
f = Fake(); TL.tick(f, at(3, 0), 54200, chain(54200), IND); check(not f.opened, "trig_a off: no buy past protection")
json.dump(dict(on=False), open(TL.CFG_F, "w"))
f = Fake(); TL.want_b(f, "CE"); TL.tick(f, at(3, 0), 54200, chain(54200), IND); check(not f.opened, "switch off: nothing")
f = Fake(); f.cfg["armed"] = False; json.dump(dict(on=True), open(TL.CFG_F, "w")); TL.tick(f, at(3, 0), 54200, chain(54200), IND); check(not f.opened, "bot disarmed: nothing")
# ---- stage 44: profit lock + trail, optional night exit
def chain_with(sym, bid, spot=54200):
    ch = chain(spot)
    for o in ch:
        if o["sym"] == sym: o["bid"] = bid; o["ask"] = bid + 5
    return ch
class Fake2(Fake):
    def __init__(self):
        Fake.__init__(self)
        self.S["legs"].append(dict(id=9, set="tail", kind="tail", side="CE", sym="C-BTC-54000-111226", strike=54000, qty=0.01, dir="B", entry=50.0, t="2026-12-11T03:00:00+05:30", closed=False, fee=0.0))
        self.S["tail"] = dict(night="2026-12-10", done=True, told=[])
        self.closed = []; self.closed_all = []
    def _close(self, now, spot, leg, o, why):
        leg["closed"] = True; self.closed.append((leg["sym"], why)); return 1.0
    def _close_all(self, now, spot, ch, why, note):
        self.closed_all.append(why); return True
json.dump(dict(on=True), open(TL.CFG_F, "w"))
SYM = "C-BTC-54000-111226"
f = Fake2(); TL.tick(f, at(3, 5), 54200, chain_with(SYM, 80), IND); check(not f.closed and not f.S["legs"][-1].get("locked"), "stage 44: worth 80 (< 2 x 50): not locked")
TL.tick(f, at(3, 10), 54200, chain_with(SYM, 120), IND); check(f.S["legs"][-1].get("locked") and any("LOCKED" in m for m in f.msgs), "stage 44: worth 120 (>= 2 x 50): locked, told")
TL.tick(f, at(3, 15), 54200, chain_with(SYM, 300), IND); check(not f.closed and f.S["legs"][-1]["pk"] == 300, "stage 44: rises to 300: held, best 300")
TL.tick(f, at(3, 20), 54200, chain_with(SYM, 215), IND); check(not f.closed, "stage 44: 215 above the floor 210 (300 - 30 %): held")
TL.tick(f, at(3, 25), 54200, chain_with(SYM, 205), IND); check(f.closed == [(SYM, "TRAIL")] and any("sold by the trail" in m for m in f.msgs), "stage 44: 205 below 210: sold by the trail")
f = Fake2(); TL.tick(f, at(3, 5), 54200, chain_with(SYM, 120), IND); TL.tick(f, at(3, 10), 54200, chain_with(SYM, 45), IND)
check(f.closed == [(SYM, "TRAIL")], "stage 44: locked then falls under its own price: sold at the floor = its price (never a loss after lock)")
check(not f.closed_all, "stage 44: night exit off by default: nothing else closed")
json.dump(dict(on=True, exit_all="lock"), open(TL.CFG_F, "w"))
f = Fake2(); TL.tick(f, at(3, 5), 54200, chain_with(SYM, 120), IND)
check(not f.closed_all, "stage 44: exit at lock, night still in loss at market: nothing closed")
f = Fake2()
for l in f.S["legs"][:4]: l["closed"] = True; l["pnl"] = 5.0
TL.tick(f, at(3, 5), 54200, chain_with(SYM, 120), IND)
check(f.closed_all == ["TAILEXIT"] and any("NIGHT EXIT" in m for m in f.msgs), "stage 44: exit at lock and night in profit: everything closed, told")
json.dump(dict(on=True), open(TL.CFG_F, "w"))
# ---- stage 49: speed trigger (sold strike reached within spd_h hours of the sale)
json.dump(dict(on=True, trig_a=False, spd_h=6), open(TL.CFG_F, "w"))
f = Fake(); TL.tick(f, at(3, 0), 52100, chain(52100), IND)
check(len(f.opened) == 1 and f.opened[0][2] == "CE" and "fast run" in f.S["tail"]["why"], "speed: call strike 52,000 reached 3.5 h after the sale -> CALL bought (%s)" % f.opened)
f = Fake(); TL.tick(f, at(3, 0), 51900, chain(51900), IND); check(not f.opened, "speed: strike not reached -> nothing")
f = Fake(); TL.tick(f, at(6, 0), 52100, chain(52100), IND); check(not f.opened, "speed: reached 6.5 h after the sale (> 6 h) -> nothing")
f = Fake(); TL.tick(f, at(4, 0), 41900, chain(41900), IND); check(len(f.opened) == 1 and f.opened[0][2] == "PE", "speed: opposite put 42,000 reached in 4.5 h -> PUT bought (%s)" % f.opened)
json.dump(dict(on=True, trig_a=False, spd_h=0), open(TL.CFG_F, "w"))
f = Fake(); TL.tick(f, at(3, 0), 52100, chain(52100), IND); check(not f.opened, "speed off (spd_h 0): nothing")
json.dump(dict(on=True), open(TL.CFG_F, "w"))
# ---- stage 49b: DYNAMIC speed trigger (spd_z)
json.dump(dict(on=True, trig_a=False, spd_h=0, spd_z=1.5), open(TL.CFG_F, "w"))
IND2 = dict(hv14=0.40)   # normal hourly move 0.40/sqrt(252)/sqrt(24) = 0.51 %
f = Fake(); f.S["sale_spot"] = 50500.0; f.S["sale_spot_n"] = "2026-12-10"
TL.tick(f, at(3, 0), 52100, chain(52100), IND2)   # strike 52,000 is 2.97 % from 50,500 in 3.5 h: normal 0.96 % -> 3.1 x
check(len(f.opened) == 1 and "x its normal move" in f.S["tail"]["why"], "dynamic: 3 x faster than normal -> CALL bought (%s)" % f.S["tail"].get("why"))
f = Fake(); f.S["sale_spot"] = 50500.0; f.S["sale_spot_n"] = "2026-12-10"
TL.tick(f, at(3, 0), 52100, chain(52100), dict(hv14=1.5))   # wild market: normal 3.6 % in 3.5 h -> 0.8 x
check(not f.opened, "dynamic: wild market, move only 0.8 x normal -> nothing")
f = Fake(); f.S["sale_spot"] = 50500.0; f.S["sale_spot_n"] = "2026-12-09"
TL.tick(f, at(3, 0), 52100, chain(52100), IND2); check(not f.opened, "dynamic: sale price of another night -> nothing (no guess)")
json.dump(dict(on=True), open(TL.CFG_F, "w"))
print("ALL %d TAIL BUY CHECKS PASSED" % ok)
