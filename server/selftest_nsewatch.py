"""offline test of nsewatch.py: no network, own temp folder, sends nothing"""
import datetime as dt, os, shutil, tempfile
import nsewatch as N
T = tempfile.mkdtemp(); N.ST_F, N.URL_F, N.ENV = (os.path.join(T, x) for x in "abc"); U = "https://203-0-113-5.sslip.io/health-check"
sent, ok = [], [True]
def send(t): sent.append(t); return ok[0]
def go(d, h, m, p): sent.clear(); return N.main(dt.datetime(2026, 12, d, h, m, tzinfo=N.IST), lambda u: p, send), list(sent)
N.subprocess.run = lambda *a, **k: type("R", (), dict(stdout="PUT-ADDRESS-HERE"))()
assert go(29, 9, 0, {})[0] == "no address yet"
for bad in ("http://203-0-113-5.sslip.io/health-check", "https://evil.example/health-check", U + "?x", "file:///etc/passwd"): assert N.good_url(bad) is None
N.subprocess.run = lambda *a, **k: type("R", (), dict(stdout=U + "\n"))()
assert go(29, 9, 4, {})[0] == "no address yet" and go(29, 9, 10, {"ok": True})[0] == "ok" and oct(os.stat(N.URL_F).st_mode)[-3:] == "600"
assert go(27, 11, 0, None)[0] == "outside hours" and go(29, 8, 28, None)[0] == "outside hours" and go(29, 15, 36, None)[0] == "outside hours"
assert go(29, 9, 12, None)[1] == [] and go(29, 9, 14, None)[1] == []; r = go(29, 9, 16, None)[1]; assert len(r) == 1 and "NOT answering" in r[0]
assert go(29, 9, 18, None)[1] == []; assert "STILL" in go(29, 10, 16, None)[1][0]; assert "again" in go(29, 10, 18, {"ok": True})[1][0]; assert go(29, 10, 20, {"ok": True})[1] == []
assert go(29, 10, 22, None)[1] == [] and go(29, 10, 24, {"ok": True})[1] == [], "a short blip must be silent"
P = {"ok": True, "nifty": "stopped"}
for i in range(4): assert go(29, 11, 2 * i, P)[1] == []
assert "not running" in go(29, 11, 8, P)[1][0] and go(29, 11, 10, P)[1] == [] and "working again" in go(29, 11, 12, {"ok": True, "nifty": "running"})[1][0]
for i in range(8): assert go(28, 11, 2 * i, P)[1] == [], "28-Dec must be silent"
ok[0] = False; [go(30, 9, 2 * i, None) for i in range(3)]; ok[0] = True; assert len(go(30, 9, 6, None)[1]) == 1, "unsent message must be tried again"
for w in ("order", "delta.exchange", "nightlive", "control"): assert w not in open(N.__file__).read().split('"""')[2]
shutil.rmtree(T); print("nsewatch selftest OK")
