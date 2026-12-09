"""thin-leg watch self-test (9-Dec-2026): throw-away folder, pretend state file and Telegram; no network, no account."""
import os, sys, json, tempfile, shutil
CODE = os.path.dirname(os.path.abspath(__file__))
tmp = tempfile.mkdtemp(); os.makedirs(tmp + "/state"); os.makedirs(tmp + "/logs")
os.environ["BOT_HOME"] = tmp
sys.path.insert(0, CODE)
import thinwatch as T
assert T.HOME == tmp
ok = fail = 0
def check(name, cond, info=""):
    global ok, fail
    if cond: ok += 1; print("PASS", name)
    else: fail += 1; print("FAIL", name, "|", info)
def state(legs, night="2026-12-07"):
    json.dump(dict(night=night, legs=legs), open(tmp + "/state/night_nlive.json", "w"))
msgs = []
L = [dict(id=1, set="opp", kind="main", side="PE", sym="P-BTC-44000", strike=44000, qty=0.03, dir="S", entry=6.3, t="2026-12-07T23:31:00"),
     dict(id=2, set="wing", kind="wing", side="PE", sym="P-BTC-42000", strike=42000, qty=0.03, dir="B", entry=6.13, t="2026-12-07T23:31:20", cover=1),
     dict(id=3, set="trend", kind="main", side="CE", sym="C-BTC-51600", strike=51600, qty=0.045, dir="S", entry=15.5, t="2026-12-07T23:30:30"),
     dict(id=4, set="trend", kind="main", side="CE", sym="C-BTC-52400", strike=52400, qty=0.045, dir="S", entry=12.0, t="2026-12-07T23:30:40")]
state(L)
r = T.record(msgs.append)
check("W1 thin put: kept 0.17 of a 2000 gap = 0.01 %", len(r) == 1 and abs(r[0]["kept"] - 0.17) < 1e-9 and abs(r[0]["kept_pct"] - 0.01) < 1e-9, r)
check("W2 one Telegram line, marked information only", len(msgs) == 1 and "information only" in msgs[0] and "P-BTC-44000" in msgs[0], msgs)
check("W3 sold legs without protection are not listed", all(p["sold_sym"] != "C-BTC-52400" for p in r), r)
r = T.record(msgs.append)
check("W4 nothing new -> nothing written, no message", r == [] and len(msgs) == 1, (r, msgs))
L.append(dict(id=5, set="wing", kind="wing", side="CE", sym="C-BTC-53600", strike=53600, qty=0.045, dir="B", entry=7.1, t="2026-12-07T23:32:00", cover=3))
state(L)
r = T.record(msgs.append)
check("W5 a protection bought later is picked up once", len(r) == 1 and r[0]["sold_sym"] == "C-BTC-51600" and abs(r[0]["kept_pct"] - 0.42) < 1e-9 and len(msgs) == 2, r)
state(L, night="2026-12-08")
r = T.record(msgs.append)
check("W6 a new night with the same leg numbers is logged again (key includes the night)", len(r) == 2, len(r))
open(tmp + "/state/night_nlive.json", "w").write("{broken")
check("W7 unreadable state -> nothing, no crash", T.record(msgs.append) == [])
rows = open(tmp + "/logs/thin_leg.csv").read().splitlines()
check("W8 log has a header and 4 rows", len(rows) == 5 and rows[0].startswith("logged,night"), rows[:2])
shutil.rmtree(tmp, ignore_errors=True)
print("%d tests, %d failed" % (ok + fail, fail)); sys.exit(1 if fail else 0)
