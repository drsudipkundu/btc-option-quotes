"""Self-test for stage 59 (tail buy is not stopped by a halt). No exchange, no orders. Run: python selftest_s59.py"""
import os, sys, json, time
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "selftest_tail.py")).read().split("# legs x10 so the size")[0]
src = src.split('f = Fake(); r = TL.tick(f, at(3, 0), 54500')[0]
import io, contextlib
exec(compile(src, os.path.join(HERE, "selftest_tail.py"), "exec"))
import s59 as S59
SF = os.path.join(tmp, "state", "night_s59.json")
json.dump(dict(on=True), open(TL.CFG_F, "w"))
FULL = {"C-BTC-52000-111226": -1120.0, "C-BTC-54000-111226": 1120.0, "P-BTC-42000-111226": -500.0, "P-BTC-39500-111226": 500.0}
RES = []


def check(name, cond, detail=""):
    RES.append((name, bool(cond))); print("PASS" if cond else "FAIL", name, "" if cond else detail)


class H(Fake):
    def __init__(self, real=FULL, halt="x: C-BTC-54000 Delta 1 vs bot 2"):
        Fake.__init__(self); self.S["halt"] = halt; self.real = dict(real); self.down = False; self.reads = 0

    def real_positions(self):
        self.reads += 1
        if self.down: raise RuntimeError("502")
        return self.real


def on(v, **k):
    json.dump(dict(on=v, every_s=0, **k), open(SF, "w"))


def go(f, spot=54200, h=3): return TL.tick(f, at(h, 0), spot, chain(spot), IND)


base = Fake(); go(base); q0 = base.opened[0][4]
f = H(); go(f); check("1 no switch file: a halt stops the tail as before", not f.opened and not f.S.get("tail", {}).get("done"))
on(False); f = H(); go(f); check("2 switch off: as before", not f.opened)
on(True); f = H(); go(f)
check("3 halted, Delta agrees on the sold calls: tail bought, normal size, told", len(f.opened) == 1 and f.opened[0][4] == q0 and any("while HALTED" in m for m in f.msgs), (f.opened, q0, f.msgs))
go(f, 56000, 4); check("4 still once a night", len(f.opened) == 1)
f = H(dict(FULL, **{"C-BTC-52000-111226": -300.0})); go(f)
check("5 Delta shows fewer sold calls: smaller size, never larger", len(f.opened) <= 1 and (not f.opened or f.opened[0][4] < q0), f.opened)
s5 = f.S["tail"]; check("5b locked loss counted on Delta's 300 contracts", abs(s5["locked"] - 1995 * 0.3) < 0.1, s5)
f = H(dict(FULL, **{"C-BTC-52000-111226": -5000.0})); go(f)
check("6 Delta shows more than the record: size from the record", f.opened[0][4] == q0, f.opened)
f = H({k: v for k, v in FULL.items() if k[0] == "P"}); go(f); go(f)
check("7 no sold call on Delta: nothing bought, one message, tail not used up", not f.opened and sum("not needed" in m for m in f.msgs) == 1 and not f.S["tail"].get("done"), f.msgs)
f = H(dict(FULL, **{"C-BTC-52000-111226": 40.0})); go(f); check("8 Delta shows a BOUGHT call there: nothing bought", not f.opened)
f = H(); f.down = True; go(f); a = len(f.opened); f.down = False; go(f)
check("9 Delta unreadable: waits, then buys when it can be read", a == 0 and len(f.opened) == 1)
on(True); json.dump(dict(on=True, every_s=600), open(SF, "w")); f = H(); f.down = True; go(f); go(f); go(f); check("10 Delta is not asked at every step", f.reads == 1, f.reads)
on(True); f = H(); go(f, 53500); check("11 no trigger: nothing, Delta not asked", not f.opened and f.reads == 0)
f = H(halt=None); go(f); check("12 no halt: same as before, Delta not asked", f.opened == base.opened and f.reads == 0)
f = H(); f.cfg["armed"] = False; go(f); check("13 disarmed: nothing", not f.opened)
f = H(halt=None); f.S["pend58"] = [dict(ro=False, side="buy", sym="C-BTC-54000-111226")]; go(f); a = len(f.opened); f.S["pend58"] = []; go(f)
check("14 earlier buy not settled yet: tail waits and is not used up", a == 0 and len(f.opened) == 1)
f = H(); go(f, 39300); check("15 put side", len(f.opened) == 1 and f.opened[0][2] == "PE", f.opened)
fails = [r for r in RES if not r[1]]
print("S59 SELFTEST: %d checks, %d failed" % (len(RES), len(fails)))
sys.exit(1 if fails else 0)
