"""Self-test for stage 57 (exchange-stop fills never missed). Uses the fake exchange of selftest_estop.py. No network, no orders."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "selftest_estop.py")).read().split("# A: unprotected call")[0]
exec(compile(src, os.path.join(HERE, "selftest_estop.py"), "exec"))
import s57 as S57
RES.clear()


class Down:
    """Delta API dead: every call fails while self.dead; Delta itself (stops) keeps working"""
    def __init__(self, cl):
        self.cl, self.dead = cl, False
        for nm in ("chain", "ticker", "_http", "positions", "_p", "place", "order", "cancel"):
            setattr(self, nm, self._w(getattr(cl, nm)))

    def _w(self, fn):
        def h(*a, **k):
            if self.dead:
                raise RuntimeError("502 Bad Gateway")
            return fn(*a, **k)
        return h

    def __getattr__(self, k):
        return getattr(self.cl, k)


def base(on=True):
    n, cl, msgs, clock = fresh(); cl.spot = 60000
    jw("night_s57.json", dict(on=on, every_s=15, hold_h=3)); jw("night_estop.json", dict(on=True, limx=3.0))
    d = Down(cl); n.cl = d
    P = add(n, cl, "PE", 57000, "S", "main", 0.05, 30.0)
    run(n, at(23, 35, 2), 60000)
    return n, cl, d, msgs, clock, P


def step(n, cl, clock, now, spot):
    clock[0] = now; cl.spot = spot
    try:
        ch = n.cl.chain()
    except Exception:
        ch = cl.chain()            # step() itself copes with a dead API; the harness only needs some chain
    n.step(now, spot, ch, ind(up=True), False)


def run(n, now, spot):
    n.S.setdefault("estop", {})["t"] = 0
    n.ch = (n.cl.cl if isinstance(n.cl, Down) else n.cl).chain()
    return ES.tick(n, now, spot)


wingbuys = lambda cl: [x for x in cl.placed if x[1] == "buy" and x[0] != "x"]
# A  stop fills while the API is dead; API back: booked FIRST, no protection bought for the closed put
n, cl, d, msgs, clock, P = base()
d.dead = True; cl.move(56700)
check("A0 exchange stop filled on Delta while the bot was blind", cl.pos.get(P["sym"], 0) == 0)
cl.no_hedge = False; before = len(cl.placed)
d.dead = False; step(n, cl, clock, at(4, 0), 56700)
check("A1 API back: fill booked as EXIT-EXCHANGE-STOP", P["closed"] and any("EXCHANGE STOP filled" in m for m in msgs))
check("A2 no protection bought for the closed put", not any(x[0].startswith("P-") and x[1] == "buy" for x in cl.placed[before:]), cl.placed[before:])
check("A3 books match Delta", ok_books(n))
# B  API dead through the 15-min-before-expiry cancel and past expiry: record kept, booked when Delta answers
n, cl, d, msgs, clock, P = base()
d.dead = True; cl.move(56700)
run(n, dt.datetime.fromtimestamp(EXP - 600, IST), 56700)       # the stop would be cancelled here; read fails
check("B1 stop record kept as pending, not forgotten", n.S["estop"].get("pend"), n.S["estop"])
t1 = dt.datetime.fromtimestamp(EXP + 1200, IST); step(n, cl, clock, t1, 56500)
check("B2 Delta still dead after expiry: settlement waits, told once", not P["closed"] and sum("night not booked yet" in m for m in msgs) == 1)
step(n, cl, clock, dt.datetime.fromtimestamp(EXP + 1800, IST), 56500)
check("B3 still waiting, no second message", not P["closed"] and sum("night not booked yet" in m for m in msgs) == 1)
d.dead = False; step(n, cl, clock, dt.datetime.fromtimestamp(EXP + 2400, IST), 56500)
check("B4 Delta back: stop fill booked, not the expiry value", P["closed"] and P.get("exit", 0) > 30 and any("EXCHANGE STOP filled" in m for m in msgs), (P["closed"], P.get("exit")))
check("B5 pending list emptied", not n.S["estop"].get("pend"))
# C  dead more than 3 h after expiry: books anyway, asks to check by hand
n, cl, d, msgs, clock, P = base()
d.dead = True; cl.move(56700)
step(n, cl, clock, dt.datetime.fromtimestamp(EXP + 1200, IST), 56500)
step(n, cl, clock, dt.datetime.fromtimestamp(EXP + 3 * 3600 + 60, IST), 56500)
check("C1 after 3 h: night booked anyway, CHECK DELTA BY HAND sent", P["closed"] and any("CHECK DELTA BY HAND" in m for m in msgs))
# D  normal night, Delta fine: no hold, same as before
n, cl, d, msgs, clock, P = base()
step(n, cl, clock, dt.datetime.fromtimestamp(EXP + 1200, IST), 60000)
check("D1 Delta fine: settles at once, no messages from stage 57", P["closed"] and not any("not booked" in m or "BY HAND" in m for m in msgs))
# E  stop not filled, read fails once: later read shows it cancelled -> nothing booked, pending cleared
n, cl, d, msgs, clock, P = base()
d.dead = True; run(n, dt.datetime.fromtimestamp(EXP - 600, IST), 60000)
d.dead = False; step(n, cl, clock, dt.datetime.fromtimestamp(EXP - 500, IST), 60000)
check("E1 unfilled stop: cancelled on Delta later, pending cleared, nothing booked from it", cl.stops[1]["state"] == "cancelled" and not n.S["estop"].get("pend") and not any("EXCHANGE STOP" in m for m in msgs))
# F  switch off = stage 56 behaviour (no hold)
n, cl, d, msgs, clock, P = base(on=False)
d.dead = True; cl.move(56700)
step(n, cl, clock, dt.datetime.fromtimestamp(EXP + 1200, IST), 56500)
check("F1 switch off: no hold (old behaviour)", P["closed"] and not any("not booked" in m for m in msgs))
# G  pending survives the change of night
n, cl, d, msgs, clock, P = base()
d.dead = True; run(n, dt.datetime.fromtimestamp(EXP - 600, IST), 60000)
pend = dict(n.S["estop"]["pend"]); n.S["night"] = "2026-12-03"; ES._st(n)
check("G1 pending kept when a new night starts", n.S["estop"].get("pend") == pend)
fails = [r for r in RES if not r[1]]
print("S57 SELFTEST: %d checks, %d failed" % (len(RES), len(fails)))
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(1 if fails else 0)
