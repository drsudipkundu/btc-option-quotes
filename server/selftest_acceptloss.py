"""Self-test /acceptloss (offline: fake sizing module, fixed BTC price)."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import acceptloss as AL
ok = bad = 0
def chk(c, m):
    global ok, bad
    print(("OK  " if c else "FAIL"), m); ok += bool(c); bad += (not c)
class FakeSZ:
    c = dict(accepted_dd_inr=25000.0, worst_open_per001_inr=4963.0, open_mult=1.25, ref_spot=60500.0, scale_with_spot=True)
    @classmethod
    def load(k): return dict(k.c)
    @classmethod
    def save(k, v): k.c = dict(v)
st = {}
r = AL.cmd([], st, FakeSZ, 46500.0); chk("Rs 25,000" in r and "0.05" in r, "show: 25,000 -> base 0.05 at 46,500")
r = AL.cmd(["30000"], st, FakeSZ, 46500.0); chk("asks" in r and "0.06" in r and FakeSZ.c["accepted_dd_inr"] == 25000, "ask 30,000 -> base 0.06, nothing changed yet")
r = AL.cmd(["yes"], st, FakeSZ, 46500.0); chk("CHANGED" in r and FakeSZ.c["accepted_dd_inr"] == 30000, "yes within 3 min -> saved 30,000")
r = AL.cmd(["yes"], st, FakeSZ, 46500.0); chk("Nothing waiting" in r, "second yes does nothing")
r = AL.cmd(["90000"], st, FakeSZ, 46500.0); chk("REFUSED" in r and FakeSZ.c["accepted_dd_inr"] == 30000, "out of range refused")
AL.cmd(["40000"], st, FakeSZ, 46500.0); st["al_ask"] -= 200
r = AL.cmd(["yes"], st, FakeSZ, 46500.0); chk("Nothing waiting" in r and FakeSZ.c["accepted_dd_inr"] == 30000, "late yes (after 3 min) ignored")
r = AL.cmd(["abc"], st, FakeSZ, 46500.0); chk("Send a number" in r, "bad input")
print("selftest_acceptloss: %d tests, %d failed" % (ok + bad, bad)); sys.exit(1 if bad else 0)
