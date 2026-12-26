"""Self-test of the first-4-hours rule of earlypaper (rule "f4"; paper only; no network, no files)."""
import sys, os, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import earlypaper as EP
c = dict(EP.CFG); c["rule"] = "f4"; fails = []; n = 0
def ok(x, m):
    global n; n += 1
    if not x: fails.append(m); print("FAIL", m)
    else: print("PASS", m)
T0 = 1798000000; EXP = T0 + 18 * 3600; IST = EP.IST
iso = lambda t: dt.datetime.fromtimestamp(t, IST).isoformat()
def legs(side="CE", q=0.05):
    k, w = (47600.0, 48800.0) if side == "CE" else (44400.0, 43200.0)
    return [dict(id=1, dir="S", side=side, strike=k, qty=q, entry=10.0, kind="main", t=iso(T0), sym="%s-%d" % (side[0], k), closed=False),
            dict(id=2, dir="B", side=side, strike=w, qty=q, entry=3.0, kind="wing", cover=1, t=iso(T0), sym="%s-%d" % (side[0], w))]
def chain(spot, wmul=1.0):
    out = []
    for k in range(38000, 54001, 200):
        for typ in ("CE", "PE"):
            far = (k - spot) if typ == "CE" else (spot - k)
            px = max(0.5, 400 - far * 0.25) if far > 0 else 400 + abs(far)
            out.append(dict(sym="%s-%d" % (typ[0], k), typ=typ, strike=float(k), bid=round(px * 0.95, 1), ask=round(px * 1.05 * (wmul if far > 1500 else 1.0), 1), exp=EXP))
    return out
def tail(t, side="CE", night="N1", done=True): return dict(night=night, done=done, side=side, why="z", t=iso(t))
hv = 0.5
def run(P, now, spot, lg, tl, ch=None, cc=c): return EP.step(cc, P, now, EXP, "N1", lg, [], ch or chain(spot), spot, hv, tl)

P = {}; e = run(P, T0 + 2 * 3600, 46500, legs(), None)
ok(not e and not P.get("done"), "1 no tail trigger yet, 16 h left: nothing, still watching")
P = {}; e = run(P, T0 + 2 * 3600, 46500, legs(), tail(T0 + 3600, done=False))
ok(not e and not P.get("sold"), "2 tail record exists but not fired: nothing")
P = {}; e = run(P, T0 + 4 * 3600 + 400, 46500, legs(), None)
ok([x["ev"] for x in e] == ["END"] and P.get("done"), "3 first 4 hours over without a trigger: ended for tonight")
t = T0 + 3 * 3600; P = {}; e = run(P, t, 47700, legs(), tail(t - 120))
S = P.get("sold"); left = EXP - t; d = 1.0 * hv * (left / 86400 / 365) ** 0.5
ok(S is not None and [x["ev"] for x in e] == ["SOLD"], "4 tail trigger with 15 h left -> SOLD on paper")
ok(S and abs(S["qty"] - 0.05) < 1e-9, "5 full size: 0.05 of 0.05")
ok(S and S["side"] == "CE" and S["strike"] >= 47700 * (1 + d) - 1e-6 and S["strike"] <= 47700 * (1 + d) + 700, "6 strike 1.0 x expected move away (first strike beyond)")
ok(S and S["wstrike"] >= S["strike"] + 0.025 * 47700 - 1e-6, "7 protection 2.5 % beyond")
ok(S and S["wentry"] <= 0.5 * S["entry"], "8 protection costs at most half")
e = run(P, t + 300, 47700, legs(), tail(t - 120)); ok(not e, "9 once a night: nothing more while it is open and unchanged")
ch = chain(45500)
for o in ch:
    if o["sym"] == S["sym"]: o["ask"] = round(0.09 * S["entry"], 2)
e = run(P, t + 3600, 45500, legs(), tail(t - 120), ch)
ok([x["ev"] for x in e] == ["CLOSED"] and P["sold"]["closed"] and P["sold"]["pnl"] > 0, "10 BTC falls back: 10 % buy-back closes it in profit")
t2 = T0 + 6 * 3600; P = {}; e = run(P, t2, 47700, legs(), tail(t2 - 60))
ok([x["ev"] for x in e] == ["END"] and not P.get("sold") and P.get("done"), "11 tail trigger with 12 h left: no sale")
P = {}; e = run(P, t, 47700, legs(), tail(t - 120, night="N0"))
ok(not e and not P.get("sold"), "12 a tail record of another night is ignored")
P = {}; e = run(P, t, 44300, legs("CE"), tail(t - 120, side="PE"))
ok([x["ev"] for x in e] == ["END"] and not P.get("sold"), "13 trigger on the put side but only calls are sold: no sale")
P = {}; e = run(P, T0 + 4 * 3600 + 2400, 47700, legs(), tail(T0 + 3 * 3600 + 3000))
ok([x["ev"] for x in e] == ["END"] and not P.get("sold"), "14 seen more than 30 minutes after the window closed: no sale")
P = {}; e = run(P, t, 44300, legs("PE"), tail(t - 120, side="PE"))
S2 = P.get("sold")
ok(S2 and S2["side"] == "PE" and S2["strike"] <= 44300 * (1 - d) + 1e-6 and S2["wstrike"] <= S2["strike"] - 0.025 * 44300 + 1e-6, "15 put side mirrors: sold below, protection further below")
P = {}; e = run(P, t, 47700, legs(), tail(t - 120), chain(47700, wmul=400.0))
ok([x["ev"] for x in e] == ["WAIT"] and not P.get("sold") and not P.get("done"), "16 protection too dear: waits, tries again next look")
e = run(P, t + 300, 47700, legs(), tail(t - 120)); ok([x["ev"] for x in e] == ["SOLD"], "17 next look, protection affordable: SOLD")
cs = dict(EP.CFG); P = {}; e = EP.step(cs, P, t, EXP, "N1", legs(), [], chain(46000), 46000, hv, tail(t - 120))
ok(not P.get("sold") and not any(x["ev"] == "SOLD" for x in e), "18 old rule (stay 30 min) is untouched by a tail trigger")
_src = open(EP.__file__).read(); ok('"POST"' not in _src and ".place(" not in _src and "place_order" not in _src and "cancel" not in _src, "19 no order code in the file")
print("selftest_earlypaper_f4: %d checks, %d failed" % (n, len(fails)))
print("SELFTEST EARLYPAPER F4 PASSED" if not fails else "FAILED: %s" % fails)
sys.exit(1 if fails else 0)
