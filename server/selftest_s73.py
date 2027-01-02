"""Self-test for stage 73 (keep looking after a too-dear decision). Fake exchange of selftest_estop.py. No network, no real orders."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "selftest_estop.py")).read().split("# A: unprotected call")[0]
exec(compile(src, os.path.join(HERE, "selftest_estop.py"), "exec"))
import s61 as S61
RES.clear()
K, W = 62000, 63600
SK, SW = "C-BTC-%d-031226" % K, "C-BTC-%d-031226" % W


class X(FakeX):
    """ask and offered size of chosen symbols can be set"""
    def __init__(self):
        FakeX.__init__(self); self.askx, self.depth = {}, {}

    def ticker(self, sym):
        t = FakeX.ticker(self, sym)
        if sym in self.askx:
            t = dict(t, ask=self.askx[sym], bid=max(0.0, round(self.askx[sym] - 0.5, 1)))
        return t

    def _http(self, m, path, params=None):
        sym = path.split("/")[-1]; t = self.ticker(sym)
        return {"result": {"buy": [{"price": t["bid"], "size": 100000}] if t["bid"] > 0 else [],
                           "sell": [{"price": t["ask"], "size": self.depth.get(sym, 100000)}] if t["ask"] > 0 else []}}


def new(on=True, sale=20.0, wpaid=3.0, wq=0.05, ask=2.8, **k):
    n, cl, msgs, clock = fresh()
    cl = X(); n.cl = cl; n.ch = cl.chain()
    jw("night_s61.json", dict(on=on, rel=0.2, mult=2, every_s=0, **k)); jw("night_s58.json", dict(on=False)); jw("night_estop.json", dict(on=False))
    n.cfg = LV.cfg(); n.logs = []; n.log = lambda s: n.logs.append(s)
    s = add(n, cl, "CE", K, "S", "main", 0.05, sale)
    if wq > 0:
        add(n, cl, "CE", W, "B", "wing", wq, wpaid, cover=s["id"])
    cl.askx[SW] = ask
    clock[0] = at(1, 0)
    return n, cl, msgs, clock, s


def go(n, clock): return S61.tick(n, clock[0], n.cl.spot)
def wq(n, s): return round(sum(l["qty"] for l in n.S["legs"] if l.get("kind") == "wing" and l.get("cover") == s["id"] and not l.get("closed")), 3)
def extra(n): return [l for l in n.S["legs"] if l.get("x61") is True]



def n73(wpaid=5.0, ask=1.0, hv=0.45, **k):
    k.setdefault("recheck", True); k.setdefault("min_pt", 0.005)
    n, cl, msgs, clock, s = new(wpaid=wpaid, ask=ask, split=0.5, pt=0.005, **k)
    n.S["hv14_night"] = hv
    return n, cl, msgs, clock, s

n, cl, msgs, clock, s = n73(ask=4.5); r = go(n, clock)
check("1 protection 25 % of sale: no extra at first", r is False and s["x61"] == "no" and not extra(n) and s.get("x61_sym") == SW)
r = go(n, clock); check("2 far option asks 4.5, above 20 % (4.0): still nothing", r is False and s["x61"] == "no" and not extra(n))
cl.askx[SW] = 3.9; r = go(n, clock)
check("3 asks 3.9 and touch chance 0.5 % or more: extra bought, held 2 times", r is True and wq(n, s) == 0.10 and extra(n)[0]["entry"] <= 4.0 + 1e-9 and s["x61"] == "done" and ok_books(n), (wq(n, s), extra(n)))
check("4 message says it was bought later", any("too dear for an extra" in m for m in msgs), msgs[-1:])
r = go(n, clock); check("5 nothing more on later looks", r is False and len(extra(n)) == 1)
n, cl, msgs, clock, s = n73(ask=4.5, hv=0.15); go(n, clock); cl.askx[SW] = 1.0; ch = S61.touch_chance(n, s, clock[0], cl.spot); r = go(n, clock)
check("6 cheap but touch chance under 0.5 %: not bought", ch < 0.005 and r is False and s["x61"] == "no" and not extra(n), ch)
n.S["hv14_night"] = 0.45; r = go(n, clock)
check("7 later the chance is 0.5 % or more again: bought (no time limit)", r is True and wq(n, s) == 0.10)
n, cl, msgs, clock, s = n73(ask=4.5); go(n, clock); clock[0] = at(9, 0); cl.askx[SW] = 1.0; r = go(n, clock)
check("8 hours later in the morning it still looks", r is True and wq(n, s) == 0.10, (r, s.get("x61")))
n, cl, msgs, clock, s = n73(recheck=False); go(n, clock); cl.askx[SW] = 0.5; r = go(n, clock)
check("9 recheck off: as before, never any extra", r is False and s["x61"] == "no" and not extra(n))
n, cl, msgs, clock, s = n73(ask=4.5); go(n, clock); s["closed"] = True; cl.askx[SW] = 0.5; r = go(n, clock)
check("10 sold option closed: nothing bought", r is False and not extra(n))
n, cl, msgs, clock, s = n73(ask=4.5); go(n, clock); n.S["halt"] = "x"; cl.askx[SW] = 0.5; r = go(n, clock)
check("11 halted: nothing bought", r is False and not extra(n))
n, cl, msgs, clock, s = n73(ask=4.5); go(n, clock); cl.askx[SW] = 3.0; cl.depth[SW] = 20; r = go(n, clock); a = wq(n, s); cl.depth[SW] = 100000; r2 = go(n, clock)
check("12 thin book: takes 20, then the rest", a == 0.07 and wq(n, s) == 0.10 and s["x61"] == "done" and ok_books(n), (a, wq(n, s)))
n, cl, msgs, clock, s = n73(wpaid=3.0, ask=2.8); r = go(n, clock)
check("13 cheap from the start: bought as before, old message", r is True and wq(n, s) == 0.10 and any("the normal protection cost 3.0" in m for m in msgs), msgs[-1:])
bad = [x[0] for x in RES if not x[1]]
print("S73 SELFTEST: %d checks, %d failed" % (len(RES), len(bad)))
sys.exit(1 if bad else 0)
