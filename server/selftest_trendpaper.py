"""Self-test for trendpaper.py (alert + paper trend legs). No network, no orders."""
import os, sys, math, tempfile
os.environ["BOT_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trendpaper as TP
RES = []
def check(nm, ok, d=""):
    RES.append(bool(ok)); print(("PASS " if ok else "FAIL ") + nm + ("" if ok else " | %s" % (d,)))
src = open(TP.__file__).read()
check("0 no order code in the file", not any(w in src for w in ("place_order", "_order(", "_sweep(", '"POST"', "'POST'", "requests.post", "cancel")))
EXP = 1_000_000.0; HV = 0.45
def chain(spot, left, dear=False, nob=False):
    out = []
    for k in range(50000, 75001, 200):
        for typ in ("CE", "PE"):
            d = ((k - spot) if typ == "CE" else (spot - k)) / spot; s = HV * math.sqrt(max(left, 60) / 31536000.0)
            v = max(0.0, -d) * spot + spot * s * 0.4 * math.exp(-max(d, 0) / s * 1.3)
            out.append(dict(sym="%s-BTC-%d-X" % (typ[0], k), typ=typ, strike=float(k), bid=0.0 if nob else round(v * 0.95, 1), ask=round(v * (40.0 if dear else 1.05) + 0.1, 1), exp=EXP))
    return out
def legs(K=64000.0, side="CE", q=0.05, w=66400.0):
    return [dict(id=1, set="trend", kind="main", side=side, sym="%s-BTC-%d-X" % (side[0], K), strike=K, qty=q, dir="S", entry=20.0, closed=False),
            dict(id=2, set="wing", kind="wing", side=side, sym="%s-BTC-%d-X" % (side[0], w), strike=w, qty=q, dir="B", entry=3.0, closed=False, cover=1)]
c = TP.cfg()
def run(P, left, spot, L=None, hi=None, lo=None, **k):
    return TP.step(c, P, EXP - left, EXP, "N1", legs() if L is None else L, chain(spot, left, **k), spot, hi or spot, lo or spot, HV)
E_ = lambda ev, kind: [e for e in ev if e["ev"] == kind]
P = {}; ev = run(P, 12 * 3600, 60000.0)
check("A1 far away: no alert, no paper sale", not ev and TP.chance(64000.0, 60000.0, HV, 12 * 3600, True) < 0.01, ev)
ev = run(P, 12 * 3600, 62650.0); p = TP.chance(64000.0, 62650.0, HV, 12 * 3600, True)
check("A2 chance over 10 %%: paper leg E sold, no alert yet (chance %.0f %%)" % (p * 100), 0.10 <= p < 0.25 and len(E_(ev, "SOLD")) == 1 and "E_CE" in P["legs"] and not E_(ev, "ALERT"), (p, ev))
S = P["legs"]["E_CE"]
check("A3 its strike: 2.5 x the expected move away, beyond the sold strike and not the hedge strike; hedge within half", S["strike"] >= 62650.0 * math.exp(2.5 * HV * math.sqrt(12 / 8760.0)) - 1e-6 and S["strike"] > 64000 and S["strike"] != 66400.0 and S["wentry"] <= 0.5 * S["entry"] and S["wstrike"] > S["strike"] and S["qty"] == 0.05, S)
ev = run(P, 12 * 3600 - 300, 63100.0); a1 = E_(ev, "ALERT"); ev2 = run(P, 12 * 3600 - 600, 63150.0)
check("B1 alert at 25 %, once", len(a1) == 1 and "25 %" in a1[0]["txt"] and not E_(ev2, "ALERT"), (a1, ev2))
ev = run(P, 12 * 3600 - 900, 63600.0); check("B2 alert at 50 %", len(E_(ev, "ALERT")) == 1 and "line 50 %" in E_(ev, "ALERT")[0]["txt"], ev)
ev = run(P, 12 * 3600 - 1200, 63950.0, hi=64010.0); a = E_(ev, "ALERT"); s = E_(ev, "SOLD")
check("B3 touch seen from the 5-minute high: TOUCHED alert and paper leg T sold (1.5 x the move)", len(a) == 1 and "TOUCHED" in a[0]["txt"] and len(s) == 1 and "T_CE" in P["legs"] and P["legs"]["T_CE"]["strike"] >= 63950.0 * math.exp(1.5 * HV * math.sqrt((12 * 3600 - 1200) / 31536000.0)) - 1e-6, ev)
ev = run(P, 12 * 3600 - 1500, 64200.0); check("B4 nothing twice", not E_(ev, "ALERT") and not E_(ev, "SOLD"), ev)
ev = run(P, 3600, 60000.0); cl = E_(ev, "CLOSED")
check("C1 BTC falls back, option nearly worthless: paper buy-back at 10 %, result positive, told whether its strike was touched", len(cl) == 2 and all("buy-back" in e["txt"] and "not touched" in e["txt"] for e in cl) and all(v["closed"] and v["pnl"] > 0 for v in P["legs"].values()), cl)
P = {}; run(P, 12 * 3600, 64100.0); K = P["legs"]["T_CE"]["strike"]; ev = run(P, 8 * 3600, K + 300.0, hi=K + 300.0); ev = run(P, 500, K + 300.0); cl = [e for e in E_(ev, "CLOSED") if e["key"] == "T_CE"]
check("C2 BTC runs through the paper strike: closed before expiry with a loss, marked TOUCHED", len(cl) == 1 and "TOUCHED" in cl[0]["txt"] and P["legs"]["T_CE"]["pnl"] < 0, cl)
P = {}; run(P, 12 * 3600, 64100.0); ev = run(P, -10, 60000.0, L=[]); check("C3 settled at expiry when still open", all(v["closed"] for v in P["legs"].values()) and all("settled" in e["txt"] for e in E_(ev, "CLOSED")), ev)
P = {}; ev = run(P, 12 * 3600, 64100.0, dear=True); ev2 = run(P, 12 * 3600 - 300, 64100.0, dear=True)
check("D1 hedge too dear: no paper sale, WAIT told once", not P.get("legs") and len(E_(ev, "WAIT")) == 2 and not E_(ev2, "WAIT"), ev)
P = {}; ev = run(P, 12 * 3600, 64100.0, nob=True); check("D2 no buyer at 10 USD: no paper sale", not P.get("legs"), ev)
P = {}; ev = run(P, 900, 64100.0); check("D3 under 20 minutes left: alert only", len(E_(ev, "ALERT")) == 1 and not P.get("legs"), ev)
P = {}; ev = run(P, 12 * 3600, 55900.0, L=legs(56000.0, "PE", 0.04, 53600.0)); S = P["legs"].get("T_PE")
check("E1 put side: same, strike below", S and S["strike"] < 56000 and S["wstrike"] < S["strike"] and S["qty"] == 0.04, ev)
P = {}; ev = run(P, 12 * 3600, 64100.0, L=[dict(l, closed=True) for l in legs()]); check("E2 main leg already closed: nothing", not ev, ev)
P = {}; run(P, 12 * 3600, 64100.0); P2 = dict(P); ev = TP.step(c, P, EXP + 80000, EXP + 86400, "N2", [], chain(60000.0, 6400), 60000.0, 60000.0, 60000.0, HV)
check("F1 new night: memory starts fresh, an open paper leg is not lost", P["night"] == "N2" and P["alerts"] == {} and set(P["legs"]) == {"T_CE", "E_CE"}, P)
bad = sum(1 for r in RES if not r); print("TRENDPAPER SELFTEST: %d checks, %d failed" % (len(RES), bad)); sys.exit(1 if bad else 0)
