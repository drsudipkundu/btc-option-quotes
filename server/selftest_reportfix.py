"""19-Dec-2026: runs reports.py the way cron does (as the main program), with the pretend data of selftest_reports.py. Nothing is sent."""
import os, sys, io, runpy, contextlib
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "selftest_reports.py")).read()
exec(compile(src.split("def put(")[0], "head", "exec"))
import json
def jw(f, d): json.dump(d, open(tmp + "/state/" + f, "w"))
jw("night_live_cfg.json", dict(armed=True, acct="serverbot", base=0.05, base_big=0.05, rule="v5asl", wing=0.04, flagmode="h"))
jw("night_moved_mult.json", dict(on=True, mult=2, procs=["nightlive.py"]))
A.read_all = lambda: (3860.0, 60000.0, [], 323.0, 85.0, lambda t: None, 323.0)
now = __import__("datetime").datetime.now(R.IST)
leg = dict(id=1, set="extra", kind="extra", side="PE", strike=57000.0, sym="P-BTC-57000-191226", qty=0.05, dir="S", entry=13.0, closed=False, pnl=0, fee=0.0, t=now.strftime("%Y-%m-%d 23:31:00"))
S = dict(night=now.strftime("%Y-%m-%d"), exp=time.time() + 60000, legs=[leg], plan=dict(extra=0.05), total_pnl=-370.57, fired=["extra"], nosale=dict(trend="trend: no call strike listed far enough"))
jw("night_nlive.json", S)
def run(what):
    sys.argv = ["reports.py", "show", what]; b = io.StringIO()
    with contextlib.redirect_stdout(b): runpy.run_path(tmp + "/reports.py", run_name="__main__")
    return b.getvalue()
bad = 0
def check(n, ok, x=""):
    global bad
    bad += 0 if ok else 1; print(("PASS " if ok else "FAIL ") + n, "" if ok else x)
t = run("plan"); check("plan as main program: size calculation shown, trend leg x2", "SIZE CALCULATION" in t and "NameError" not in t and "trend leg x2" in t, t)
t = run("decision"); check("decision as main program: volatility details shown", "not available" not in t and "x 2 (moved night" in t, t)
check("decision says why the other leg was not sold", "NOT SOLD: trend: no call strike" in t, t)
S["nosale"] = {}; jw("night_nlive.json", S); t = run("decision"); check("no such line when nothing was skipped", "NOT SOLD" not in t, t)
t = run("position"); check("position as main program", "POSITION" in t and "details of today's volatility not available" not in t, t)
check("nothing sent", not SENT and not MAILS)
shutil.rmtree(tmp, ignore_errors=True)
print("%d failed" % bad); sys.exit(1 if bad else 0)
