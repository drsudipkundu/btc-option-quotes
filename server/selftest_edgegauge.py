"""offline self-test of edgegauge.py (fake Delta + Deribit answers, no network, no messages)"""
import os, sys, json, math, tempfile, datetime as dt
T = tempfile.mkdtemp(); os.makedirs(T + "/state"); os.makedirs(T + "/logs"); os.environ["BOT_HOME"] = T
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import edgegauge as E
E.LOG = os.path.join(T, "logs", "edge_gauge.csv"); E.STF = os.path.join(T, "state", "edge_gauge.json")
IST, UTC = E.IST, E.UTC
ok = 0
def check(c, n, d=""):
    global ok; assert c, "%s %s" % (n, d); ok += 1; print("ok", ok, n)
now = dt.datetime(2026, 12, 7, 23, 27, tzinfo=IST); ts = now.timestamp()
S = 50000.0
closes = [S * math.exp(0.02 * (1 if i % 2 else -1)) for i in range(20)]       # daily moves of +-2 %
def public(path, params=None):
    if path == "/v2/tickers/BTCUSD":
        return {"result": {"spot_price": S, "mark_price": S}}
    if path.startswith("/v2/history/candles"):
        return {"result": [{"time": int(ts - (20 - i) * 86400) - 86400, "close": c} for i, c in enumerate(closes)]}
    if path == "/v2/tickers":
        d = params["expiry_date"]; dd = d[0:2] + d[3:5] + d[8:10]
        out = []
        for k in (49800, 50000, 50200):
            for t, px in (("C", 600.0), ("P", 600.0)):
                out.append({"symbol": "%s-BTC-%d-%s" % (t, k, dd), "quotes": {"best_bid": px - 10, "best_ask": px + 10, "mark_iv": 0.5}, "mark_price": px})
        return {"result": out}
    raise AssertionError(path)
def get(url):
    e = dt.datetime(2026, 12, 8, 8, 0, tzinfo=UTC); tag = "8DEC26"
    return {"result": [{"instrument_name": "BTC-%s-50000-C" % tag, "bid_price": 0.0095, "ask_price": 0.0105, "mark_price": 0.01, "underlying_price": S},
                       {"instrument_name": "BTC-%s-50000-P" % tag, "bid_price": 0.0095, "ask_price": 0.0105, "mark_price": 0.01, "underlying_price": S},
                       {"instrument_name": "BTC-9DEC26-50000-C", "mark_price": 0.5, "underlying_price": S}]}
o = E.measure(ts, public, get)
check(o["k"] == 50000 and abs(o["im"] - 0.024) < 1e-9, "Delta ATM straddle 1,200 on 50,000 = 2.4 %", o)
check(abs(o["hours"] - 18.05) < 0.1, "hours to Delta expiry ~18", o["hours"])
check(abs(o["sd14"] - 0.04) < 0.003, "14-day volatility ~4 %/day (alternating +-2 %)", o["sd14"])
exp_R = 0.024 / (math.sqrt(2 / math.pi) * o["sd14"] * math.sqrt(o["hours"] / 24))
check(abs(o["R"] - exp_R) < 1e-9 and o["would_mult"] == 1.0, "gauge formula; below 1.5 -> no change", o["R"])
check(abs(o["d_im"] - 0.02) < 1e-9 and abs(o["d_hours"] - 14.05) < 0.1, "Deribit next 08:00 UTC expiry, straddle 2 %", o)
sent = []
r = E.main(now, public, get, sender=sent.append)
check(r is not None and len(sent) == 1 and "watch only" in sent[0] and os.path.exists(E.LOG), "measured once, one Telegram line, logged")
check(E.main(now.replace(minute=28), public, get, sender=sent.append) is None and len(sent) == 1, "only once per night")
check(E.main(now.replace(hour=22), public, get, sender=sent.append, force=False) is None, "outside 23:26-23:29: nothing")
closes[:] = [S * math.exp(0.005 * (1 if i % 2 else -1)) for i in range(20)]
o2 = E.measure(ts, public, get)
check(o2["R"] > 1.5 and o2["would_mult"] == 1.5 and "x1.5 (not applied" in E.line(o2), "quiet BTC + same premium -> gauge > 1.5, reported only")
def bad(u): raise IOError("deribit down")
o3 = E.measure(ts, public, bad)
check("d_err" in o3 and "Deribit n/a" in E.line(o3), "Deribit unreachable: Delta gauge still measured")
src = open(os.path.join(HERE, "edgegauge.py")).read()
check("Live(" not in src and ".place(" not in src and "POST" not in src, "public data only, no account, no orders")
print("EDGEGAUGE SELFTEST OK (%d checks)" % ok)
