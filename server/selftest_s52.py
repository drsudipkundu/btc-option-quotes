"""Self-test for stage 52 (offline, no orders, no network)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import s52
ok = bad = 0
def chk(c, m):
    global ok, bad
    print(("OK  " if c else "FAIL"), m); ok += bool(c); bad += (not c)

on = dict(on=True, fp=0.04)
calls = [dict(strike=k, mark=m) for k, m in [(100000, 900), (101000, 420), (102000, 160), (103000, 52), (104000, 30), (105000, 12)]]
puts = [dict(strike=k, mark=m) for k, m in [(100000, 880), (99000, 400), (98000, 150), (97000, 34), (96000, 20)]]
chk(s52.atm_floor(100100, calls, 105000, False, on) == 104000, "calls: first strike priced <= 4% of ATM (36) is 104000 -> floor moves in from 105000")
chk(s52.atm_floor(100100, puts, 96000, True, on) == 97000, "puts: first strike <= 35.2 is 97000 -> floor moves in from 96000")
chk(s52.atm_floor(100100, calls, 103000, False, on) == 103000, "never farther than the old floor (old 103000 kept)")
chk(s52.atm_floor(100100, calls, 105000, False, dict(on=False)) == 105000, "switch off -> old floor")
chk(s52.atm_floor(100100, calls, 9999999, False, on) == 9999999, "no strike (sentinel) -> unchanged")
storm = [dict(strike=k, mark=m) for k, m in [(100000, 900), (102000, 600), (104000, 400), (105000, 250)]]
chk(s52.atm_floor(100100, storm, 105000, False, on) == 105000, "stormy (far options still dear) -> floor stays at 105000")
chk(s52.atm_floor(100100, [dict(strike=104000, mark=0)], 105000, False, on) == 105000, "no prices -> old floor")
print("selftest_s52: %d tests, %d failed" % (ok + bad, bad))
sys.exit(1 if bad else 0)
