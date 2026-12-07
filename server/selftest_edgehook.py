"""edge gauge hook self-tests (7-Dec-2026). Uses the v7 test harness (fake exchange, temp folder, no network, no orders)."""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
exec(open(os.path.join(HERE, "selftest_v7.py")).read().split("# ---------------- T0")[0], globals())
import edgehook as EH


def gauge(d=1.8, l=1.6, date="2026-12-02", t="23:27"):
    g = dict(date=date, t=t, R=l)
    if d is not None:
        g["d_R"] = d
    jw("edge_gauge.json", g)


def run(on, d=1.8, l=1.6, no_hedge=False, date="2026-12-02", flagmode="off"):
    n, cl, msgs, clock = setup(flagmode=flagmode)
    jw("night_edge.json", dict(on=on))
    gauge(d, l, date)
    cl.no_hedge = no_hedge
    tick(n, cl, clock, 2330)
    return n, msgs


def plan(n):
    return (n.S.get("plan") or {}).get("trend")


def dec():
    p = os.path.join(TMP, "logs", "edge_decisions.csv")
    return open(p).read().splitlines()[-1] if os.path.exists(p) else ""


n, m = run(False)
check("E1 switched OFF + gauges high: size unchanged (plan 0.150, first half 0.075), logged + reported as WOULD", plan(n) == 0.15 and tot(n) == 0.075
      and "WOULD" in dec() and any("would size up" in x for x in m), (plan(n), tot(n), dec()[-80:]))
base_ce = tot(n, "CE")
n, m = run(True)
check("E2 ON, Deribit 1.8 + Delta 1.6 (flags off = x1.0): trend leg x1.5 (plan 0.225, first half ~0.112)", plan(n) == 0.225 and 0.11 <= tot(n) <= 0.1125 + 1e-9
      and any("EDGE GAUGE ON" in x for x in m), (plan(n), tot(n)))
check("E2b opposite leg untouched", tot(n, "CE") == base_ce, (tot(n, "CE"), base_ce))
check("E2c far-option rule for later split parts sees the size-up (rich_mult 1.5)", n.S.get("rich_night") == n.S.get("night") and n.S.get("rich_mult") == 1.5)
n, m = run(True, 1.6, 1.2)
check("E3 ON, Deribit 1.6 but Delta 1.2: no size-up", plan(n) == 0.15, plan(n))
n, m = run(True, 1.4, 1.35)
check("E3b ON, Deribit 1.4 (not > 1.5): no size-up", plan(n) == 0.15, plan(n))
n, m = run(True, None, 1.45)
check("E4 ON, Deribit missing, Delta 1.45 > 1.4: size-up", plan(n) == 0.225, plan(n))
n, m = run(True, None, 1.35)
check("E4b ON, Deribit missing, Delta 1.35: no size-up", plan(n) == 0.15, plan(n))
n, m = run(True, 1.6, 2.4)
check("E5 ON, gauges disagree (2.4 vs 1.6): no size-up + warning", plan(n) == 0.15 and "WARNING" in dec() and any("warning" in x for x in m), dec()[-90:])
n, m = run(True, date="2026-12-01")
check("E6 ON, old gauge reading (yesterday): no size-up", plan(n) == 0.15 and "no fresh gauge" in dec(), dec()[-60:])
n, m = run(True, no_hedge=True)
check("E7 ON, no far option on offer: no size-up", plan(n) == 0.15, plan(n))
os.remove(os.path.join(TMP, "state", "edge_gauge.json"))
n, cl, msgs, clock = setup(); jw("night_edge.json", dict(on=True)); tick(n, cl, clock, 2330)
check("E8 ON, gauge file missing: normal size", plan(n) == 0.15, plan(n))


class FB:
    lab = "NLIVE"
    def __init__(s, m=1.0):
        s.S = dict(night="2026-12-02", rich_night="2026-12-02", rich_mult=m); s.msg = []
    def log(s, x): pass
    def notify(s, a, b=""): s.msg.append(a)
    def hedge_ok(s, o, spot): return True


import datetime as _dt
now = _dt.datetime(2026, 12, 2, 23, 30, 5, tzinfo=EH.IST)
jw("night_edge.json", dict(on=True)); gauge()
b = FB(1.5); q, _ = EH.apply(b, now, "trend", {}, 60000, 0.225, "")
check("E9 night already x1.5 from the flags: stays x1.5 (never above)", abs(q - 0.225) < 1e-12, q)
b = FB(0.5); q, _ = EH.apply(b, now, "trend", {}, 60000, 0.075, "")
check("E10 'no flag' half-size night (x0.5) + gauge yes: x0.5 * 1.5 = x0.75 (as backtested, version e)", abs(q - 0.1125) < 1e-12 and b.S["rich_mult"] == 0.75, q)
b = FB(1.0); q, _ = EH.apply(b, now, "trend", {}, 60000, 0.15, "")
check("E10b flagged-unhedged night (x1.0) + gauge yes: x1.5", abs(q - 0.225) < 1e-12, q)
b = FB(); b.lab = "NV6"; q, _ = EH.apply(b, now, "trend", {}, 60000, 0.15, "")
check("E11 paper copies (not NLIVE) untouched", q == 0.15, q)
b = FB(); q, _ = EH.apply(b, now, "opp", {}, 60000, 0.05, "")
check("E12 non-trend legs untouched", q == 0.05, q)
jw("edge_gauge.json", "garbage"); b = FB(); q, _ = EH.apply(b, now, "trend", {}, 60000, 0.15, "")
check("E13 broken gauge file: size unchanged", q == 0.15, q)
src = open(os.path.join(HERE, "nightlive.py")).read()
check("E14 nightlive calls the hook inside try/except before the plan is saved", "EH.apply(self, now, tag, o, spot, rq, rnote)" in src and "edge gauge hook failed" in src)
bad = [r for r in RES if not r[1]]
print("%d tests, %d failed" % (len(RES), len(bad)))
sys.exit(1 if bad else 0)
