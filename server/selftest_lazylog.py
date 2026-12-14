#!/usr/bin/env python3
"""self-test for lazylog.py (14-Dec-2026). No network: a fake public API. Uses a temporary BOT_HOME, never the real files."""
import os, sys, tempfile, datetime as dt, csv, math
T = tempfile.mkdtemp()
os.environ["BOT_HOME"] = T
os.makedirs(os.path.join(T, "logs"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lazylog as LZ

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
ok = 0


def check(c, msg):
    global ok
    if not c:
        print("FAIL:", msg); sys.exit(1)
    ok += 1


H = "time_ist,variant,night,event,set,side,symbol,strike,qty_btc,price,fee_usd,pnl_usd,note".split(",")
rows = [
    ["2026-12-15 23:30:00", "v5asl", "2026-12-15", "BUY", "wing", "CE", "C-BTC-54000-161226", 54000, 0.1, 5.0, 0.02, 0, "hedge: far option for C-BTC-52000-161226"],
    ["2026-12-15 23:30:01", "v5asl", "2026-12-15", "SELL", "trend", "CE", "C-BTC-52000-161226", 52000, 0.1, 10.0, 0.04, 0, "x"],
    ["2026-12-15 23:30:02", "v5asl", "2026-12-15", "BUY", "wing", "PE", "P-BTC-39500-161226", 39500, 0.05, 5.4, 0.01, 0, "MIX protection"],
    ["2026-12-15 23:30:03", "v5asl", "2026-12-15", "SELL", "extra", "PE", "P-BTC-42000-161226", 42000, 0.05, 12.0, 0.02, 0, "x"],
]
p = os.path.join(T, "logs", "trades_night_nlive.csv")


def write(rs):
    with open(p, "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(H); w.writerows(rs)


write(rows)
t0 = dt.datetime(2026, 12, 15, 23, 30, tzinfo=IST).timestamp()
st = {"spot": 48000.0, "asks": {"C-BTC-54000-161226": 9.0, "P-BTC-39500-161226": None}}
calls = []


def G(path, params=None):
    calls.append(path)
    if path.startswith("/v2/history/candles"):
        if params["resolution"] == "1d":
            e = params["end"]
            return [{"time": e - (40 - i) * 86400, "close": 48000 * math.exp(0.03 * (1 if i % 2 else -1))} for i in range(40)]
        return [{"time": params["end"] - 60 * i - 60, "close": 48000.0} for i in range(35)]
    if path == "/v2/tickers/BTCUSD":
        return {"mark_price": st["spot"]}
    sym = path.split("/")[-1]
    a = st["asks"].get(sym)
    return {"quotes": {"best_bid": 1.0, "best_ask": a}, "mark_price": 3.0}


# pairing
L = LZ.legs_of(LZ.read_log())
c = L[("2026-12-15", "C-BTC-52000-161226")]; pu = L[("2026-12-15", "P-BTC-42000-161226")]
check(list(c["prot"]) == ["C-BTC-54000-161226"], "call protection paired by name")
check(list(pu["prot"]) == ["P-BTC-39500-161226"], "put protection paired by time and side")
check(len(LZ.open_legs(L, t0 + 600)) == 2, "two open legs")

# speed score
hv = LZ.hv14_at(t0, G)
check(hv and 0.3 < hv < 1.5, "hv14 computed %.3f" % (hv or 0))
z, why = LZ.speed("CE", 52000, 48000, 48000 * 1.002, 1.0, hv)
check(why == "" and z < 1, "small move does not fire (z %.2f)" % z)
z, why = LZ.speed("CE", 52000, 48000, 48000 * 1.03, 2.0, hv)
check(why == "speed" and z >= 1, "fast run fires (z %.2f)" % z)
z, why = LZ.speed("PE", 42000, 48000, 41900, 40.0, hv)
check(why in ("speed", "touch"), "touch fallback")
z, why = LZ.speed("PE", 42000, 48000, 48000 * 1.03, 2.0, hv)
check(why == "" and z < 0, "move away from a put does not fire")

# minute 1: nothing fires
LZ.run(t0 + 600, G)
check(not os.path.exists(LZ.TRG), "no trigger on a quiet minute")
S = LZ.load(); check(len(S["legs"]) == 2 and all("s0" in v for v in S["legs"].values()), "legs tracked with sale spot")
# minute 2: BTC runs up 3 % in 1 h -> call fires, put does not
st["spot"] = 48000 * 1.03
LZ.run(t0 + 3600, G)
tr = list(csv.DictReader(open(LZ.TRG)))
check(len(tr) == 1 and tr[0]["leg"] == "C-BTC-52000-161226" and tr[0]["ask"] == "9.0" and tr[0]["quote"] == "yes", "call trigger row with ask")
LZ.run(t0 + 3660, G)
check(len(list(csv.DictReader(open(LZ.TRG)))) == 1, "trigger recorded only once")
# BTC crashes -> put fires with NO quote
st["spot"] = 41000.0
LZ.run(t0 + 5 * 3600, G)
tr = list(csv.DictReader(open(LZ.TRG)))
check(len(tr) == 2 and tr[1]["quote"] == "NO", "put trigger without a quote recorded")

# close both legs: call bought back + its protection sold back at 2.0; put closed, protection sold back at 20
rows += [
    ["2026-12-16 10:00:00", "v5asl", "2026-12-15", "EXIT-90PCT", "trend", "CE", "C-BTC-52000-161226", 52000, 0.1, 1.0, 0.004, 0.9, "x"],
    ["2026-12-16 10:00:00", "v5asl", "2026-12-15", "EXIT-HEDGE", "wing", "CE", "C-BTC-54000-161226", 54000, 0.1, 2.0, 0.008, -0.3, "x"],
    ["2026-12-16 10:05:00", "v5asl", "2026-12-15", "EXIT-STOP", "extra", "PE", "P-BTC-42000-161226", 42000, 0.05, 900, 0.01, -40, "x"],
    ["2026-12-16 10:05:00", "v5asl", "2026-12-15", "EXIT-HEDGE", "wing", "PE", "P-BTC-39500-161226", 39500, 0.05, 20.0, 0.01, 0.7, "x"],
]
write(rows)
LZ.run(t0 + 11 * 3600, G)
O = {r["leg"]: r for r in csv.DictReader(open(LZ.OUTC))}
check(len(O) == 2, "two outcome rows")
oc = O["C-BTC-52000-161226"]
# actual = 0.5 paid - 0.2 back + 0.028 fee = 0.328; lazy = 0.9 - 0.2 + 0.028 = 0.728; saving = -0.4
check(abs(float(oc["actual_usd"]) - 0.328) < 1e-6 and abs(float(oc["lazy_usd"]) - 0.728) < 1e-6 and abs(float(oc["saving_usd"]) + 0.4) < 1e-6, "call saving -0.40")
op = O["P-BTC-42000-161226"]
check(op["saving_usd"] == "" and op["note"].startswith("NO QUOTE"), "put flagged unprotected")
check(LZ.load()["legs"] == {} and len(LZ.load()["done"]) == 2, "state cleared, legs marked done")
n = len(calls); LZ.run(t0 + 12 * 3600, G)
check(len(calls) == n, "no network calls when nothing is open")

# never-fired leg held to expiry: saving = full protection cost
rows2 = [
    ["2026-12-17 23:30:00", "v5asl", "2026-12-17", "BUY", "wing", "CE", "C-BTC-54000-181226", 54000, 0.1, 5.0, 0.02, 0, "hedge: far option for C-BTC-52000-181226"],
    ["2026-12-17 23:30:01", "v5asl", "2026-12-17", "SELL", "trend", "CE", "C-BTC-52000-181226", 52000, 0.1, 10.0, 0.04, 0, "x"],
]
write(rows + rows2)
st["spot"] = 48000.0
t1 = dt.datetime(2026, 12, 17, 23, 31, tzinfo=IST).timestamp()
LZ.run(t1, G)
exp = LZ.expiry_ts("C-BTC-52000-181226")
LZ.time.time = lambda: exp + 3600          # settle allowed
LZ.run(exp + 3600, G)
O = {r["leg"]: r for r in csv.DictReader(open(LZ.OUTC))}
o3 = O.get("C-BTC-52000-181226")
check(o3 is not None and o3["fired"] == "0" and abs(float(o3["saving_usd"]) - 0.52) < 1e-6, "quiet night held to expiry saves the protection cost 0.52")

# read-only: the module has no order/private call
src = open(LZ.__file__).read()
check("POST" not in src and "api_key" not in src.lower() and "delta_api" not in src, "no private API, no POST")
check("trades_night_nlive.csv" in src and "open(TLOG, \"w\"" not in src, "trade log only read")
LZ.report()
print("selftest_lazylog: %d checks passed" % ok)
