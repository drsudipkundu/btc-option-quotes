"""Self-test for stage 63 (get-out exit). Fake exchange of selftest_estop.py. No network, no real orders."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "selftest_estop.py")).read().split("# A: unprotected call")[0]
exec(compile(src, os.path.join(HERE, "selftest_estop.py"), "exec"))
import s63 as S63
RES.clear()
K, W = 62000, 63600
SK, SW = "C-BTC-%d-031226" % K, "C-BTC-%d-031226" % W


class X(FakeX):
    def __init__(self):
        FakeX.__init__(self); self.q, self.depth = {}, {}

    def ticker(self, sym):
        t = FakeX.ticker(self, sym)
        if sym in self.q:
            t = dict(t, bid=self.q[sym][0], ask=self.q[sym][1])
        return t

    def _http(self, m, path, params=None):
        sym = path.split("/")[-1]; t = self.ticker(sym); d = self.depth.get(sym, 100000)
        return {"result": {"buy": [{"price": t["bid"], "size": d}] if t["bid"] > 0 else [], "sell": [{"price": t["ask"], "size": d}] if t["ask"] > 0 else []}}


def new(spot=62300.0, ask=300.0, wbid=150.0, wq=0.10, hm=(3, 0), on=True, paper=False, **k):
    """call 62,000 sold 0.05 @ 40, call 63,600 held (0.10 = with the extra) @ 4. net premium 2.0 - 0.4 = 1.6 USD"""
    n, cl, msgs, clock = fresh()
    cl = X(); cl.spot = spot; n.cl = cl; n.ch = cl.chain()
    c = dict(on=on, paper=paper, a=1.0, h1=8, h0=4, lam=0.1, every_s=0); c.update(k); jw("night_s63.json", c)
    jw("night_s61.json", dict(on=False)); jw("night_s58.json", dict(on=False)); jw("night_estop.json", dict(on=False))
    n.cfg = LV.cfg(); n.logs = []; n.log = lambda s: n.logs.append(s)
    s = add(n, cl, "CE", K, "S", "main", 0.05, 40.0); add(n, cl, "CE", W, "B", "wing", wq, 4.0, cover=s["id"])
    cl.q[SK] = (ask - 5, ask); cl.q[SW] = (wbid, wbid + 5)
    clock[0] = at(*hm)
    return n, cl, msgs, clock, s


def go(n, clock, st=None): n._t63 = 0; return S63.tick(n, clock[0], n.cl.spot, 0.001, st)
def left(n): return [l for l in n.S["legs"] if not l["closed"]]


n, cl, msgs, clock, s = new(); v, why = S63.value(n, cl.spot, 0.001)
want = (40 - 300) * .05 + (150 - 4) * .10 - (min(6.23, 10.5) * .05 + min(6.23, 5.25) * .10) * 1.18
check("1 value of the night if all is closed now", abs(v - want) < 1e-6, (v, want))
check("2 net premium 1.6 USD", abs(S63.premium(n) - 1.6) < 1e-9)
check("3 worst at expiry: BTC exactly at the far option", abs(S63.worst(n, cl.spot) - ((40 - 1600) * .05 - 4 * .10)) < 1e-6, S63.worst(n, cl.spot))
r = go(n, clock)
check("4 value 0.6, 14.5 h left: wanted 1.6, nothing closed", r is False and len(left(n)) == 2 and any("wanted 1.60" in x for x in n.logs), n.logs[-1:])
n, cl, msgs, clock, s = new(wbid=165.0); stopped = []; r = go(n, clock, lambda: stopped.append(1))
check("5 value 2.1 above the premium: everything closed, one message", r is True and not left(n) and sum("GET-OUT EXIT" in m for m in msgs) == 1, msgs[:2])
check("6 result booked is what was promised (fees of the fake exchange apart)", 1.6 < n.S["total_pnl"] < 3.2, n.S["total_pnl"])
check("7 later parts of the night stopped; night finished; positions on Delta zero", stopped == [1] and n.S.get("finished") == "2026-12-02" and not any(cl.pos.values()), (n.S.get("finished"), cl.pos))
n, cl, msgs, clock, s = new(spot=61900.0, wbid=165.0); r = go(n, clock)
check("8 BTC on the safe side of the strike: nothing looked at", r is False and len(left(n)) == 2 and not n.logs)
n, cl, msgs, clock, s = new(hm=(11, 30)); r = go(n, clock)
check("9 6 h left: target halved to 0.80, value 0.6 is still under it", r is False and any("wanted 0.80" in x for x in n.logs), n.logs[-1:])
n, cl, msgs, clock, s = new(hm=(12, 30), day=3) if False else new(hm=(11, 30)); clock[0] = dt.datetime(2026, 12, 3, 13, 0, 5, tzinfo=IST); r = go(n, clock)
check("10 4.5 h left: target 0.2, value 0.6: closed", r is True and not left(n))
n, cl, msgs, clock, s = new(ask=400.0, wbid=80.0, wq=0.05); clock[0] = dt.datetime(2026, 12, 3, 15, 30, 5, tzinfo=IST); w = S63.worst(n, cl.spot); v = S63.value(n, cl.spot, 0.001)[0]; r = go(n, clock)
check("11 2 h left: loss 14.6 is more than 5 % of the worst (3.9): held", r is False and v < -14 and len(left(n)) == 2, (v, w, n.logs[-1:]))
n, cl, msgs, clock, s = new(ask=110.0, wbid=10.0, wq=0.05); clock[0] = dt.datetime(2026, 12, 3, 15, 30, 5, tzinfo=IST); v = S63.value(n, cl.spot, 0.001)[0]; r = go(n, clock)
check("12 2 h left: loss 3.5 is inside 3.9: small loss taken, all closed", r is True and -3.9 < v < -3 and not left(n), v)
n, cl, msgs, clock, s = new(wbid=165.0, paper=True); r = go(n, clock); r2 = go(n, clock); f = os.path.join(TMP, "logs", "getout_paper.csv")
check("13 paper: told once, one csv line, nothing closed", r is False and r2 is False and len(left(n)) == 2 and sum("GET-OUT (paper)" in m for m in msgs) == 1 and len(open(f).read().split()) >= 2 and len(open(f).readlines()) == 2)
n, cl, msgs, clock, s = new(wbid=165.0, on=False); r = go(n, clock); check("14 switch off: nothing", r is False and len(left(n)) == 2)
os.remove(os.path.join(TMP, "state", "night_s63.json")); r = go(n, clock); check("15 no switch file: nothing", r is False and len(left(n)) == 2)
n, cl, msgs, clock, s = new(wbid=165.0); cl.depth[SK] = 20; r = go(n, clock)
check("16 only 20 of 50 sold contracts on offer: no exit", r is False and len(left(n)) == 2 and any("only 20 of 50" in x for x in n.logs))
n, cl, msgs, clock, s = new(wbid=165.0); cl.depth[SW] = 20; v = S63.value(n, cl.spot, 0.001)[0]
check("17 far option can be sold only partly: the rest counts as worth nothing", v is not None and v < -9, v)
n, cl, msgs, clock, s = new(wbid=165.0); n.S["halt"] = "x"; r = go(n, clock); check("18 halted: nothing", r is False and len(left(n)) == 2)
n.S["halt"] = None; n.S["pend58"] = [1]; r = go(n, clock); check("19 an order not settled yet: waits", r is False and len(left(n)) == 2)
n, cl, msgs, clock, s = new(wbid=165.0); clock[0] = dt.datetime(2026, 12, 3, 17, 20, 5, tzinfo=IST); r = go(n, clock); check("20 last 15 minutes: left to the 17:20 exit", r is False and len(left(n)) == 2)
n, cl, msgs, clock, s = new(); s2 = add(n, cl, "PE", 58000, "S", "extra", 0.05, 30.0); s2.update(closed=True, exit=3.0, pnl=1.2); cl.pos["P-BTC-58000-031226"] = 0; v2 = S63.value(n, cl.spot, 0.001)[0]
check("21 a part closed earlier counts with its booked result", abs(v2 - want - 1.2) < 1e-6 and abs(S63.premium(n) - 3.1) < 1e-9, v2)
n, cl, msgs, clock, s = new(wbid=165.0); p = add(n, cl, "PE", 58000, "S", "extra", 0.05, 5.0); cl.q[p["sym"]] = (0.5, 1.0); r = go(n, clock)
check("22 the other sold side (put) is closed in the same go", r is True and not left(n) and not any(cl.pos.values()), cl.pos)
n, cl, msgs, clock, s = new(spot=57500.0); n.S["legs"].clear()
cl.pos.clear(); p = add(n, cl, "PE", 58000, "S", "main", 0.05, 40.0); add(n, cl, "PE", 56400, "B", "wing", 0.10, 4.0, cover=p["id"]); cl.q["P-BTC-58000-031226"] = (295.0, 300.0); cl.q["P-BTC-56400-031226"] = (165.0, 170.0); r = go(n, clock)
check("23 same on the put side", r is True and not left(n))
patched = "import s63 as S63" in open(LV.__file__).read()
check("24 nightlive.py carries the stage-63 call", patched)
n, cl, msgs, clock, s = new(wbid=165.0); n._t63 = 0; n._juice_t = time.time() if "time" in globals() else 0
r = n.step(clock[0], cl.spot, n.ch, None)
check("25 inside the live minute loop: closed, night finished", not left(n) and any("GET-OUT EXIT" in m for m in msgs), (r, n.logs[-3:]))
bad = [x[0] for x in RES if not x[1]]
print("S63 SELFTEST: %d checks, %d failed" % (len(RES), len(bad)))
sys.exit(1 if bad else 0)
