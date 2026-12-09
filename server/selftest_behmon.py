"""behaviour monitor self-test (9-Dec-2026): throw-away folder, pretend price bars, pretend Telegram; no network, no account."""
import os, sys, json, tempfile, shutil, datetime as dt
CODE = os.path.dirname(os.path.abspath(__file__))
tmp = tempfile.mkdtemp(); os.makedirs(tmp + "/state"); os.makedirs(tmp + "/logs")
os.environ["BOT_HOME"] = tmp
sys.path.insert(0, CODE)
import behmon as B
assert B.HOME == tmp
IST = B.IST
ok = fail = 0
def check(name, cond, info=""):
    global ok, fail
    if cond: ok += 1; print("PASS", name)
    else: fail += 1; print("FAIL", name, "|", info)

PATH = {}          # night -> (high, low, close) ; spot 50000, call 51500 (3 %), put 48500
def public(path, params):
    s, e = params["start"], params["end"]
    night = dt.datetime.fromtimestamp(s, IST).strftime("%Y-%m-%d")
    hi, lo, cl = PATH[night]
    bars = []; t = s
    while t <= e:
        bars.append(dict(time=t, high=50100, low=49900, close=50000)); t += 300
    bars[len(bars) // 2].update(high=hi, low=lo)
    for b in bars:
        if b["time"] >= e - 1800: b["close"] = cl
    return {"result": bars}

def log_night(night):
    p = tmp + "/logs/hedge_exists.csv"; new = not os.path.exists(p)
    with open(p, "a") as f:
        if new: f.write("time_ist,night,side,sold_strike,spot,far_listed,far_on_offer,cheapest_ask,ask_near_4pc_strike,ask_near_4pc,sold_bid\n")
        f.write("%s 23:31,%s,PE,48500,50000,5,5,3,46500,3,20\n" % (night, night))
        f.write("%s 23:31,%s,CE,51500,50000,5,5,3,53500,3,20\n" % (night, night))

msgs = []
d0 = dt.date(2026, 10, 1)
nights = [(d0 + dt.timedelta(days=i)).strftime("%Y-%m-%d") for i in range(70)]
for i, n in enumerate(nights):
    log_night(n)
    PATH[n] = (50300, 49700, 50000)               # quiet: uses 20 %
PATH[nights[0]] = (50000, 48000, 48200)           # put side: touched, closed beyond (use 1.33, close 1.2)
PATH[nights[1]] = (51600, 49900, 50500)           # call side touched, came back
now = dt.datetime.combine(dt.date(2026, 12, 10), dt.time(9, 0), IST)
# B1 nothing recorded before expiry + 10 min
r = B.record(dt.datetime.combine(dt.date(2026, 10, 2), dt.time(17, 35), IST), public, msgs.append)
check("B1 a night is recorded only after expiry + 10 min", [x["night"] for x in r] == [], [x["night"] for x in r])
r = B.record(dt.datetime.combine(dt.date(2026, 10, 2), dt.time(17, 41), IST), public, msgs.append)
check("B2 first night recorded after 17:40", [x["night"] for x in r] == [nights[0]], [x["night"] for x in r])
h = B.history()
check("B3 put night: touched and closed beyond", h[0]["touch"] == "1" and h[0]["out"] == "1" and h[0]["side_hit"] == "PE" and abs(float(h[0]["use"]) - 4/3) < 0.01, h[0])
r = B.record(now, public, msgs.append)
h = {x["night"]: x for x in B.history()}
check("B4 all finished nights recorded once, no duplicates, tonight not yet", len(B.history()) == 69 and len(h) == 69 and nights[-1] not in h, len(B.history()))
check("B5 call night touched and came back", h[nights[1]]["touch"] == "1" and h[nights[1]]["out"] == "0" and h[nights[1]]["side_hit"] == "CE", h[nights[1]])
check("B6 quiet night uses about 20 %", abs(float(h[nights[5]]["use"]) - 0.2) < 0.01 and h[nights[5]]["touch"] == "0", h[nights[5]])
check("B7 no alarm on ordinary nights", not msgs and "No alarm" in B.line(), (msgs, B.line()))
check("B8 report line names last night and the counts", nights[-2] in B.line() and "closed beyond" in B.line(), B.line())
# B9 three closings beyond in the last 60 -> alarm once
for i, n in enumerate(nights[60:63]):
    PATH[n] = (50000, 48000, 48200)
os.remove(tmp + "/logs/behaviour.csv")
B.record(now, public, msgs.append)
check("B9 3 closings beyond in 60 nights -> one alarm", len(msgs) == 1 and "closed beyond the sold strike 3 times" in msgs[0], msgs)
B.alarm(now, msgs.append)
check("B10 same alarm not repeated", len(msgs) == 1, msgs)
check("B11 report line shows the alarm and says nothing changed", "ALARM" in B.line() and "nothing changed" in B.line(), B.line())
# B12 bad price data -> night skipped, no crash
log_night("2026-12-20"); PATH["2026-12-20"] = (1, 1, 1)
real = public
r = B.record(dt.datetime(2026, 12, 22, 9, 0, tzinfo=IST), lambda p, q: {"result": []}, msgs.append)
check("B12 no price bars -> night skipped, nothing crashes", r == [], r)
# B13 reports hook
import reports as R
S = dict(last_night=dict(night="2026-12-08", pnl=1.0), total_pnl=-3.0, nights=31)
t = R.daily_block(S)
if "behmon" in open(R.__file__).read():
    check("B13 daily report carries the behaviour line", "Behaviour monitor" in t and "Running total" in t, t)
else:          # the installer adds the report line after this test; the old report must still work untouched
    check("B13 report not yet patched: old daily report still works", "Running total" in t, t)
shutil.rmtree(tmp, ignore_errors=True)
print("%d tests, %d failed" % (ok + fail, fail))
sys.exit(1 if fail else 0)
