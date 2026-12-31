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
s54.proc = lambda: "nightv6.py"; n = st()[0]; check("K1 paper copies keep the old rule", ce(n) > 0)
bad = [r for r in RES if not r[1]]
print("S67 SELFTEST: %d checks, %d failed" % (len(RES), len(bad))); shutil.rmtree(TMP, ignore_errors=True); sys.exit(1 if bad else 0)
