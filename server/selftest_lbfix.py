"""10-Dec-2026 letterbox fix self-test: reads the LAST 10 requests; warns when a new install replaces a waiting one. Offline."""
import os, sys, json, tempfile, shutil, time
CODE = os.path.dirname(os.path.abspath(__file__))
tmp = tempfile.mkdtemp(); os.makedirs(tmp + "/state"); os.makedirs(tmp + "/logs")
shutil.copy(os.path.join(CODE, "letterbox.py"), tmp)
os.environ["BOT_HOME"] = tmp; sys.path.insert(0, tmp)
import letterbox as LB
R = []
def ck(n, c, d=""):
    R.append(c); print("%s %s %s" % ("PASS" if c else "FAIL", n, d))
sha = "a" * 40
now = time.time()
cmds = [dict(id="old%02d" % k, t=now, do="nothing", args=[]) for k in range(12)]
seen, sent = [], []
LB.answer = lambda s, b: sent.append(s)
LB.run = lambda do, a: (seen.append(do), "ok")[1]
LB.run_approved = lambda: None
LB.jsave(LB.ST_F, dict(sha="b" * 40, done=[]))
LB.curl = lambda url, extra=(): sha if "commits" in url else json.dumps(dict(commands=cmds))
LB.look()
st = LB.jload(LB.ST_F)
ck("L1 the newest 10 are read", "old11" in st["done"] and "old02" in st["done"], st["done"])
ck("L2 the oldest 2 are not read", "old00" not in st["done"] and "old01" not in st["done"])
ck("L3 each answered once", len(sent) == 10, len(sent))
LB.look(); ck("L4 same version: nothing repeated", len(sent) == 10)
r1 = LB.request_install("i1", ["install_a.sh"], "first", sha)
r2 = LB.request_install("i2", ["install_b.sh"], "second", sha)
ck("L5 first request: no replace note", "replaces" not in r1)
ck("L6 second request names the one it replaces", "replaces the earlier waiting update i1" in r2, r2.splitlines()[0])
ck("L7 the newest one is the waiting one", LB.jload(LB.PEND_F)["id"] == "i2")
shutil.rmtree(tmp, ignore_errors=True)
print("%d tests, %d failed" % (len(R), R.count(False)))
sys.exit(0 if all(R) else 1)
