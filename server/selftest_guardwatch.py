"""offline self-test of guardwatch.py (fake Delta account, no network, no messages)"""
import os, sys, json, tempfile, types, time
T = tempfile.mkdtemp(); os.makedirs(T + "/state"); os.environ["BOT_HOME"] = T
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
class FakeLive:
    pos = {}
    def __init__(self, a): pass
    def positions(self): return dict(FakeLive.pos)
sys.modules["liveorders"] = types.SimpleNamespace(Live=FakeLive, accounts=lambda: ["serverbot"])
import guardwatch as G, guard
guard.STATE_F = os.path.join(T, "state", "guard_state.json")
sent = []; G.notify = lambda s, b="": sent.append(s)
ok = 0
def check(c, n):
    global ok; assert c, n; ok += 1; print("ok", ok, n)
json.dump(dict(acct="serverbot", armed=True), open(T + "/state/night_live_cfg.json", "w"))
json.dump(dict(exp=time.time() + 3600, legs=[dict(sym="C-BTC-51400-071226", qty=0.045, dir="S", closed=False),
                                             dict(sym="C-BTC-53600-071226", qty=0.045, dir="B", closed=False)]), open(T + "/state/night_nlive.json", "w"))
check(G.live_expected("serverbot") == {"C-BTC-51400-071226": -45, "C-BTC-53600-071226": 45}, "expected positions from the bot's records")
FakeLive.pos = {"C-BTC-51400-071226": -45, "C-BTC-53600-071226": 45}
r = G.main(); check(r["ok"] and sent == [], "match: no message")
FakeLive.pos = {"C-BTC-51400-071226": -45}
G.main(); G.main(); check(sent == ["GUARD position mismatch on serverbot"], "mismatch told once only")
FakeLive.pos = {"C-BTC-51400-071226": -45, "C-BTC-53600-071226": 45}
G.main(); check(sent[-1] == "GUARD back in agreement on serverbot", "back in agreement told")
json.dump(dict(status="running"), open(T + "/state/ordertest_state.json", "w")); FakeLive.pos = {}
n = len(sent); G.main(); check(len(sent) == n, "order test running: not compared")
os.remove(T + "/state/ordertest_state.json")
json.dump(dict(acct="serverbot", armed=False), open(T + "/state/night_live_cfg.json", "w"))
check(G.live_expected("serverbot") == {}, "disarmed: nothing expected")
src = open(os.path.join(HERE, "guardwatch.py")).read()
check(".place(" not in src and ".cancel(" not in src and '"POST"' not in src, "no order code")
print("GUARDWATCH SELFTEST OK (%d checks)" % ok)
