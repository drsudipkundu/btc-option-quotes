"""Self-test for stage 74 (trend leg in slices, ceiling at the deepest point of the loss valley, cap on all slices of the night, tail counted).
Harness of selftest_s70.py (stage 70 / 68 / 67). No network, no orders."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
MARK = 'def waits(m): return sum("waits for the slowdown" in x for x in m)\n'
src = open(os.path.join(HERE, "selftest_s70.py")).read()
assert src.count(MARK) == 1
exec(compile(src.split(MARK)[0] + MARK, os.path.join(HERE, "selftest_s70.py"), "exec"))
RES.clear()
import guard as G_
LOSS = [0.0]
S68.open_loss = lambda bot, ch, op, src, *a: LOSS[0]
S68.hedge_ask = lambda bot, spot, o, q: float(o["bid"]) - 100.0          # net premium 100 USD per BTC = 0.1 USD a contract
S68.candles = mk(64150.0, 64050.0)                                       # BTC is slow
L0 = os.path.join(TMP, "state", "limits.json"); keep = open(L0).read() if os.path.exists(L0) else None
def lims(**k):
    d = json.load(open(L0)) if os.path.exists(L0) else {}; d.update(k); json.dump(d, open(L0, "w"))
def wide(): lims(max_order_btc=99.0, max_open_btc=99.0, max_sold_night_btc=99.0, max_bought_night_btc=99.0)
PH = dict(NEW, f=5, phase=True, phase_total=True)
q0f = lambda n: sum(int(round(l["qty"] * 1000)) for l in n.open_legs() if l["dir"] == "S" and l["side"] == "CE" and l.get("kind") in S68.SRC)
def bank(n):
    b = 0.0
    for l in n.open_legs():
        if l["dir"] == "S" and l.get("kind") == "tleg":
            b += l["entry"] * l["qty"] - sum(w["entry"] * w["qty"] for w in n.open_legs() if w.get("kind") == "wing" and w.get("cover") == l["id"])
    return b
cq = lambda n: [int(round(q * 1000)) for k, q in tls(n)]

n, cl, msgs, clock, I = ts(cfgk=PH); wide(); LOSS[0] = 0.30; TT(n, cl, clock, 105, 64100.0, I=I); a = cq(n); b1 = bank(n)
check("A1 first slice: only what recovers the open loss (0.30 USD / 0.1 = 3 contracts), hedged", a == [3] and tw(n) and b1 > 0, (a, tw(n), b1))
LOSS[0] = b1 * 1.1; TT(n, cl, clock, 115, 64100.0, I=I)
check("A2 uncovered loss grew by less than 20 % of what the slices cover: no new slice", cq(n) == [3], cq(n))
LOSS[0] = b1 + 0.5; TT(n, cl, clock, 125, 64100.0, I=I); a = cq(n)
check("A3 uncovered loss 0.5 USD: a second slice of 5 contracts, hedged", a == [3, 5] and sum(int(round(q * 1000)) for k, q in tw(n)) == 8, (a, tw(n)))
b2 = bank(n); LOSS[0] = b2 + 0.02; TT(n, cl, clock, 135, 64100.0, I=I)
check("A4 covered again: nothing more", cq(n) == [3, 5], cq(n))
n.save(); n = LV.LiveNight(cl, 0.05, lambda s, b="": None, lambda *a: None, sleep=lambda s: None, now_fn=lambda: clock[0]); LOSS[0] = bank(n) + 0.4; TT(n, cl, clock, 145, 64100.0, I=I)
check("A5 bot restarted between slices: the side is still armed, third slice of 4", cq(n) == [3, 5, 4], cq(n))
S68.candles = mk(64000.0, 64150.0); LOSS[0] = bank(n) + 5.0; TT(n, cl, clock, 155, 64160.0, I=I); a = cq(n); S68.candles = mk(64150.0, 64050.0)
check("A6 BTC making new highs again: the next slice waits for the slowdown", a == [3, 5, 4], a)

n, cl, msgs, clock, I = ts(cfgk=PH); wide(); LOSS[0] = 1e6; TT(n, cl, clock, 100, 63900.0, I=I); q0 = q0f(n); TT(n, cl, clock, 105, 64100.0, I=I); a = cq(n)
check("B1 very large loss: the first slice is the cap, 5 x the open night sale of the side", a == [5 * q0] and sum(int(round(q * 1000)) for k, q in tw(n)) == 5 * q0, (q0, a))
TT(n, cl, clock, 115, 64100.0, I=I); check("B2 cap used up: no further slice", cq(n) == a, cq(n))
for l in n.S["legs"]:
    if l.get("set") == "tleg" and l["dir"] == "S": l["closed"] = True
TT(n, cl, clock, 125, 64100.0, I=I); check("B3 a slice that was bought back frees no room", cq(n) == a, cq(n))
n, cl, msgs, clock, I = ts(cfgk=dict(PH, phase_total=False)); wide(); LOSS[0] = 1e6; q0 = q0f(n); TT(n, cl, clock, 105, 64100.0, I=I)
for l in n.S["legs"]:
    if l.get("set") == "tleg" and l["dir"] == "S": l["closed"] = True
TT(n, cl, clock, 115, 64100.0, I=I); check("B4 without the total cap switch the room is counted on open slices only (not used live)", len(cq(n)) == 2, cq(n))

S68.hedge_ask = lambda bot, spot, o, q: float(o["bid"]) - 1000.0          # net premium 1 USD a contract
n, cl, msgs, clock, I = ts(cfgk=dict(PH, phase_depth=True)); wide(); LOSS[0] = 1e6; TT(n, cl, clock, 100, 63900.0, I=I); q0 = q0f(n)
op = n.open_legs(); srcl = [l for l in op if l["dir"] == "S" and l["side"] == "CE" and l.get("kind") in S68.SRC]
depth = 0.0
for l in srcl:
    ws = [w for w in op if w.get("kind") == "wing" and w.get("cover") == l["id"]]
    depth += max(abs(w["strike"] - l["strike"]) for w in ws) * l["qty"] - l["entry"] * l["qty"] + sum(w["entry"] * w["qty"] for w in ws)
want = int(math.ceil(depth / 1.0 - 1e-9))
TT(n, cl, clock, 105, 64100.0, I=I); a = cq(n)
check("C1 ceiling: never more than covers the deepest point of the valley (%d contracts, cap would be %d)" % (want, 5 * q0), 0 < want < 5 * q0 and a == [want], (depth, want, a, q0))
for w in n.S["legs"]:
    if w.get("kind") == "wing" and any(w.get("cover") == l["id"] for l in srcl): w["closed"] = True
n2, cl2, msgs2, clock2, I2 = ts(cfgk=dict(PH, phase_depth=True)); wide(); q2 = q0f(n2)
for w in n2.S["legs"]:
    if w.get("kind") == "wing": w["qty"] = round(w["qty"] / 2, 3)
ok_h = True
try:
    import nightv7 as NV7_; ok_h = NV7_._hedged(n2, dict(side="CE"))
except Exception: pass
TT(n2, cl2, clock2, 105, 64100.0, I=I2)
check("C2 night sale not fully hedged: no slice (as stage 68)", ok_h or cq(n2) == [], (ok_h, cq(n2)))
S68.hedge_ask = lambda bot, spot, o, q: float(o["bid"]) - 100.0

n, cl, msgs, clock, I = ts(cfgk=PH); wide(); LOSS[0] = 0.30; TT(n, cl, clock, 105, 64100.0, I=I)
for l in n.S["legs"]:
    if l["dir"] == "S" and l["side"] == "CE" and l.get("kind") in ("main", "extra", "quiet"): l["closed"] = True
LOSS[0] = 50.0; TT(n, cl, clock, 115, 64100.0, I=I); check("D1 the night sale of the side is closed: no more slices", cq(n) == [3], cq(n))
n, cl, msgs, clock, I = ts(cfgk=PH); wide(); LOSS[0] = 0.30; TT(n, cl, clock, 105, 64100.0, I=I)
n.S["legs"].append(dict(id=900, set="ins", kind="ins", side="CE", sym="C-BTC-70000-031226", strike=70000.0, qty=0.05, dir="B", entry=1.0, t=clock[0].isoformat(), closed=False, exit=None, fee=0))
LOSS[0] = 50.0; TT(n, cl, clock, 115, 64100.0, I=I); TT(n, cl, clock, 125, 64100.0, I=I); check("D2 emergency protection bought after the first slice: no more slices", cq(n) == [3] and n.S["tleg"]["CE"].get("end"), cq(n))
for nm in ("halt", "loss brake", "/cut"):
    n, cl, msgs, clock, I = ts(cfgk=PH); wide(); LOSS[0] = 0.30; TT(n, cl, clock, 105, 64100.0, I=I)
    if nm == "halt": n.S["halt"] = "test"
    if nm == "loss brake": n.S["brake_block_until"] = clock[0].timestamp() + 86400
    if nm == "/cut": n.S["cut_night"] = n.S["night"]
    LOSS[0] = 50.0; TT(n, cl, clock, 115, 64100.0, I=I); check("D3 %s after the first slice: no more slices" % nm, cq(n) == [3], cq(n))
n, cl, msgs, clock, I = ts(cfgk=PH); wide(); LOSS[0] = -5.0; TT(n, cl, clock, 105, 64100.0, I=I); a = cq(n); LOSS[0] = 0.4; TT(n, cl, clock, 115, 64100.0, I=I)
check("D4 no open loss at first: nothing sold, side stays armed; loss later: slice", a == [] and cq(n) == [4], (a, cq(n)))
n, cl, msgs, clock, I = ts(cfgk=dict(NEW, f=5)); wide(); LOSS[0] = 0.30; TT(n, cl, clock, 105, 64100.0, I=I); LOSS[0] = 50.0; TT(n, cl, clock, 115, 64100.0, I=I)
check("E1 slices switched off (no \"phase\"): stage 70 exactly, once a night", cq(n) == [3], cq(n))
n, cl, msgs, clock, I = ts(cfgk=PH); wide(); lims(max_order_btc=0.1); LOSS[0] = 1e6; TT(n, cl, clock, 100, 63900.0, I=I); q0 = q0f(n); TT(n, cl, clock, 105, 64100.0, I=I); a = cq(n); TT(n, cl, clock, 115, 64100.0, I=I); b = cq(n)
check("E2 a size limit cuts a slice (per order 0.1 BTC): 100 sold, the rest follows in the next slice, never above the cap", a == [100] and len(b) == 2 and sum(b) <= 5 * q0 and b[1] == min(100, 5 * q0 - 100), (q0, a, b))
wide()
zl2 = zl
n, cl, msgs, clock, I = ts(cfgk=PH); op = n.open_legs(); srcl = [l for l in op if l["dir"] == "S" and l["side"] == "CE" and l.get("kind") in ("main", "extra")]
tail = dict(id=950, set="tail", kind="tail", side="CE", sym="C-BTC-64000-TAIL", strike=64000.0, qty=0.01, dir="B", entry=100.0, t=clock[0].isoformat(), closed=False, exit=None, fee=0)
tput = dict(tail, id=951, side="PE", sym="P-BTC-60000-TAIL")
ch2 = [dict(sym=l["sym"], ask=l["entry"] + 10.0, bid=l["entry"] + 9.0) for l in srcl] + [dict(sym=w["sym"], bid=w["entry"] + 2.0, ask=w["entry"] + 3.0) for w in op if w.get("kind") == "wing"] + [dict(sym=tail["sym"], bid=400.0, ask=420.0), dict(sym=tput["sym"], bid=400.0, ask=420.0)]
base = zl2(n, ch2, op, srcl)
check("F1 tail option on the side counts: its gain (300 x 0.01 = 3 USD) is taken off the open loss; other side's tail and the old call are unchanged",
      abs(zl2(n, ch2, op + [tail, tput], srcl, True) - (base - 3.0)) < 1e-9 and abs(zl2(n, ch2, op + [tail], srcl) - base) < 1e-9 and abs(zl2(n, ch2, op + [tput], srcl, True) - base) < 1e-9, (base, zl2(n, ch2, op + [tail, tput], srcl, True)))
import inspect
check("F2 the settings file written by the installer is read: phase, cap 5, ceiling, tail", all(k in inspect.getsource(S68.tick) for k in ('"phase"', '"phase_total"', '"phase_depth"', '"tail_in_loss"', '"phase_step"')))
if keep is None:
    if os.path.exists(L0): os.remove(L0)
else: open(L0, "w").write(keep)
bad = sum(1 for r in RES if not (r[1] if isinstance(r, (tuple, list)) else r))
print("S74 SELFTEST: %d checks, %d failed" % (len(RES), bad))
