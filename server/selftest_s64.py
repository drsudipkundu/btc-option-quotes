"""STAGE 64 self-test (27-Dec-2026): MIX cost limit 25 % -> 20 %. Real LiveNight class, throw-away folder, no network, no orders."""
import os
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "selftest_wingmix.py")).read().split("# sold call 51,000 @ 40")[0]
exec(compile(src, os.path.join(HERE, "selftest_wingmix.py"), "exec"))
ok = 0
# sold call 51,000 @ 40: 25 % = 10 USD, 20 % = 8 USD. first strikes: 1.5 % 51,800 | 2 % 52,000 | 2.5 % 52,400 (>= 52,250) | 3 % 52,600 | 4 % 53,000
A = {51200: 30, 51400: 24, 51600: 18, 51800: 9.2, 52000: 8.6, 52200: 8.2, 52400: 7.0, 52600: 5, 52800: 4, 53000: 3.5, 53200: 3, 53400: 2.5}
L = dict(id=5, kind="main", dir="S", side="CE", strike=51000, entry=40.0, sym="C-BTC-51000")


def w(asks, hv=0.20, asks_p=None, leg=L, **sw):
    setsw(**sw); b = bot(chain(asks, asks_p), hv); l = dict(leg); b.S["legs"].append(dict(l)); return WM.pick_w(b, l, SPOT, 0.04), b


a, _ = w(A); check("1 limit 25 %%: takes 1.5 %% away at 9.2 USD (got %.3f)" % a, abs(a - 0.015) < 1e-9)
a, b = w(A, budget=0.20); check("2 limit 20 %%: goes out to 2.5 %% at 7.0 USD (got %.3f)" % a, abs(a - 0.025) < 1e-9)
check("3 the reason says 20 %", "20 % budget" in b.S["legs"][0]["w_mix_why"])
c = b._wing_cands(dict(b.S["legs"][0]), SPOT, 0.04)[0]
check("4 so the first hedge costs 20 %% or less and the extra hedge (stage 61-62) is allowed", c["ask"] <= 0.2 * 40 + 1e-9)
B = dict(A); B.update({51800: 7.9}); a, _ = w(B, budget=0.20); check("5 a near hedge at 7.9 is still taken", abs(a - 0.015) < 1e-9)
D = {k: 50.0 for k in A}; a, _ = w(D, budget=0.20); check("6 nothing cheap: normal 4 %", abs(a - 0.04) < 1e-9)
a, _ = w(D, hv=0.40, budget=0.20); check("7 moved night: still never farther than 2.5 %", abs(a - 0.025) < 1e-9)
P = {49000 - k: v for k, v in ((200, 30), (400, 24), (600, 18), (800, 9.2), (1000, 8.6), (1200, 8.2), (1400, 7.0), (1600, 5), (1800, 4), (2000, 3.5), (2200, 3))}
a, _ = w({}, asks_p=P, leg=dict(L, side="PE", strike=49000, sym="P-BTC-49000"), budget=0.20); check("8 puts the same", abs(a - 0.025) < 1e-9)
a, _ = w(A, on=False, budget=0.20); check("9 switch off: normal 4 %", abs(a - 0.04) < 1e-9)
print("S64 SELFTEST: %d checks, 0 failed" % ok)
