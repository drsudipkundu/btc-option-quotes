"""Self-test for stage 67 (no trend CALL without protection on offer). Fake exchange of selftest_v7.py, helpers of selftest_s56.py. No network, no orders."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "selftest_s56.py")).read().split("n, cl, msgs, clock, I = st(d=None)\n")[0]
exec(compile(src, os.path.join(HERE, "selftest_s56.py"), "exec"))
RES.clear(); st0 = st
def st(sides=("PE", "CE"), d="CE", up=False, go=True, **k):
    r = st0(d=d, up=up, go=False, **k); g = json.load(open(os.path.join(TMP, "state", "night_putgap.json")))
    if sides: g["sides"] = list(sides)
    jw("night_putgap.json", g)
    if go: T(r[0], r[1], r[3], 2330, I=r[4])
    return r
ce = lambda n: tot(n, "CE")
bare = lambda n: sum(1 for l in n.S["legs"] if l["dir"] == "S" and l["side"] == "CE" and l.get("kind") in ("main", "quiet") and sum(w["qty"] for w in n.S["legs"] if w.get("cover") == l["id"]) < l["qty"] - 1e-9)

n, cl, msgs, clock, I = st(d=None); n2 = st(sides=None, d=None)[0]
check("A1 protection on offer: same call sale as before, at 23:30, protected", sold(n, "CE") == sold(n2, "CE") and ce(n) == 0.05 and not bare(n) and not n.S.get("pg"), (sold(n, "CE"), sold(n2, "CE")))
n, cl, msgs, clock, I = st(sides=None)
check("A2 without the new setting: old behaviour (call sold without protection)", ce(n) == 0.05 and bare(n) == 1)
n, cl, msgs, clock, I = st()
check("B1 last night's case: protection too dear, call NOT sold, told once, reason kept", ce(n) == 0 and has("CALL NOT SOLD YET") and "no protection for call" in str(n.S.get("nosale")), n.S.get("nosale"))
for hm in (2331, 2340, 2358, 2359, 5, 100): T(n, cl, clock, hm, I=I)
check("B2 still nothing at 01:00, loop awake, one message", ce(n) == 0 and S56.awake(n, clock[0]) and sum("CALL NOT SOLD YET" in m for m in msgs) == 1)
cl.dear_on = False; T(n, cl, clock, 105, 61000.0, I=I)
check("B3 protection appears at 01:05: first half sold and protected, strike from the price then", ce(n) == 0.05 and not bare(n) and n.S["v7"]["last_spot"] == 61000.0, (sold(n, "CE"), wings(n)))
T(n, cl, clock, 229, I=I); a = ce(n); T(n, cl, clock, 230, I=I); T(n, cl, clock, 233, I=I)
check("B4 second half at 02:30 as normal, never above the night quantity", a == 0.05 and ce(n) == 0.1 and not bare(n), (a, ce(n)))
n, cl, msgs, clock, I = st(d=None); k0 = sold(n, "CE")[0][0]
n, cl, msgs, clock, I = st(); cl.dear_on = False; T(n, cl, clock, 105, 59000.0, I=I); k2 = sold(n, "CE")[0][0] if sold(n, "CE") else 0
f = n.S["pg"]["k0"]; check("B5 BTC fell while waiting: strike not nearer than the 23:30 choice", ce(n) == 0.05 and k2 >= f and not bare(n), (f, k2))
n, cl, msgs, clock, I = st(); g = n.S["pg"]; g["k0"] = 63000.0; ch = cl.chain(); pp = dict(key="trend", side="CE"); O = lambda k: next(o for o in ch if o["typ"] == "CE" and o["strike"] == k)
check("B6 nearer choice -> the first strike is used; farther choice -> stays; first strike not listed -> no sale; other leg untouched",
      S56.keep(n, ch, pp, O(62400.0))["strike"] == 63000.0 and S56.keep(n, ch, pp, O(63400.0))["strike"] == 63400.0
      and S56.keep(n, [o for o in ch if o["strike"] != 63000.0], pp, O(62400.0)) is None and S56.keep(n, ch, dict(key="extra", side="CE"), O(62400.0))["strike"] == 62400.0)
n, cl, msgs, clock, I = st(); cl.dear_on = False; T(n, cl, clock, 105, 54000.0, I=I)
check("B7 BTC fell so far that the kept strike pays under 10 USD: no sale, still waiting", ce(n) == 0 or min(l["entry"] for l in n.S["legs"] if l["dir"] == "S" and l["side"] == "CE") >= 10, sold(n, "CE"))
n, cl, msgs, clock, I = st(d="PE", up=True); f = n.S["pg"]["k0"]; cl.dear_on = False; T(n, cl, clock, 105, 60600.0, I=I)
check("B8 put side: same, never nearer", tot(n) == 0.05 and sold(n)[0][0] <= f, (f, sold(n)))
n, cl, msgs, clock, I = st(); T(n, cl, clock, 229, I=I); T(n, cl, clock, 230, I=I); cl.dear_on = False; T(n, cl, clock, 231, I=I); T(n, cl, clock, 300, I=I)
check("C1 no protection till 02:30: no call tonight, told once, loop may sleep", ce(n) == 0 and not S56.awake(n, clock[0]) and sum("trend call not sold tonight" in m for m in msgs) == 1, [m[:80] for m in msgs][-2:])
n, cl, msgs, clock, I = st(hv365=0.3)
check("D1 the opposite put is still sold with its own protection", tot(n) == 0.05 and cov(n) and ce(n) == 0, sold(n))
for nm, f in (("paused", "stopped"), ("loss brake", "brake"), ("halt", "halt"), ("/exit", "exit"), ("/cut", "cut")):
    n, cl, msgs, clock, I = st(); cl.dear_on = False
    if f == "brake": n.S["brake_block_until"] = clock[0].timestamp() + 86400
    if f == "halt": n.S["halt"] = "test"
    if f == "exit": n.squareoff(clock[0], cl.spot, cl.chain())
    if f == "cut": n.S["cut_night"] = n.S["night"]
    T(n, cl, clock, 10, I=I, stopped=(f == "stopped")); check("E %s: no late call" % nm, ce(n) == 0)
n, cl, msgs, clock, I = st(); n.save(); m9 = []
n = LV.LiveNight(cl, 0.05, lambda s, b="": m9.append(s), lambda *a: None, sleep=lambda s: None, now_fn=lambda: clock[0]); cl.dear_on = False; T(n, cl, clock, 15, I=I)
check("F1 bot restarted while waiting: sells once, protected", ce(n) == 0.05 and not bare(n))
n, cl, msgs, clock, I = st(d=None); dear(cl, "CE"); T(n, cl, clock, 10, 60000 * 1.021, I=I); a = ce(n)
T(n, cl, clock, 231, I=I); b = ce(n); cl.dear_on = False; T(n, cl, clock, 235, I=I)
check("G1 later part and 02:30 half wait for protection too, sold at 02:35 when it is there", a == 0.05 and b == 0.05 and ce(n) == 0.1 and not bare(n), (a, b, ce(n)))
n, cl, msgs, clock, I = st(d=None); dear(cl, "CE"); T(n, cl, clock, 231, I=I); T(n, cl, clock, 240, I=I); cl.dear_on = False; T(n, cl, clock, 245, I=I)
check("G2 no protection till 02:40: second half dropped", ce(n) == 0.05 and n.S["v7"]["dead"])
n, cl, msgs, clock, I = st(moved=False); a = ce(n); cl.dear_on = False; T(n, cl, clock, 2345, I=I)
check("H1 calm night: waits, then sold in one go when protection appears", a == 0 and ce(n) == 0.05 and not bare(n), (a, ce(n)))
n, cl, msgs, clock, I = st(d="PE", up=True); check("H2 put nights as in stage 56", tot(n) == 0 and has("PUT NOT SOLD YET"))
# strikes under auction are not protection
import s66 as S66
n, cl, msgs, clock, I = st(d=None, go=False); z = S66.closed; S66.closed = lambda b, sym: "under auction" if sym[0] == "C" and abs(float(sym.split("-")[2]) / cl.spot - 1) > 0.045 else ""
T(n, cl, clock, 2330, I=I); a = ce(n); S66.closed = z; n._s66c = {}; T(n, cl, clock, 2340, I=I)
check("I1 far strikes under auction: call waits, sold when they open", a == 0 and ce(n) == 0.05 and not bare(n), (a, ce(n)))
import oppfirst as OF
n, cl, msgs, clock, I = st(d=None, go=False); z = OF._hedge_depth; OF._hedge_depth = lambda *a: 1 / 0; T(n, cl, clock, 2330, I=I); OF._hedge_depth = z
check("J1 the check itself fails: not sold (safe side)", ce(n) == 0 and "check failed" in str(n.S.get("nosale")))
# ---- smart sell with the hedge in step (s67.py)
import s67 as S67
def book(cl, bids=None, asks=None):
    """bids / asks: function(symbol) -> contracts on offer"""
    r = cl._http
    def h(m, p, params=None):
        z = r(m, p, params); sym = p.split("/")[-1]
        return {"result": {"buy": [dict(x, size=bids(sym)) for x in z["result"]["buy"] if bids(sym) > 0] if bids else z["result"]["buy"],
                           "sell": [dict(x, size=asks(sym)) for x in z["result"]["sell"] if asks(sym) > 0] if asks else z["result"]["sell"]}}
    cl._http = h
K = lambda sym: float(sym.split("-")[2])
seq = lambda cl: [("S" if x[1] == "sell" else "B", K(x[0]), x[2]) for x in cl.placed if x[0][0] == "C"]
n, cl, msgs, clock, I = st(d=None, go=False); book(cl, bids=lambda s: 20); T(n, cl, clock, 2330, I=I); q = seq(cl)
check("L1 order: sell a part, hedge it, sell the next part, hedge it", ce(n) == 0.05 and not bare(n) and [x[0] for x in q] == ["S", "B"] * (len(q) // 2) and len(q) >= 6 and all(q[i][2] == q[i + 1][2] for i in range(0, len(q), 2)), q)
n, cl, msgs, clock, I = st(d=None, go=False); book(cl, bids=lambda s: 0 if K(s) == 64000 else 1000, asks=None); T(n, cl, clock, 2330, I=I); q = seq(cl)
check("L2 first strike has no buyer, farther strike sold only with its own hedge", ce(n) == 0.05 and not bare(n) and q[0][0] == "S" and q[0][1] > 64000 and q[1][0] == "B", (q, [m[:160] for m in msgs][-2:]))
n, cl, msgs, clock, I = st(d=None, go=False); book(cl, bids=lambda s: 0 if K(s) == 64000 else 1000)
z = S67.room; S67.room = lambda b, sp, o, kind, m, bid: z(b, sp, o, kind, m, bid) if o["strike"] <= 64000 else 0
T(n, cl, clock, 2330, I=I); S67.room = z; check("L3 farther strikes have no hedge: nothing sold there, told why", ce(n) == 0 and any("no hedge on offer" in m for m in msgs), (sold(n, "CE"), [m[:120] for m in msgs][-2:]))
n, cl, msgs, clock, I = st(d=None, go=False); z = S67.room; c0 = [1]
S67.room = lambda b, sp, o, kind, m, bid: min(m, 20) if o["strike"] == 64000 and c0.pop() else 0
c0 = [0, 1]; T(n, cl, clock, 2330, I=I); S67.room = z
check("L4 hedge on offer for 20 contracts only: 20 sold, 20 hedged, rest not sold", ce(n) == 0.02 and not bare(n), (sold(n, "CE"), wings(n)))
n, cl, msgs, clock, I = st(d=None, go=False); book(cl, bids=lambda s: 20); z = LV.LiveNight._buy_wings; LV.LiveNight._buy_wings = lambda self, *a: None
T(n, cl, clock, 2330, I=I); LV.LiveNight._buy_wings = z
check("L5 hedge vanished after the first part: selling stops at once", ce(n) == 0.02 and any("hedge not complete" in m for m in msgs), (sold(n, "CE"), [m[:140] for m in msgs][-2:]))
n, cl, msgs, clock, I = st(d=None, go=False); w = json.load(open(os.path.join(TMP, "state", "night_live_cfg.json"))); w["polite_s"] = 60; jw("night_live_cfg.json", w); S67.SLICE = 0.01
hw = []; z = LV.LiveNight._order; LV.LiveNight._order = lambda self, sym, side, m, px, ro, ws: (hw.append((side, K(sym), ws)), z(self, sym, side, m, px, ro, ws))[1]
S67.SLICE = 15; import s58 as S58; jw("night_s58.json", dict(on=False)); LV.LiveNight._order = lambda self, sym, side, m, px, ro, ws: (hw.append((side, K(sym), ws)), z(self, sym, side, m, px, ro, 0))[1]
T(n, cl, clock, 2330, I=I); LV.LiveNight._order = z; hs = [x for x in hw if x[1] == 64000 and x[0] == "sell"]
check("L6 polite offers in 15-second slices (4), then the bids", [x[2] for x in hs[:4]] == [15] * 4 and len(hs) == 5 and ce(n) == 0.05 and not bare(n), hs)
n, cl, msgs, clock, I = st(hv365=0.3, d=None); check("L7 opposite put sells as before (its own hedge-first way)", tot(n) == 0.05 and cov(n), sold(n))
n, cl, msgs, clock, I = st(d=None, go=False); book(cl, bids=lambda s: 20 if s[0] == "C" else 100000); T(n, cl, clock, 2330, I=I); T(n, cl, clock, 230, I=I)
check("L8 second half at 02:30 in the same way, all hedged, night quantity kept", ce(n) == 0.1 and not bare(n), sold(n, "CE"))
# ---- part by part: a hedge for a part is enough, the rest is tried until 02:30
D = [0]; z_depth, z_wings = OF._hedge_depth, LV.LiveNight._buy_wings
def _w(self, now, spot, legs):
    if legs and legs[0].get("set") == "trend": D[0] -= sum(int(round(l["qty"] * 1000)) for l in legs)
    return z_wings(self, now, spot, legs)
def dep(bot, sp, leg, n): return min(n, max(0, D[0]))
def pst(have, part=True, go=True, **k):
    OF._hedge_depth, LV.LiveNight._buy_wings = z_depth, z_wings
    k.setdefault("d", None); r = st(go=False, **k); g = json.load(open(os.path.join(TMP, "state", "night_putgap.json"))); g.update(part=part, part_min=5); jw("night_putgap.json", g)
    OF._hedge_depth, LV.LiveNight._buy_wings = dep, _w; D[0] = have
    if go: T(r[0], r[1], r[3], 2330, I=r[4])
    return r
def due(n):
    if n.S.get("s67r"): n.S["s67r"]["next"] = 0
def TT(n, cl, clock, hm, *a, **k): due(n); T(n, cl, clock, hm, *a, **k)
n, cl, msgs, clock, I = pst(25); a = ce(n); R = dict(n.S["s67r"])
check("P1 hedge for 25 of 50: 25 sold with 25 hedges, 25 still being tried", a == 0.025 and not bare(n) and R["left"] == 25 and has("still trying for the other 25"), (a, R))
TT(n, cl, clock, 2331, I=I); a = ce(n); D[0] = 10; TT(n, cl, clock, 2340, I=I); b = ce(n); D[0] = 500; TT(n, cl, clock, 5, I=I); c = ce(n); TT(n, cl, clock, 10, I=I)
check("P2 no hedge: nothing; hedge for 10: 10; then the last 15; never more than the first part", (a, b, c, ce(n)) == (0.025, 0.035, 0.05, 0.05) and not bare(n) and n.S["s67r"]["done"] and abs(n.S["v7"]["sold"] - 0.05) < 1e-9, (a, b, c, ce(n), n.S["v7"]["sold"]))
T(n, cl, clock, 230, I=I); T(n, cl, clock, 233, I=I); check("P3 second half at 02:30 as normal, total = night quantity", ce(n) == 0.1 and not bare(n), ce(n))
n, cl, msgs, clock, I = pst(25); k0 = n.S["s67r"]["k0"]; D[0] = 500; TT(n, cl, clock, 5, 59800.0, I=I); k = [x[0] for x in sold(n, "CE")]
check("P4 BTC fell: the rest is never sold at a nearer strike", ce(n) == 0.05 and min(k) >= k0, (k0, k))
n, cl, msgs, clock, I = pst(25); D[0] = 500; TT(n, cl, clock, 5, 60900.0, I=I); k = [x[0] for x in sold(n, "CE")]
check("P5 BTC rose: the rest goes to a farther strike", ce(n) == 0.05 and max(k) >= k0 and not bare(n), k)
n, cl, msgs, clock, I = pst(25)
for hm in (2345, 100, 229): TT(n, cl, clock, hm, I=I)
a = ce(n); D[0] = 500; T(n, cl, clock, 230, I=I); T(n, cl, clock, 233, I=I)
check("P6 no hedge till 02:30: the rest goes with the second half, total = night quantity", a == 0.025 and ce(n) == 0.1 and not bare(n), (a, ce(n)))
n, cl, msgs, clock, I = pst(25); D[0] = 30; T(n, cl, clock, 230, I=I); a = ce(n); T(n, cl, clock, 233, I=I); b = ce(n); D[0] = 500; T(n, cl, clock, 236, I=I); T(n, cl, clock, 238, I=I)
check("P7 02:30: hedge for a part, the rest every minute until 02:40", a == 0.055 and b == 0.055 and ce(n) == 0.1 and not bare(n), (a, b, ce(n)))
n, cl, msgs, clock, I = pst(25, moved=False); a = ce(n); TT(n, cl, clock, 2345, I=I); D[0] = 10; TT(n, cl, clock, 200, I=I); b = ce(n); D[0] = 500; TT(n, cl, clock, 230, I=I); TT(n, cl, clock, 235, I=I)
check("P8 calm night: same way, ends at 02:30", (a, b, ce(n)) == (0.025, 0.035, 0.035) and n.S["s67r"]["done"], (a, b, ce(n)))
n, cl, msgs, clock, I = pst(4); a = ce(n); D[0] = 5; n.S["pg"]["next"] = 0; T(n, cl, clock, 2335, I=I)
check("P9 hedge for less than 5 contracts: waits; 5: starts", a == 0 and ce(n) == 0.005 and not bare(n), (a, ce(n)))
for nm in ("paused", "loss brake", "halt", "/exit", "/cut", "hedge missing", "caution"):
    n, cl, msgs, clock, I = pst(25); D[0] = 500
    if nm == "loss brake": n.S["brake_block_until"] = clock[0].timestamp() + 86400
    if nm == "halt": n.S["halt"] = "test"
    if nm == "/exit": n.squareoff(clock[0], cl.spot, cl.chain())
    if nm == "/cut": n.S["cut_night"] = n.S["night"]
    if nm == "caution": w = json.load(open(os.path.join(TMP, "state", "night_live_cfg.json"))); w["caution"] = 1; jw("night_live_cfg.json", w)
    if nm == "hedge missing":
        z9 = LV.LiveNight._wing_retry; LV.LiveNight._wing_retry = lambda *a: False
        for l in n.S["legs"]:
            if l.get("kind") == "wing" and l["side"] == "CE": l["closed"] = True
    a = ce(n); TT(n, cl, clock, 10, I=I, stopped=(nm == "paused")); check("Q %s: no more sold" % nm, ce(n) == a and a in (0, 0.025) and (a or nm == "/exit"), (a, ce(n)))
    if nm == "hedge missing": LV.LiveNight._wing_retry = z9
n, cl, msgs, clock, I = pst(25); n.save(); D[0] = 500
n = LV.LiveNight(cl, 0.05, lambda s, b="": None, lambda *a: None, sleep=lambda s: None, now_fn=lambda: clock[0]); TT(n, cl, clock, 15, I=I); TT(n, cl, clock, 20, I=I)
check("R1 bot restarted in between: the rest sold once, protected", ce(n) == 0.05 and not bare(n), ce(n))
n, cl, msgs, clock, I = pst(50, go=False); z = S67.room; S67.room = lambda *a: 0; T(n, cl, clock, 2330, I=I); a = ce(n); S67.room = z; w8 = S56.waiting(n, clock[0]); n.S["pg"]["next"] = 0; T(n, cl, clock, 5, I=I)
check("R2 hedge gone at the last moment, nothing sold: waits again, sold at 00:05", a == 0 and w8 and ce(n) == 0.05 and not bare(n) and n.S["v7"]["sold"] == 0.05, (a, w8, ce(n)))
n, cl, msgs, clock, I = pst(0, go=False); D[0] = 50; S67.room = lambda *a: 0
for i in range(9):
    if n.S.get("pg"): n.S["pg"]["next"] = 0
    T(n, cl, clock, 2331 + i, I=I)
S67.room = z; check("R3 this repeats at most 5 times", n.S["pg"]["dead"] and n.S["pg"]["back"] == 6 and ce(n) == 0, n.S["pg"].get("back"))
n, cl, msgs, clock, I = pst(25, moved=False); n.S["legs"].append(dict([l for l in n.S["legs"] if l["dir"] == "S" and l["side"] == "CE"][0], id=900, qty=0.02, closed=True)); D[0] = 500; TT(n, cl, clock, 5, I=I)
check("R7 calm night, 20 contracts confirmed late by Delta: only the missing 5 are sold", ce(n) == 0.05, ce(n))
n, cl, msgs, clock, I = pst(25, d=None, up=True); a = tot(n); D[0] = 500; TT(n, cl, clock, 5, I=I); check("R4 put side: same", a == 0.025 and tot(n) == 0.05, (a, tot(n)))
n, cl, msgs, clock, I = pst(25, part=False); check("R5 setting off: whole hedge needed", ce(n) == 0 and not n.S.get("s67r"))
OF._hedge_depth, LV.LiveNight._buy_wings = z_depth, z_wings
n, cl, msgs, clock, I = pst(0, go=False); OF._hedge_depth, LV.LiveNight._buy_wings = z_depth, z_wings; T(n, cl, clock, 2330, I=I)
check("R6 plenty of hedge: exactly as without the setting", ce(n) == 0.05 and not bare(n) and not n.S.get("s67r"))
OF._hedge_depth, LV.LiveNight._buy_wings = z_depth, z_wings; w = json.load(open(os.path.join(TMP, "state", "night_live_cfg.json"))); w["caution"] = 0; jw("night_live_cfg.json", w)
# ---- 02:30-02:40 (setting until_hm 240)
def u40():
    g = json.load(open(os.path.join(TMP, "state", "night_putgap.json"))); g["until_hm"] = 240; jw("night_putgap.json", g)
    OF._hedge_depth, LV.LiveNight._buy_wings = dep, _w
def nx(n):
    due(n)
    if n.S.get("pg"): n.S["pg"]["next"] = 0
    if n.S.get("v7"): n.S["v7"]["try_at"] = 0
def go(n, cl, clock, hms, *a, **k):
    for hm in hms: nx(n); T(n, cl, clock, hm, *a, **k)
n, cl, msgs, clock, I = pst(0, go=False); u40(); T(n, cl, clock, 2330, I=I); go(n, cl, clock, (100, 229, 230), I=I); a = ce(n); w = S56.awake(n, clock[0]); D[0] = 500; go(n, cl, clock, (233, 234, 235, 236), I=I); k = [x[0] for x in sold(n, "CE")]
check("U1 nothing sold in the first half, hedge appears at 02:33: whole night quantity sold and hedged", a == 0 and w and ce(n) == 0.1 and not bare(n), (a, w, sold(n, "CE")))
n, cl, msgs, clock, I = pst(0, go=False); u40(); T(n, cl, clock, 2330, I=I); f = n.S["pg"]["k0"]; D[0] = 500; go(n, cl, clock, (233, 234, 235, 236), 59500.0, I=I); k = [x[0] for x in sold(n, "CE")]
check("U2 the same after a BTC fall: no part nearer than the 23:30 choice", ce(n) == 0.1 and min(k) >= f, (f, k))
n, cl, msgs, clock, I = pst(0, go=False); u40(); T(n, cl, clock, 2330, I=I); go(n, cl, clock, (230, 239, 240), I=I); D[0] = 500; go(n, cl, clock, (241, 245, 300), I=I)
check("U3 no hedge until 02:40: nothing that night", ce(n) == 0 and not S56.awake(n, clock[0]))
n, cl, msgs, clock, I = pst(25, go=False); u40(); T(n, cl, clock, 2330, I=I); k0 = n.S["s67r"]["k0"]; D[0] = 500; z = S67.rest_tick; S67.rest_tick = lambda *a: False; go(n, cl, clock, (230,), I=I); S67.rest_tick = z; a = ce(n); go(n, cl, clock, (231, 232, 233), I=I)
check("U4 25 left of the first part + second half 50 at 02:30: both sold, first rest not nearer, total 100", a == 0.075 and ce(n) == 0.1 and not bare(n) and all(l["strike"] >= k0 for l in n.S["legs"] if l["dir"] == "S" and l["side"] == "CE" and l["id"] >= 0 and round(l["qty"], 3) == 0.025), (a, sold(n, "CE")))
n, cl, msgs, clock, I = pst(25, go=False); u40(); T(n, cl, clock, 2330, I=I); go(n, cl, clock, (229,), I=I); D[0] = 30; go(n, cl, clock, (230, 231), I=I); a = ce(n); D[0] = 20; go(n, cl, clock, (234, 235), I=I); b = ce(n); D[0] = 500; go(n, cl, clock, (237, 238, 239), I=I)
check("U5 02:30-02:40 part by part as hedges appear, never above the night quantity", a == 0.055 and b == 0.075 and ce(n) == 0.1 and not bare(n), (a, b, ce(n)))
n, cl, msgs, clock, I = pst(25, go=False); u40(); T(n, cl, clock, 2330, I=I); go(n, cl, clock, (230, 235, 240), I=I); D[0] = 500; go(n, cl, clock, (241, 242, 250), I=I)
check("U6 after 02:40 nothing more is sold", ce(n) == 0.025 and n.S["v7"]["dead"] and n.S["s67r"]["done"], ce(n))
n, cl, msgs, clock, I = pst(25, go=False); u40(); T(n, cl, clock, 2330, I=I); D[0] = 12; z = S67.rest_tick; S67.rest_tick = lambda *a: False; go(n, cl, clock, (30,), 60000 * 1.021, I=I); S67.rest_tick = z; a = ce(n)
check("U7 2 % move against us: that part of the second half also sold with its hedge", a == 0.037 and not bare(n), (a, sold(n, "CE")))
n, cl, msgs, clock, I = pst(0, go=False, moved=False); u40(); T(n, cl, clock, 2330, I=I); D[0] = 500; go(n, cl, clock, (235, 236), I=I); check("U8 calm night: hedge at 02:35, sold once", ce(n) == 0.05 and not bare(n), ce(n))
n, cl, msgs, clock, I = pst(0, go=False, up=True); u40(); T(n, cl, clock, 2330, I=I); D[0] = 500; go(n, cl, clock, (233, 234, 235), I=I); check("U9 put side: same", tot(n) == 0.1, tot(n))
OF._hedge_depth, LV.LiveNight._buy_wings = z_depth, z_wings
# ---- together with the opposite leg's own hedge-first way (oppfirst on, as live)
jw("night_oppfirst.json", dict(on=True, retry_s=0, until_hm=230, pair=False))
n, cl, msgs, clock, I = pst(25, hv365=0.3, go=False); OF._hedge_depth = lambda b, sp, leg, m: dep(b, sp, leg, m) if leg["side"] == "CE" else z_depth(b, sp, leg, m)
T(n, cl, clock, 2330, I=I); ex = [l for l in n.S["legs"] if l["set"] == "extra" and l["dir"] == "S"]
for hm in (2335, 2345): T(n, cl, clock, hm, I=I)
ex = sum(l["qty"] for l in n.S["legs"] if l["set"] == "extra" and l["dir"] == "S"); a = ce(n); D[0] = 500; TT(n, cl, clock, 5, I=I)
check("V1 opposite put sold in its own hedge-first way, trend call part by part beside it", n.S.get("oppf") and abs(ex - 0.05) < 1e-9 and a == 0.025 and ce(n) == 0.05 and not bare(n), (n.S.get("oppf") and n.S["oppf"].get("sold"), ex, a, ce(n)))
OF._hedge_depth, LV.LiveNight._buy_wings = z_depth, z_wings; jw("night_oppfirst.json", dict(on=False))
s54.proc = lambda: "nightv6.py"; n = st()[0]; check("K1 paper copies keep the old rule", ce(n) > 0)
bad = [r for r in RES if not r[1]]
print("S67 SELFTEST: %d checks, %d failed" % (len(RES), len(bad))); shutil.rmtree(TMP, ignore_errors=True); sys.exit(1 if bad else 0)
