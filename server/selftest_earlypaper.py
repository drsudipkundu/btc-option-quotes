"""Self-test of earlypaper.step (paper only; no network, no files)."""
import sys, os, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import earlypaper as EP
c = dict(EP.CFG); fails = []; n = 0
def ok(x, m):
    global n; n += 1
    if not x: fails.append(m); print("FAIL", m)
T0 = 1798000000; EXP = T0 + 14 * 3600; IST = EP.IST
iso = lambda t: dt.datetime.fromtimestamp(t, IST).isoformat()
def legs(q=0.05, closed=False):
    return [dict(id=1, dir="S", side="CE", strike=47600.0, qty=q, entry=10.0, kind="main", t=iso(T0), sym="C-47600", closed=closed),
            dict(id=2, dir="B", side="CE", strike=48800.0, qty=q, entry=3.0, kind="wing", cover=1, t=iso(T0), sym="C-48800")]
def chain(spot, bid49=30.0, ask_w=8.0):
    out = []
    for k in range(40000, 53001, 200):
        for typ in ("CE", "PE"):
            far = (k - spot) if typ == "CE" else (spot - k)
            px = max(0.5, 400 - far * 0.25) if far > 0 else 400 + abs(far)
            out.append(dict(sym="%s-%d" % (typ[0], k), typ=typ, strike=float(k), bid=round(px * 0.95, 1), ask=round(px * 1.05, 1), exp=EXP))
    return out
def cds(t_end, prices):
    return [dict(time=t_end - 300 * (len(prices) - i), high=p + 20, low=p - 20) for i, p in enumerate(prices)]
hv = 0.5
# 1. nothing touched
P = {}; e = EP.step(c, P, T0 + 3600, EXP, "N1", legs(), cds(T0 + 3600, [46000] * 10), chain(46000), 46000, hv)
ok(not e and not P.get("armed"), "no touch -> nothing")
# 2. touch arms, no sale yet
t = T0 + 4 * 3600; e = EP.step(c, P, t, EXP, "N1", legs(), cds(t, [47000, 47300, 47650]), chain(47650), 47650, hv)
ok([x["ev"] for x in e] == ["ARMED"] and P["armed"]["side"] == "CE", "touch arms the call side")
# 3. ten minutes later: stayed only 10 min -> no sale
t += 600; e = EP.step(c, P, t, EXP, "N1", legs(), cds(t, [47650] * 5), chain(47650), 47650, hv)
ok(not e and not P.get("sold"), "10 minutes is not 30")
# 4. BTC runs away 2 % -> never 'stays'
P2 = dict(night="N1", exp=EXP, armed=dict(side="CE", K=47600.0, t=t - 3600))
e = EP.step(c, P2, t, EXP, "N1", legs(), cds(t, [48600] * 8), chain(48600), 48600, hv)
ok(not P2.get("sold") and not P2.get("trig"), "ran away: no stay trigger")
# 5. stays 30 min -> paper sale, half size, farther strike, protection 3 % beyond
t += 1500; e = EP.step(c, P, t, EXP, "N1", legs(), cds(t, [47650] * 8), chain(47650), 47650, hv)
S = P.get("sold")
ok(S is not None and [x["ev"] for x in e] == ["SOLD"], "stay 30 min -> SOLD")
ok(S and abs(S["qty"] - 0.025) < 1e-9, "half of 0.05 = 0.025")
left = EXP - t; d = 1.5 * hv * (left / 86400 / 365) ** 0.5
ok(S and S["side"] == "CE" and S["strike"] >= 47650 * (1 + d) - 1e-6, "strike at least 1.5 x expected move away")
ok(S and S["wstrike"] >= S["strike"] + 0.03 * 47650 - 1e-6, "protection 3 % beyond")
ok(S and S["wentry"] <= 0.5 * S["entry"], "protection costs at most half")
# 6. marks: BTC up -> worst negative, still open
t += 900; e = EP.step(c, P, t, EXP, "N1", legs(), cds(t, [48500] * 3), chain(48500), 48500, hv)
ok(not e and P["sold"]["worst"] < 0 and not P["sold"].get("closed"), "adverse move marked, leg stays open")
# 7. BTC falls back -> 10 % buy-back
t += 900; ch = chain(45000)
for o in ch:
    if o["sym"] == S["sym"]: o["ask"] = round(0.09 * S["entry"], 2)
e = EP.step(c, P, t, EXP, "N1", legs(), cds(t, [45000] * 3), ch, 45000, hv)
ok([x["ev"] for x in e] == ["CLOSED"] and P["sold"]["closed"] and P["sold"]["pnl"] > 0, "10 % buy-back closes in profit")
e = EP.step(c, P, t + 300, EXP, "N1", legs(), cds(t, [45000] * 3), ch, 45000, hv)
ok(not e, "once a night: nothing more")
# 8. exit 10 minutes before expiry at a loss
P3 = dict(night="N1", exp=EXP, done=True, sold=dict(side="CE", sym="C-49400", strike=49400.0, qty=0.025, entry=30.0, wsym="C-51000", wstrike=51000.0, wentry=8.0, t=t, fee_in=0.02, worst=0.0))
e = EP.step(c, P3, EXP - 500, EXP, "N1", [], [], chain(49900), 49900, hv)
ok([x["ev"] for x in e] == ["CLOSED"] and P3["sold"]["pnl"] < 0 and "before expiry" in P3["sold"]["why"], "17:20 exit books the loss")
# 9. settle at expiry without prices
P4 = dict(night="N1", exp=EXP, done=True, sold=dict(side="CE", sym="C-49400", strike=49400.0, qty=0.025, entry=30.0, wsym="C-51000", wstrike=51000.0, wentry=8.0, t=t, fee_in=0.02, worst=0.0))
e = EP.step(c, P4, EXP + 60, EXP, "N1", [], [], [], 49000, hv)
ok(P4["sold"]["closed"] and abs(P4["sold"]["pnl"] - ((30 - 0) - (8 - 0)) * 0.025 + 0.02) < 1e-6, "expired worthless: keeps net premium minus fee")
# 10. protection too dear -> WAIT once, no sale
P5 = dict(night="N1", exp=EXP, armed=dict(side="CE", K=47600.0, t=T0)); t5 = T0 + 5 * 3600; ch = chain(47650)
for o in ch:
    if o["typ"] == "CE": o["ask"] = max(o["ask"], 200.0)
e = EP.step(c, P5, t5, EXP, "N1", legs(), cds(t5, [47650] * 8), ch, 47650, hv)
ok([x["ev"] for x in e] == ["WAIT"] and not P5.get("sold"), "dear protection -> wait")
e = EP.step(c, P5, t5 + 300, EXP, "N1", legs(), cds(t5 + 300, [47650] * 8), ch, 47650, hv)
ok(not e, "wait told once")
# 11. sold legs already closed -> end
P6 = dict(night="N1", exp=EXP, armed=dict(side="CE", K=47600.0, t=T0))
e = EP.step(c, P6, t5, EXP, "N1", legs(closed=True), cds(t5, [47650] * 8), chain(47650), 47650, hv)
ok(P6.get("done") and not P6.get("sold"), "v7 leg closed -> no sale")
# 12. less than 2 hours left -> end
P7 = dict(night="N1", exp=EXP, armed=dict(side="CE", K=47600.0, t=T0))
e = EP.step(c, P7, EXP - 3600, EXP, "N1", legs(), cds(EXP - 3600, [47650] * 8), chain(47650), 47650, hv)
ok(P7.get("done") and not P7.get("sold"), "under 2 hours -> no sale")
# 13. new night resets
P8 = dict(night="N0", exp=EXP - 86400, done=True, armed=dict(side="PE", K=1.0, t=1))
e = EP.step(c, P8, T0 + 60, EXP, "N1", legs(), cds(T0 + 60, [46000] * 3), chain(46000), 46000, hv)
ok(P8["night"] == "N1" and not P8.get("done") and not P8.get("armed"), "new night starts clean")
# 14. put side mirror
lp = [dict(id=1, dir="S", side="PE", strike=44000.0, qty=0.1, entry=12.0, kind="extra", t=iso(T0), sym="P-44000")]
P9 = {}; t9 = T0 + 3 * 3600
EP.step(c, P9, t9, EXP, "N1", lp, cds(t9, [44300, 43950]), chain(43950), 43950, hv)
e = EP.step(c, P9, t9 + 2100, EXP, "N1", lp, cds(t9 + 2100, [43950] * 8), chain(43950), 43950, hv)
S9 = P9.get("sold")
ok(S9 and S9["side"] == "PE" and S9["strike"] < 43950 and S9["wstrike"] <= S9["strike"] - 0.03 * 43950 + 1e-6 and abs(S9["qty"] - 0.05) < 1e-9, "put side mirror")
# 15. no order code in the file
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "earlypaper.py")).read()
ok(all(w not in src for w in ("place_order", "/v2/orders", '"POST"', "'POST'", "DELETE", "_open(")), "file holds no order code")
print("selftest_earlypaper: %d checks, %d failed" % (n, len(fails)))
print("SELFTEST EARLYPAPER PASSED" if not fails else "SELFTEST EARLYPAPER FAILED")
sys.exit(1 if fails else 0)
