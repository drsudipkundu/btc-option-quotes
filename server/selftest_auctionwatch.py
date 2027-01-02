#!/usr/bin/env python3
"""self-test of auctionwatch.py: made-up prices, no network, nothing sent"""
import math, auctionwatch as A
n = [0, 0]
def ok(x, name):
    n[0] += 1
    if not x:
        n[1] += 1; print("FAIL", name)
def r(typ, k, bid, ask, mark): return dict(sym="%s-BTC-%d-020127" % (typ, k), typ=typ, strike=float(k), bid=bid, ask=ask, mark=mark)
c = dict(A.CFG); sp = 50000.0
f, s = A.fair(51000, "C", {50800: 9.0, 51200: 4.0}); ok(abs(f - 6) < 1e-6 and s == 2, "between = sqrt")
f, s = A.fair(51400, "C", {51000: 9.0, 51200: 4.0}); ok(abs(f - 16 / 9) < 1e-6 and s == 1, "one side call = b*b/a")
f, s = A.fair(48600, "P", {49000: 9.0, 48800: 4.0}); ok(abs(f - 16 / 9) < 1e-6 and s == 1, "one side put = b*b/a")
ok(A.fair(51000, "C", {50800: 9.0}) == (None, 0), "one strike only: no fair price")
ok(A.fair(51400, "C", {51000: 4.0, 51200: 9.0}) == (None, 0), "farther dearer: refused")
base = [r("C", 50800, 8.8, 9.2, 9.0), r("C", 51000, 3.9, 4.1, 4.0)]
P = {}; st = lambda s: "operational"
m = A.step(c, P, base, sp, 1, st); ok(m == [], "first look, all open: silent")
ok(A.step(c, P, base, sp, 1, st) == [], "nothing new: silent")
new = base + [r("C", 51200, 7.0, 5.0, 2.1)]
m = A.step(c, P, new, sp, 1, st)
ok(len(m) == 1 and "IN AUCTION" in m[0] and "mark price (Delta): 2.1" in m[0] and "fair price from nearby strikes: 1.8" in m[0], "crossed strike: message with mark and fair")
ok("one side only" in m[0] and "buy hedge up to 2.2, sell not below 1.3" in m[0] and "hedge first" in m[0], "limits one side")
ok(A.step(c, P, new, sp, 1, st) == [], "same auction: told once")
m = A.step(c, P, base + [r("C", 51200, 1.6, 2.0, 1.8)], sp, 1, st); ok(len(m) == 1 and "NOW OPEN: CALL 51200" in m[0], "opened: one message")
m = A.step(c, P, base + [r("C", 51200, 1.6, 2.0, 1.8), r("C", 51400, 0, 0, 0.9)], sp, 1, lambda s: "disrupted_post_only" if "51400" in s else "operational")
ok(len(m) == 1 and "IN AUCTION: CALL 51400" in m[0], "status post only: message")
m = A.step(c, P, base + [r("C", 51200, 1.6, 2.0, 1.8), r("C", 51400, 0, 0, 0.9), r("C", 51600, 0.5, 0.9, 0.6)], sp, 1, lambda s: "disrupted_post_only" if "51400" in s else "")
ok(len(m) == 1 and "NEW STRIKE: CALL 51600" in m[0], "new open strike: message")
ok(A.step(c, {}, [r("C", 60000, 7.0, 5.0, 2.0)], sp, 1, st) == [], "far beyond 12 %: ignored")
m = A.step(c, {}, new, sp, 1, st); ok(len(m) == 1 and "IN AUCTION" in m[0], "first look with an auction strike: told")
ok(A.rows([dict(symbol="C-BTC-51000-020127", strike_price="51000", mark_price="4.0", quotes=dict(best_bid="3.9", best_ask="4.1"))])[0]["ask"] == 4.1, "ticker reading")
# stage 72: third message before the opening
P = {}; A.step(c, P, base, sp, 1, st, 0)
A.step(c, P, new, sp, 1, st, 100)
ok(A.step(c, P, new, sp, 1, st, 100 + 24 * 60) == [], "before 25 minutes: silent")
moved = [r("C", 50800, 17.8, 18.2, 18.0), r("C", 51000, 7.9, 8.1, 8.0), r("C", 51200, 7.0, 5.0, 2.1)]
m = A.step(c, P, moved, sp, 1, st, 100 + 25 * 60)
ok(len(m) == 1 and "OPENS SOON: CALL 51200" in m[0] and "fair price from nearby strikes: 3.6" in m[0] and "in auction for 25 minutes" in m[0], "25 minutes: fresh limits")
ok(A.step(c, P, moved, sp, 1, st, 100 + 27 * 60) == [], "told once")
m = A.step(c, P, base + [r("C", 51200, 1.6, 2.0, 1.8)], sp, 1, st, 100 + 30 * 60); ok(len(m) == 1 and "NOW OPEN" in m[0] and not P["since"] and not P["warned"], "opened: memory cleared")
P = {"exp": 1, "seen": {"C-BTC-51200-020127": "auction"}, "primed": True}
P["seen"].update({r0["sym"]: "open" for r0 in base}); ok(A.step(c, P, new, sp, 1, st, 500) == [] and P["since"], "old memory without start time: clock starts now")
ok(A.step(dict(c, pre_min=0), P, new, sp, 1, st, 9999) == [], "pre_min 0 = off")
print("%d checks: %d failed" % tuple(n)); raise SystemExit(1 if n[1] else 0)
