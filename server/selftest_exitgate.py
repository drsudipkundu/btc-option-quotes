#!/usr/bin/env python3
"""STAGE 50 self-test (14-Dec-2026): speed-or-approach gate on exit-instead-of-protect (exitcheap.py). No network, temp BOT_HOME."""
import os, sys, json, tempfile, datetime as dt
T = tempfile.mkdtemp(); os.makedirs(T + "/state"); os.environ["BOT_HOME"] = T
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import exitcheap as XC
assert XC.HOME == T
ok = 0
def check(c, m):
    global ok
    if not c: print("FAIL:", m); sys.exit(1)
    ok += 1

UTC = dt.timezone.utc
t0 = dt.datetime(2026, 12, 15, 18, 0, tzinfo=UTC)


class Bot:
    def __init__(s, spot_now, B=30.0, H=40.0, gate=True):
        s.lab = "[T]"; s.cfg = {"wing": 0.04}; s._v7_ind = {"hv14": 0.6}
        s.S = {"night": "2026-12-15", "sale_spot": 50000.0, "sale_spot_n": "2026-12-15",
               "legs": [dict(id=1, set="main", kind="main", side="CE", sym="C-BTC-52000-161226", strike=52000.0, qty=0.05, dir="S",
                             entry=20.0, t=t0.isoformat(), closed=False, spot0=50000.0)]}
        s.B, s.H, s.closed, s.msgs, s.logs = B, H, [], [], []
        json.dump({"on": True, "ratio": 1.0, "gate": gate, "z": 1.5, "near": 0.02}, open(T + "/state/night_exitcheap.json", "w"))
    class _cl:
        def __init__(s, b): s.b = b
        def ticker(s, sym): return {"ask": s.b.B if sym.startswith("C-BTC-52000") else s.b.H}
    @property
    def cl(s): return Bot._cl(s)
    def _wing_cands(s, leg, spot, w): return [{"sym": "C-BTC-54000-161226"}]
    def _close(s, now, spot, leg, q, why): s.closed.append(why); leg["closed"] = True; return 1.0
    def notify(s, a, b): s.msgs.append(a + " " + b)
    def log(s, m): s.logs.append(m)


def run(bot, spot, hrs):
    now = t0 + dt.timedelta(hours=hrs)
    todo = [dict(bot.S["legs"][0])]
    return XC.check(bot, now, spot, todo)

# normal move for hv 0.6 over 1 h = 0.6/15.87/4.899 = 0.77 %
b = Bot(50000 * 1.003); keep, ch = run(b, 50000 * 1.003, 1.0)
check(not ch and len(keep) == 1 and not b.closed, "slow, far: no exit, keeps protecting")
check(any("held back" in l for l in b.logs), "held-back reason logged")
b = Bot(0); s_ = 50000 * 1.015; keep, ch = run(b, s_, 1.0)
check(ch and b.closed == ["CHEAPEXIT"], "fast run (1.5 % in 1 h = 1.9 x normal) -> exit")
check("fast run" in b.msgs[0], "message names the fast run")
b = Bot(0); s_ = 52000 / 1.015; keep, ch = run(b, s_, 10.0)
check(ch and b.closed == ["CHEAPEXIT"], "slow but within 2 % of the strike -> exit")
b = Bot(0, B=50.0, H=40.0); keep, ch = run(b, 50000 * 1.02, 1.0)
check(not ch and not b.closed, "buy-back dearer than protection -> never exits (stage 32 rule kept)")
b = Bot(0, gate=False); keep, ch = run(b, 50000 * 1.001, 1.0)
check(ch and b.closed == ["CHEAPEXIT"], "gate off -> old stage 32 behaviour")
b = Bot(0); b._v7_ind = {}; keep, ch = run(b, 50000 * 1.001, 1.0)
check(ch, "no HV14 -> old rule (exit allowed)")
# put side: BTC falling fast toward a sold put
b = Bot(0); L = b.S["legs"][0]; L.update(side="PE", sym="P-BTC-48000-161226", strike=48000.0)
b.B = 30.0
class _cl2:
    def ticker(s, sym): return {"ask": 30.0 if sym.startswith("P-BTC-48000") else 40.0}
Bot.cl = property(lambda s: _cl2())
keep, ch = run(b, 50000 * 0.985, 1.0)
check(ch, "put side: fast fall -> exit")
b = Bot(0); L = b.S["legs"][0]; L.update(side="PE", sym="P-BTC-48000-161226", strike=48000.0)
keep, ch = run(b, 50000 * 0.998, 3.0)
check(not ch, "put side: slow and far -> keep protecting")
print("selftest_exitgate: %d checks passed" % ok)
