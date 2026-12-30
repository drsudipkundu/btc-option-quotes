"""Self-test for stage 65 (no orders and no mails for options that have already expired). No exchange. Run: python selftest_s65.py"""
import os, sys, tempfile, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import nightlive as NL
IST = NL.IST; RES = []


def check(name, cond, detail=""):
    RES.append(bool(cond)); print("PASS" if cond else "FAIL", name, "" if cond else detail)


EXP = dt.datetime(2026, 12, 30, 17, 30, tzinfo=IST)


class CL:
    """like Delta: the option is gone from the list at 17:30"""
    def __init__(self, b): self.b = b; self.calls = 0
    def ticker(self, sym):
        self.calls += 1
        if self.b.t >= EXP: raise AttributeError("'NoneType' object has no attribute 'get'")
        return dict(bid=self.b.bid, ask=self.b.bid + 0.1, tick=0.1)


class Bot(NL.LiveNight):
    lab = "TEST"
    def __init__(self, legs, bid=0.0):
        self.S = dict(night="2026-12-29", exp=EXP.timestamp(), legs=legs, total_pnl=0.0, nights=0, finished=False)
        self.cfg = dict(NL.DEF); self.t = EXP; self.bid = bid; self.cl = CL(self); self.msgs = []; self.rows = []; self.done = []; self.orders = 0
    def notify(self, t, b=""): self.msgs.append((t, b))
    def log(self, *a): pass
    def row(self, *a): self.rows.append(a)
    def save(self): pass
    def check_books(self, *a): pass
    def _sweep(self, sym, side, n, px, ro, w): self.orders += 1; return n, self.bid, 0.0
    def _finish(self, now, why): self.done.append(why); self.S["legs"] = []


def leg(dir_="B", kind="wing", strike=52400.0, entry=3.0, side="CE"):
    return dict(id=1, dir=dir_, kind=kind, side=side, sym="%s-BTC-%d-301226" % (side[0], strike), strike=strike, entry=entry, qty=0.025, fee=0.0031, closed=False)


def at(b, h, m, s=0): b.t = dt.datetime(2026, 12, 30, h, m, s, tzinfo=IST); return b.t


for who, call in (("17:20 exit", lambda b: b._universal_exit(b.t, 48800.0, [])), ("sales stopped", lambda b: b.squareoff(b.t, 48800.0, []))):
    b = Bot([leg()]); at(b, 17, 25); r = call(b)
    check(who + ": before 17:30 with no buyer it still asks the price", b.cl.calls == 1 and r is False and not b.msgs)
    b = Bot([leg()], bid=0.2); at(b, 17, 25); r = call(b)
    check(who + ": before 17:30 with a buyer it is sold as before", b.orders == 1 and r is True and len(b.done) == 1)
    b = Bot([leg()]); n = 0
    for k in range(30):
        b.t = EXP + dt.timedelta(seconds=20 * k); n += bool(call(b))
    check(who + ": 17:30 to 17:40, 30 rounds: no mail, no price question, no order", not b.msgs and b.cl.calls == 0 and b.orders == 0 and n == 0, str(b.msgs[:1]))
    check(who + ": the leg stays on record until 17:40", len(b.open_legs()) == 1)
    at(b, 17, 40, 5); r = call(b)
    check(who + ": after 17:40 the night is finished once", r is True and len(b.done) == 1 and not b.open_legs() and not b.msgs)
    check(who + ": loss of the leftover is its cost and fee", abs(b.S["total_pnl"] + 3.0 * 0.025 + 0.0031) < 1e-9, str(b.S["total_pnl"]))
b = Bot([leg()]); at(b, 17, 40, 5); b._universal_exit(b.t, 53000.0, [])
check("a leftover that ended in the money is booked with its value", abs(b.S["total_pnl"] - (597.0 * 0.025 - 0.0031)) < 1e-9, str(b.S["total_pnl"]))
b = Bot([leg("S", "main", 50600.0, 13.0), leg()]); at(b, 17, 33); r = b._universal_exit(b.t, 48800.0, [])
check("a sold option left at 17:30: also quiet, still on record", r is False and not b.msgs and len(b.open_legs()) == 2)
at(b, 17, 40, 5); b._universal_exit(b.t, 48800.0, [])
check("and it is settled after 17:40", len(b.done) == 1 and abs(b.S["total_pnl"] - (13 - 3) * 0.025 + 2 * 0.0031) < 1e-9, str(b.S["total_pnl"]))
b = Bot([leg("S", "main", 50600.0, 13.0)]); b.S["exp"] = 0; at(b, 17, 33); b.t = dt.datetime(2026, 12, 30, 17, 25, tzinfo=IST); b.squareoff(b.t, 48800.0, [])
check("no expiry time on record: works as before", b.cl.calls >= 1)
print("S65 SELFTEST: %d checks, %d failed" % (len(RES), RES.count(False)))
sys.exit(1 if False in RES else 0)
