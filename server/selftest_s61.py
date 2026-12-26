"""Self-test for stage 61 (extra protection when it is cheap). Fake exchange of selftest_estop.py. No network, no real orders."""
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


n, cl, msgs, clock, s = new(on=False); r = go(n, clock)
check("1 switch off: nothing bought", r is False and wq(n, s) == 0.05 and not extra(n) and s.get("x61") is None)
os.remove(os.path.join(TMP, "state", "night_s61.json")); n, cl, msgs, clock, s = new(); os.remove(os.path.join(TMP, "state", "night_s61.json")); r = go(n, clock)
check("2 no switch file: nothing bought", r is False and not extra(n))
n, cl, msgs, clock, s = new(); r = go(n, clock); e = extra(n)
check("3 protection cost 3.0 = 15 % of the sale 20: extra bought, same far option, same quantity", r is True and len(e) == 1 and e[0]["sym"] == SW and e[0]["qty"] == 0.05 and wq(n, s) == 0.10, (r, e))
check("4 paid no more than the normal protection cost", e and e[0]["entry"] <= 3.0 + 1e-9, e)
check("5 recorded as a far option of that sold option, books equal Delta, told once", e and e[0]["cover"] == s["id"] and e[0]["kind"] == "wing" and ok_books(n) and sum("EXTRA HEDGE BOUGHT" in m for m in msgs) == 1, msgs[-2:])
r = go(n, clock); check("6 done: nothing more on later looks", r is False and len(extra(n)) == 1 and s["x61"] == "done")
n, cl, msgs, clock, s = new(wpaid=5.0, ask=1.0); r = go(n, clock)
check("7 protection cost 5.0 = 25 % of the sale: never any extra, even when it gets cheap later", r is False and s["x61"] == "no" and not extra(n) and go(n, clock) is False and not extra(n))
n, cl, msgs, clock, s = new(wq=0.03); r = go(n, clock)
check("8 normal protection not complete (0.03 of 0.05): waits, no decision yet", r is False and s.get("x61") is None and not extra(n))
add(n, cl, "CE", W, "B", "wing", 0.02, 3.4, cover=s["id"]); r = go(n, clock)
check("9 completed later at an average of 3.16 (15.8 %): extra bought up to 2 x", r is True and wq(n, s) == 0.10 and extra(n)[0]["entry"] <= 3.16 + 1e-9, (wq(n, s), extra(n)))
n, cl, msgs, clock, s = new(ask=3.5); r = go(n, clock)
check("10 far option now asks 3.5, more than the 3.0 paid: not bought, keeps trying", r is False and s["x61"] == "try" and not extra(n))
cl.askx[SW] = 2.0; r = go(n, clock)
check("11 later it asks 2.0: bought", r is True and extra(n)[0]["entry"] == 2.0 and wq(n, s) == 0.10 and s["x61"] == "done")
n, cl, msgs, clock, s = new(); cl.depth[SW] = 20; r = go(n, clock)
check("12 thin book (20 contracts offered): takes 20, keeps trying for the rest", r is True and wq(n, s) == 0.07 and s["x61"] == "try" and any("20 of 50" in m for m in msgs), (wq(n, s), msgs[-1:]))
cl.depth[SW] = 100000; r = go(n, clock)
check("13 next look: the other 30 bought, complete, books equal Delta", r is True and wq(n, s) == 0.10 and s["x61"] == "done" and ok_books(n))
n, cl, msgs, clock, s = new(); n.S["halt"] = "x"; r = go(n, clock)
check("14 halted: nothing bought", r is False and not extra(n))
n.S["halt"] = None; n.S["pend58"] = [dict(sym=SW, side="buy", ro=False)]; r = go(n, clock)
check("15 an earlier order not yet settled (stage 58): waits", r is False and not extra(n))
n.S["pend58"] = []; s["closed"] = True; r = go(n, clock)
check("16 sold option already closed: nothing bought", r is False and not extra(n))
n, cl, msgs, clock, s = new(); jw("limits.json", dict(max_order_btc=0.01, max_open_btc=20.0, daily_loss_usd=60.0)); r = go(n, clock)
check("17 size limit refuses the order: nothing bought, stops trying, logged", r is False and not extra(n) and s["x61"] == "done" and any("size limit" in x for x in n.logs), n.logs[-2:])
n, cl, msgs, clock, s = new(); cl.askx[SW] = 0.0; r = go(n, clock)
check("18 nobody offers the far option: nothing bought, keeps trying", r is False and s["x61"] == "try" and not extra(n))
n, cl, msgs, clock, s = new(sale=10.0, wpaid=3.0)
p = add(n, cl, "PE", 58000, "S", "extra", 0.05, 30.0); add(n, cl, "PE", 56400, "B", "wing", 0.05, 4.0, cover=p["id"]); cl.askx["P-BTC-56400-031226"] = 3.9
r = go(n, clock)
check("19 two sold options: only the one with cheap protection (put, 13 %) gets extra; the call (30 %) does not", r is True and wq(n, p) == 0.10 and wq(n, s) == 0.05 and s["x61"] == "no" and ok_books(n))
# inside the live seller
patched = "import s61 as S61" in open(LV.__file__).read()
check("20 nightlive.py carries the stage-61 call", patched)
if patched:
    n, cl, msgs, clock, s = new(); jw("night_s60.json", dict(on=True)); jw("night_exitcheap.json", dict(on=False))
    n._wing_retry_t = 0; r = n._wing_retry(clock[0], cl.spot)
    check("21 live: the hedge retry sees nothing missing before or after the extra", r is False and go(n, clock) is True and n._wing_retry(clock[0], cl.spot) is False and wq(n, s) == 0.10)
    s["closed"] = True; cl.pos[SK] = 0; cl.askx[SW] = 0.3
    for l in n.S["legs"]: l["rel_try"] = 0
    r = n._wing_release(clock[0], cl.spot)
    check("22 live: sold option closed, both far options worth little -> kept (stage 60), books equal Delta", r is False and wq(n, s) == 0.10 and ok_books(n))
# ---- stage 62: half always, half dynamic (touch chance)
def new62(hv, **k):
    n, cl, msgs, clock, s = new(split=0.5, pt=0.005, **k)
    if hv is None: n.S.pop("hv14_night", None)
    else: n.S["hv14_night"] = hv
    return n, cl, msgs, clock, s
n, cl, msgs, clock, s = new62(0.45); ch = S61.touch_chance(n, s, clock[0], cl.spot)
check("23 touch chance of a strike 3.3 % away, 16.5 h left, HV14 0.45 is about 9 %", ch is not None and 0.07 < ch < 0.12, ch)
r = go(n, clock)
check("24 chance 9 % (0.5 % or more): full extra, held 2 times", r is True and wq(n, s) == 0.10 and s["x61_mult"] == 2.0 and any("held 2 times" in m for m in msgs), (wq(n, s), msgs[-1:]))
n, cl, msgs, clock, s = new62(0.20); ch = S61.touch_chance(n, s, clock[0], cl.spot); r = go(n, clock)
check("25 quiet night (HV14 0.20): chance under 0.5 % -> only the first half, held 1.5 times", ch is not None and ch < 0.005 and r is True and wq(n, s) == 0.075 and s["x61_mult"] == 1.5 and s["x61"] == "done", (ch, wq(n, s)))
check("26 the message says why", any("held 1.5 times" in m and "only the first part" in m for m in msgs), msgs[-1:])
r = go(n, clock); check("27 nothing more later, books equal Delta", r is False and wq(n, s) == 0.075 and ok_books(n))
n, cl, msgs, clock, s = new62(None); r = go(n, clock)
check("28 HV14 not stored: chance unknown -> full extra as in stage 61", r is True and wq(n, s) == 0.10 and "could not be worked out" in s["x61_why"])
n, cl, msgs, clock, s = new62(0.20, wpaid=5.0); r = go(n, clock)
check("29 protection cost 25 %: still no extra at all", r is False and s["x61"] == "no" and wq(n, s) == 0.05)
n, cl, msgs, clock, s = new62(0.20); cl.depth[SW] = 10; r = go(n, clock)
check("30 thin book on a half night: takes 10, keeps trying for the other 15", r is True and wq(n, s) == 0.06 and s["x61"] == "try" and any("10 of 25" in m for m in msgs), (wq(n, s), msgs[-1:]))
cl.depth[SW] = 100000; r = go(n, clock); check("31 next look: complete at 1.5 times", r is True and wq(n, s) == 0.075 and s["x61"] == "done")
n, cl, msgs, clock, s = new(split=0.5, pt=0); n.S["hv14_night"] = 0.20; r = go(n, clock)
check("32 pt 0 in the switch file = stage 61 exactly (full extra)", r is True and wq(n, s) == 0.10)
n, cl, msgs, clock, s = new62(0.20); cl.spot = 61950.0; n.ch = cl.chain(); cl.askx[SW] = 2.8; ch = S61.touch_chance(n, s, clock[0], cl.spot); r = go(n, clock)
check("33 BTC right at the sold strike: chance high -> full extra even on a quiet night", ch > 0.5 and r is True and wq(n, s) == 0.10, (ch, wq(n, s)))
bad = [x[0] for x in RES if not x[1]]
print("S61 SELFTEST: %d checks, %d failed" % (len(RES), len(bad)))
sys.exit(1 if bad else 0)
