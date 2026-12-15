import datetime as dt, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import apiwatch as A
IST = A.IST
def T(h, m): return dt.datetime(2026, 12, 15, h, m, tzinfo=IST)
def H(now, fails_ago):  # history: one row per minute for 40 min, fails at the given minutes-ago
    ts = now.timestamp(); return [[ts - k * 60, 0 if k in fails_ago else 1, ""] for k in range(40, -1, -1)]
n = 0; bad = 0
def chk(name, cond):
    global n, bad
    n += 1
    if not cond: bad += 1; print("FAIL", name)
now = T(23, 0)
a, m = A.decide(now, H(now, []), "running", None, False, None); chk("stable -> nothing", a == [] and m is None)
a, m = A.decide(now, H(now, [20]), "running", None, False, None); chk("one old blip -> nothing", a == [])
a, m = A.decide(now, H(now, [20, 10, 8, 5]), "running", None, False, None); chk("4 scattered fails -> nothing", a == [])
a, m = A.decide(now, H(now, [20, 10, 8, 5, 3]), "running", None, False, None); chk("5 fails -> pause", a and a[0][0] == "pause" and m)
a, m = A.decide(now, H(now, [0]), "running", None, False, None); chk("only latest failed -> nothing", a == [])
a, m = A.decide(now, H(now, [0, 1]), "running", None, False, None); chk("latest 2 failed -> pause", a and a[0][0] == "pause")
a, m = A.decide(now, H(now, [35, 36, 37]), "running", None, False, None); chk("fails older than 30 min -> nothing", a == [])
a, m = A.decide(T(20, 0), H(T(20, 0), [0, 1]), "running", None, False, None); chk("outside 22:30-23:28 -> nothing", a == [])
a, m = A.decide(now, H(now, [0, 1]), "running", None, True, None); chk("open legs -> never pause", a == [])
a, m = A.decide(now, H(now, [0, 1]), "paused", None, False, None); chk("already paused by Sudip -> nothing", a == [] and m is None)
mine = dict(until=T(0, 0).timestamp())
a, m = A.decide(T(23, 10) + dt.timedelta(hours=1), H(now, []), "paused", mine, False, None); chk("own pause resumes at 00:00+", a and a[0][0] == "resume" and m is None)
a, m = A.decide(T(23, 10) + dt.timedelta(hours=1), H(now, []), "paused", mine, False, {"until": 1}); chk("maintenance pause held -> no resume", a == [])
a, m = A.decide(T(23, 10) + dt.timedelta(hours=1), H(now, []), "running", mine, False, None); chk("Sudip resumed already -> no action", a == [] and m is None)
print("%d tests, %d failed" % (n, bad)); sys.exit(1 if bad else 0)
