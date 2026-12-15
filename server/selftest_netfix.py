import sys, os, types
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import watchdog as W
W.time.sleep = lambda s: None
n = bad = 0
def chk(name, c):
    global n, bad
    n += 1
    if not c: bad += 1; print("FAIL", name)
import email.utils, time
good = lambda: ({"success": True}, email.utils.formatdate(time.time(), usegmt=True), 0.1)
stale = lambda: ({"success": True}, email.utils.formatdate(time.time() - 60, usegmt=True), 0.1)
def seq(*fs):
    it = iter(fs)
    def f():
        x = next(it)
        if isinstance(x, Exception): raise x
        return x()
    return f
def run(f):
    W._delta_once = f; p = []; W.check_delta(p); return [k for k, _, _ in p]
chk("all good -> no problem", run(seq(good)) == [])
chk("1 fail then good -> no problem", run(seq(Exception("502"), good)) == [])
chk("2 fails then good -> no problem", run(seq(Exception("502"), Exception("503"), good)) == [])
chk("3 fails -> delta_api", run(seq(Exception("502"), Exception("503"), Exception("500"))) == ["delta_api"])
chk("stale once -> no clock alarm", run(seq(stale, good)) == [])
chk("stale twice -> clock alarm", run(seq(stale, stale)) == ["clock"])
chk("stale then fail -> no clock alarm", run(seq(stale, Exception("502"))) == [])
print("%d tests, %d failed" % (n, bad)); sys.exit(1 if bad else 0)
