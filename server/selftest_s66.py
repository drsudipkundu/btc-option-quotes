"""Self-test for stage 66 (strikes under auction; emergency protection also inward). Fake exchange of selftest_estop.py. No network, no real orders."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "selftest_estop.py")).read().split("# A: unprotected call")[0]
exec(compile(src, os.path.join(HERE, "selftest_estop.py"), "exec"))
RES.clear()
def S(side, k): return "%s-BTC-%d-031226" % (side, k)


class X(FakeX):
    """strikes listed only between lo and hi; auction = price is shown, order is accepted, nothing is matched; status = what Delta says"""
    def __init__(self, lo=50000, hi=62600, auction=(), status=None, crossed=(), depth=100000, say=True):
        FakeX.__init__(self); self.lo, self.hi, self.auction, self.crossed, self.depth, self.say = lo, hi, set(auction), set(crossed), depth, say
        self.sent, self.ro, self.asked = [], [], 0
    def chain(self): return [o for o in FakeX.chain(self) if self.lo <= o["strike"] <= self.hi]
    def ticker(self, sym):
        t = FakeX.ticker(self, sym)
        return dict(t, bid=t["ask"] + 20) if sym in self.crossed else t
    def _http(self, m, path, params=None):
        sym = path.split("/")[-1]
        if "/products/" in path:
            self.asked += 1
            if not self.say: raise RuntimeError("HTTP 500")
            return {"result": {"trading_status": "disrupted_post_only" if sym in self.auction else "operational"}}
        t = self.ticker(sym); d = self.depth.get(sym, 100000) if isinstance(self.depth, dict) else self.depth
        return {"result": {"buy": [{"price": t["bid"], "size": d}], "sell": [{"price": t["ask"], "size": d}]}}
    def place(self, sym, side, size, price, reduce_only=False, cid=None):
        self.sent.append((sym, side, size)) if not reduce_only else self.ro.append((sym, side, size, price))
        if sym in self.auction or sym in self.crossed:
            o = dict(id=self.nid, state="open", size=size, unfilled=size, filled=0, avg=0.0, fee=0.0, reason=""); self.nid += 1; self.ords[o["id"]] = o; return dict(o)
        return FakeX.place(self, sym, side, size, price, reduce_only, cid)


def new(spot=62010.0, side="CE", K=62000, q=0.025, **k):
    n, cl, msgs, clock = fresh(); cl = X(**k); cl.spot = spot; n.cl = cl; n.ch = cl.chain()
    jw("night_s58.json", dict(on=False)); n.cfg = LV.cfg(); n.logs = []; n.log = lambda s: n.logs.append(s)
    n.slept = [0]; n.sleep = lambda s: n.slept.__setitem__(0, n.slept[0] + s)
    s = add(n, cl, side, K, "S", "main", q, 16.0); clock[0] = at(5, 57)
    n.S["cg"] = {"CE": dict(st=1, ref=60000.0, atr=2500.0), "PE": dict(st=1, ref=60000.0, atr=2500.0)}; n.gk_unhedged = True
    return n, cl, msgs, clock, s
def guardrun(n, clock): return n._crash_guard(clock[0], n.cl.spot, n.ch, ind())
def ins(n): return [(l["strike"], round(l["qty"], 3)) for l in n.S["legs"] if l.get("kind") == "ins" and not l["closed"]]
OLD = not hasattr(LV, "_x") and "stage 66" not in open(LV.__file__).read()

# last night: farthest strike is new and closed, the next ones trade
n, cl, m, c, s = new(auction=[S("C", 62600)]); guardrun(n, c)
check("1 farthest strike under auction: protection bought one strike nearer", ins(n) == [(62400.0, 0.025)], ins(n))
check("2 no order was sent to the closed strike", not any(x[0] == S("C", 62600) for x in cl.sent), cl.sent)
check("3 no waiting", n.slept[0] < 10, n.slept)
n, cl, m, c, s = new(auction=[S("C", 62600), S("C", 62400)]); guardrun(n, c)
check("4 two closed strikes: goes two nearer", ins(n) == [(62200.0, 0.025)], ins(n))
n, cl, m, c, s = new(crossed=[S("C", 62600)]); guardrun(n, c)
check("5 Delta says operational but bids are above asks: also skipped", ins(n) == [(62400.0, 0.025)], ins(n))
n, cl, m, c, s = new(say=False); guardrun(n, c)
check("6 status cannot be read: treated as open, farthest strike bought", ins(n) == [(62600.0, 0.025)], ins(n))
n, cl, m, c, s = new(); guardrun(n, c)
check("7 all open: same strike as before (farthest)", ins(n) == [(62600.0, 0.025)] and not any("NOT COMPLETE" in x for x in m), ins(n))
n, cl, m, c, s = new(hi=70000); guardrun(n, c)
check("8 long list: target 4 % beyond as before", ins(n) == [(64600.0, 0.025)], ins(n))
n, cl, m, c, s = new(auction=[S("C", k) for k in (62200, 62400, 62600)]); r = guardrun(n, c); guardrun(n, c)
check("9 everything closed: nothing bought, ONE message at once", ins(n) == [] and sum("EMERGENCY PROTECTION NOT COMPLETE" in x for x in m) == 1, m)
check("10 the guard stays armed", n.S["cg"]["CE"].get("st") == 1)
cl.auction = set(); n._s66c = {}; guardrun(n, c)
check("11 strike opens later: bought in the next round", ins(n) == [(62600.0, 0.025)], ins(n))
n, cl, m, c, s = new(hi=62000); guardrun(n, c)
check("12 list ends at the sold strike: same as before (that option itself is bought = flat), nothing inside it", all(k >= 62000 for k, _ in ins(n)), ins(n))
# thin book: rest goes to the next strike
n, cl, m, c, s = new(depth={S("C", 62600): 5}); guardrun(n, c)
check("13 thin farthest strike: the rest is bought nearer, total complete", round(sum(q for _, q in ins(n)), 3) == 0.025 and len(set(k for k, _ in ins(n))) == 2, ins(n))
# only a part can be bought: the stop on Delta stays for the rest
n, cl, m, c, s = new(depth={S("C", 62600): 5, S("C", 62400): 0, S("C", 62200): 0}); run(n, c[0], 61000.0); a0 = [o["size"] for o in cl.pending()]
guardrun(n, c); got = int(round(sum(q for _, q in ins(n)) * 1000)); run(n, c[0], 62010.0); p = cl.pending()
check("14 partly protected: stop on Delta stays for the rest", a0 == [25] and 0 < got < 25 and len(p) == 1 and p[0]["size"] == 25 - got, (a0, got, [o["size"] for o in p]))
n, cl, m, c, s = new(); run(n, c[0], 61000.0); guardrun(n, c); run(n, c[0], 62010.0)
check("15 fully protected: stop removed as before", cl.pending() == [], cl.pending())
# puts, mirrored
n, cl, m, c, s = new(spot=57990.0, side="PE", K=58000, lo=57400, hi=70000, auction=[S("P", 57400)]); guardrun(n, c)
check("16 put side: next nearer strike", ins(n) == [(57600.0, 0.025)], ins(n))
# normal protection (smart buy)
n, cl, m, c, s = new(spot=60500.0, auction=[S("C", 62600)]); s["entry"] = 400.0; n.cfg["wing"] = 0.005; n._buy_wings(c[0], cl.spot, [s])
w = [l["strike"] for l in n.S["legs"] if l.get("kind") == "wing"]
check("17 smart buy: closed strike never used, an open one bought", w and 62600.0 not in w and not any(x[0] == S("C", 62600) for x in cl.sent), (w, cl.sent))
n, cl, m, c, s = new(spot=60500.0, hi=62200, auction=[S("C", 62200)]); s["entry"] = 400.0; n.cfg["wing"] = 0.003; n._buy_wings(c[0], cl.spot, [s])
check("18 only strike closed: message says so", any("HEDGE NOT COMPLETE" in x and "not open yet" in x for x in m) and not cl.sent, m)
# orders in general
n, cl, m, c, s = new(auction=[S("C", 62600), s and S("C", 62000)]); r = n._order(S("C", 62600), "sell", 5, 50.0, False, 6)
check("19 no new sale on a closed strike", r == (0, 0.0, 0.0) and not cl.sent, (r, cl.sent))
n._order(S("C", 62000), "buy", 5, 9999.0, True, 6)
check("20 closing orders are never blocked", len(cl.ro) == 1, cl.ro)
a = cl.asked; [n._order(S("C", 62600), "buy", 5, 50.0, False, 6) for _ in range(5)]
check("21 Delta is asked once per strike in 10 s", cl.asked == a, (a, cl.asked))
bad = [r for r in RES if not r[1]]
print("%d checks, %d failed" % (len(RES), len(bad))); sys.exit(1 if bad else 0)
