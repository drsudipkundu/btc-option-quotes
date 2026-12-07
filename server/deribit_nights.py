#!/usr/bin/env python3
"""deribit_nights.py (7-Dec-2026, Sudip) - ONE-OFF: rebuild the Deribit night ATM straddle (the backtest's edge-gauge input) for
1 Oct .. yesterday from Deribit's free public trade history, same method as the backtest (atm.py): sale time 18:00 UTC (23:30 IST),
next 08:00 UTC expiry, ATM strike = nearest 500 to BTC, price = median traded price +-15 min, else Black-Scholes from nearby trades' IV.
Public data only, no account. Prints a small CSV (one line per night) + BTC daily closes for the 14-day volatility."""
import json, math, sys, time, datetime as dt, urllib.request, urllib.parse
UTC = dt.timezone.utc
API = "https://history.deribit.com/api/v2/public/"


def get(m, **p):
    for i in range(4):
        try:
            return json.load(urllib.request.urlopen(API + m + "?" + urllib.parse.urlencode(p), timeout=30))["result"]
        except Exception as e:
            err = e; time.sleep(2 + 3 * i)
    raise err


def trades(a, b):
    out, s = [], a
    while True:
        R = get("get_last_trades_by_currency_and_time", currency="BTC", kind="option", start_timestamp=s, end_timestamp=b,
                count=1000, include_old="true", sorting="asc")
        more, r = R.get("has_more"), R["trades"]
        out += r
        if not more or not r: return out
        s = r[-1]["timestamp"] + 1; time.sleep(0.15)


def ncdf(x): return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def bs(S, K, T, v, cp):
    v = max(v, 1e-4); d1 = (math.log(S / K) + 0.5 * v * v * T) / (v * math.sqrt(T)); d2 = d1 - v * math.sqrt(T)
    return S * ncdf(d1) - K * ncdf(d2) if cp == "C" else K * ncdf(-d2) - S * ncdf(-d1)


def med(x):
    x = sorted(x); n = len(x)
    return None if not n else (x[n // 2] if n % 2 else (x[n // 2 - 1] + x[n // 2]) / 2)


def night(d):
    t0 = dt.datetime(d.year, d.month, d.day, 18, tzinfo=UTC); e = t0 + dt.timedelta(hours=14)
    tag = "-%d%s%s-" % (e.day, e.strftime("%b").upper(), e.strftime("%y"))
    T0 = int(t0.timestamp() * 1000)
    tr = [x for x in trades(T0 - 3600 * 1000 - 900000, T0 + 3600 * 1000 + 900000) if tag in x["instrument_name"]]
    if not tr: return None
    near = sorted(tr, key=lambda x: abs(x["timestamp"] - T0))
    S0 = med([x["index_price"] for x in near[:5]])
    K = round(S0 / 500) * 500; T = 14 / 24 / 365
    row = dict(day=d.isoformat(), S0=round(S0, 2), K=K, n=len(tr))
    for cp in ("C", "P"):
        side = [x for x in tr if x["instrument_name"].endswith("-" + cp)]
        k_of = lambda x: float(x["instrument_name"].split("-")[2])
        w = [x for x in side if k_of(x) == K and abs(x["timestamp"] - T0) <= 900000]
        nb = [x for x in side if abs(x["timestamp"] - T0) <= 900000 and x.get("iv")] or [x for x in side if x.get("iv")]
        px, src = None, ""
        if w:
            px, src = med([x["price"] * x["index_price"] for x in w]), "trade"
        elif nb:
            iv = med([x["iv"] for x in sorted(nb, key=lambda x: abs(k_of(x) - K))[:3]]) / 100
            px, src = bs(S0, K, T, iv, cp), "model"
        if px is None: return None
        row[cp] = round(px, 2); row[cp + "src"] = src
    row["im"] = round((row["C"] + row["P"]) / S0, 6)
    return row


if __name__ == "__main__":
    start = dt.date(*map(int, (sys.argv[1] if len(sys.argv) > 1 else "2026-10-01").split("-")))
    end = dt.datetime.now(UTC).date() - dt.timedelta(days=1)
    print("DERIBIT NIGHTS day,S0,K,C,Csrc,P,Psrc,im,ntrades")
    d = start
    while d <= end:
        try:
            r = night(d)
            print("N," + (",".join(str(r[k]) for k in ("day", "S0", "K", "C", "Csrc", "P", "Psrc", "im", "n")) if r else d.isoformat() + ",none"))
        except Exception as ex:
            print("N,%s,error %s" % (d, str(ex)[:60]))
        d += dt.timedelta(days=1); time.sleep(0.2)
    c = get("get_tradingview_chart_data", instrument_name="BTC-PERPETUAL", resolution="1D",
            start_timestamp=int(dt.datetime(start.year, start.month, start.day, tzinfo=UTC).timestamp() * 1000) - 30 * 86400000,
            end_timestamp=int(time.time() * 1000))
    print("DAILY CLOSES (00:00 UTC open-time, close)")
    for t, cl in zip(c["ticks"], c["close"]):
        print("D,%s,%.2f" % (dt.datetime.fromtimestamp(t / 1000, UTC).date(), cl))
    print("DERIBIT NIGHTS DONE")
