"""Self-test for stage 54 (moved-night multiplier for the live seller). Runs on a COPY of nightlogic.py in a temp folder."""
import os, sys, json, shutil, tempfile, types, importlib, subprocess
SRC = os.path.dirname(os.path.abspath(__file__))
T = tempfile.mkdtemp(prefix="s54t_"); os.makedirs(T + "/state")
os.environ["BOT_HOME"] = T
for f in ("nightlogic.py", "s54.py", "s54_patch.py"):
    shutil.copy(os.path.join(SRC, f), T)
for r in ("reports.py", "reports_behmon.py"):
    if os.path.exists(os.path.join(SRC, r)):
        shutil.copy(os.path.join(SRC, r), T)
sys.path.insert(0, T)
fails, n = [], 0
def ok(c, msg):
    global n; n += 1
    if not c: fails.append(msg); print("FAIL", msg)
import s54
CF = T + "/state/night_moved_mult.json"
def setc(d):
    if d is None:
        os.path.exists(CF) and os.remove(CF)
    else:
        json.dump(d, open(CF, "w")) if isinstance(d, dict) else open(CF, "w").write(d)
main = sys.modules["__main__"]
def asproc(name):
    main.__file__ = "/x/" + name
asproc("nightlive.py")
setc({"on": True, "mult": 2, "procs": ["nightlive.py"]}); ok(s54.mult() == 2, "live process gets 2")
ok(os.path.exists(T + "/state/s54_last.json"), "seen file written")
asproc("nightv6.py"); ok(s54.mult() == 3, "v6 keeps 3")
asproc("shadow.py"); ok(s54.mult() == 3, "shadow keeps 3")
asproc("nightlive.py")
setc({"on": False, "mult": 2}); ok(s54.mult() == 3, "switch off -> 3")
setc(None); ok(s54.mult() == 3, "no file -> 3")
setc("{bad json"); ok(s54.mult() == 3, "bad file -> 3")
setc({"on": True, "mult": 7}); ok(s54.mult() == 3, "mult 7 refused -> 3")
setc({"on": True, "mult": 0.5}); ok(s54.mult() == 3, "mult 0.5 refused -> 3")
setc({"on": True, "mult": "two"}); ok(s54.mult() == 3, "text mult -> 3")
setc({"on": True, "mult": 2.5}); ok(s54.mult() == 2.5, "mult 2.5 accepted")
setc({"on": True, "mult": 2}); ok(s54.report_mult() == 2, "report mult 2")
setc({"on": False, "mult": 2}); ok(s54.report_mult() == 3, "report mult off -> 3")
# patch the copy and check the plan
r = subprocess.run([sys.executable, T + "/s54_patch.py", T], capture_output=True, text=True); print(r.stdout.strip())
ok(r.returncode == 0 and "nightlogic PATCH OK" in r.stdout, "patch applies once")
r2 = subprocess.run([sys.executable, T + "/s54_patch.py", T], capture_output=True, text=True)
ok(r2.returncode == 3, "second patch refused (already patched)")
NL = importlib.import_module("nightlogic")
def plan(rule, hv14, c1=101.0, c2=100.0, hv365=0.5):
    fake = types.SimpleNamespace(rule=rule, size_base=lambda ind: 0.05)
    ind = dict(c1=c1, c2=c2, h1=c1, l1=c2, hv14=hv14, hv365=hv365, sma50=99.0)
    return {x["key"]: x for x in NL.Night.plan(fake, ind)}
setc({"on": True, "mult": 2, "procs": ["nightlive.py"]})
p = plan("v5a", 0.9); ok(abs(p["trend"]["qty"] - 0.10) < 1e-9, "moved night live: 0.05 x 2 = 0.10 (got %s)" % p["trend"]["qty"])
ok(abs(p["extra"]["qty"] - 0.05) < 1e-9, "opposite leg unchanged 0.05")
p = plan("v5a", 0.2); ok(abs(p["trend"]["qty"] - 0.05) < 1e-9, "normal night unchanged 0.05")
p = plan("v4a", 0.9); ok(abs(p["trend"]["qty"] - 0.10) < 1e-9, "v4a rule unchanged (its own x2)")
asproc("nightv6.py"); p = plan("v5a", 0.9); ok(abs(p["trend"]["qty"] - 0.15) < 1e-9, "paper process keeps 0.15")
asproc("nightlive.py"); setc({"on": False}); p = plan("v5a", 0.9); ok(abs(p["trend"]["qty"] - 0.15) < 1e-9, "switch off -> 0.15")
sys.modules["s54"] = None  # import s54 now fails
setc({"on": True, "mult": 2}); p = plan("v5a", 0.9); ok(abs(p["trend"]["qty"] - 0.15) < 1e-9, "s54 import fails -> safe 0.15")
for rr in ("reports.py", "reports_behmon.py"):
    if os.path.exists(T + "/" + rr):
        t = open(T + "/" + rr).read()
        ok("3 if moved else 1" not in t and "def _s54rm" in t, rr + " text follows the switch")
        rc = subprocess.run([sys.executable, "-m", "py_compile", T + "/" + rr]).returncode
        ok(rc == 0, rr + " compiles")
shutil.rmtree(T, ignore_errors=True)
print("selftest_s54: %d tests, %d failed" % (n, len(fails)))
sys.exit(1 if fails else 0)
