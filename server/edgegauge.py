#!/usr/bin/env python3
"""edgegauge.py (7-Dec-2026, Sudip) - EDGE GAUGE for the night sell, WATCH-ONLY step.
Gauge R = market's expected move (ATM call + put, as % of BTC) / the move BTC's own last-14-day volatility predicts for the
hours left. R > 1.5 = the market pays clearly more than BTC usually moves (backtest: those nights earn 2-4x more).
Planned use (version e): trend size x1.5 when R > 1.5, never above today's largest size. THIS STEP CHANGES NOTHING: it only
measures at ~23:27 IST, on Delta (sale expiry, 17:30 IST next day) and on Deribit (08:00 UTC expiry, as in the backtest),
writes logs/edge_gauge.csv + state/edge_gauge.json and sends one Telegram line. Public data only, no account access.
Cron: "26-29 * * * *"; acts once per night between 23:26 and 23:29 IST.   --now : measure immediately, print, send nothing."""
import os, sys, json, math, time, csv, datetime as dt, urllib.request

H = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
sys.path.insert(0, H)
IST = dt.timezone(dt.timedelta(hours=5, minutes=30)); UTC = dt.timezone.utc
LOG = os.path.join(H, "logs", "edge_gauge.csv")
STF = os.path.join(H, "state", "edge_gauge.json")
TRIG = 1.5
K = math.sqrt(2 / math.pi)


def sd14(closes):
    """st.dev. of the last 14 daily log returns"""
    c = closes[-15:]
    r = [math.log(c[i] / c[i - 1]) for i in range(1, len(c))]
    mu = sum(r) / len(r)
    return math.sqrt(sum((x - mu) ** 2 for x in r) / (len(r) - 1))


def mid(b, a, m):
    return (b + a) / 2 if b > 0 and a > 0 else m


def delta_side(now_ts, public=None):
    if public is None:
        import delta_api as d
        public = d.public
    from nightlogic import parse_chain, next_expiry_ts
    exp = next_expiry_ts(now_ts)
    date = dt.datetime.fromtimestamp(exp, UTC).strftime("%d-%m-%Y")
    ch = [o for o in parse_chain(public("/v2/tickers", {"contract_types": "call_options,put_options", "underlying_asset_symbols": "BTC",
                                                        "expiry_date": date})["result"]) if o["exp"] == exp]
    spot = float(public("/v2/tickers/BTCUSD")["result"]["spot_price"] or 0) or float(public("/v2/tickers/BTCUSD")["result"]["mark_price"])
    cs = public("/v2/history/candles", {"resolution": "1d", "symbol": "BTCUSD", "start": int(now_ts - 40 * 86400), "end": int(now_ts)})["result"]
    closes = [float(c["close"]) for c in sorted(cs, key=lambda c: c["time"]) if c["time"] + 86400 <= now_ts] + [spot]
    ks = sorted({o["strike"] for o in ch if o["typ"] == "CE"} & {o["strike"] for o in ch if o["typ"] == "PE"}, key=lambda k: abs(k - spot))
    if not ks:
        raise RuntimeError("no Delta call/put pair for expiry %s" % date)
    k = ks[0]
    c = next(o for o in ch if o["typ"] == "CE" and o["strike"] == k)
    p = next(o for o in ch if o["typ"] == "PE" and o["strike"] == k)
    cv, pv = mid(c["bid"], c["ask"], c["mark"]), mid(p["bid"], p["ask"], p["mark"])
    hrs = (exp - now_ts) / 3600.0
    s = sd14(closes)
    im = (cv + pv) / spot
    return dict(spot=spot, k=k, c=cv, p=pv, hours=hrs, im=im, sd14=s, R=im / (K * s * math.sqrt(hrs / 24.0)))


def deribit_side(now_ts, spot, s, get=None):
    get = get or (lambda u: json.load(urllib.request.urlopen(u, timeout=20)))
    rows = get("https://www.deribit.com/api/v2/public/get_book_summary_by_currency?currency=BTC&kind=option")["result"]
    e = dt.datetime.fromtimestamp(now_ts, UTC).replace(hour=8, minute=0, second=0, microsecond=0)
    if e.timestamp() <= now_ts:
        e += dt.timedelta(days=1)
    tag = "%d%s%s" % (e.day, e.strftime("%b").upper(), e.strftime("%y"))
    ex = [r for r in rows if r.get("instrument_name", "").split("-")[1:2] == [tag]]
    if not ex:
        raise RuntimeError("no Deribit options for %s" % tag)
    und = float(ex[0].get("underlying_price") or spot)
    by = {}
    for r in ex:
        _, _, k, t = r["instrument_name"].split("-")
        by[(float(k), t)] = r
    ks = sorted({k for (k, t) in by if (k, "C") in by and (k, "P") in by}, key=lambda k: abs(k - und))
    k = ks[0]
    def px(r):
        b, a, m = float(r.get("bid_price") or 0), float(r.get("ask_price") or 0), float(r.get("mark_price") or 0)
        return mid(b, a, m) * und
    im = (px(by[(k, "C")]) + px(by[(k, "P")])) / und
    hrs = (e.timestamp() - now_ts) / 3600.0
    return dict(d_k=k, d_hours=hrs, d_im=im, d_R=im / (K * s * math.sqrt(hrs / 24.0)))


def send(txt):
    try:
        import nightwatch as NW
        NW.tg_send(txt)
    except Exception as e:
        print("telegram failed:", type(e).__name__)


def measure(now_ts, public=None, get=None):
    out = dict(date=dt.datetime.fromtimestamp(now_ts, IST).strftime("%Y-%m-%d"), t=dt.datetime.fromtimestamp(now_ts, IST).strftime("%H:%M"))
    out.update(delta_side(now_ts, public))
    try:
        out.update(deribit_side(now_ts, out["spot"], out["sd14"], get))
    except Exception as e:
        out["d_err"] = str(e)[:80]
    out["would_mult"] = 1.5 if out["R"] > TRIG else 1.0
    return out


def line(o):
    d = (" | Deribit %.2f (%.1fh)" % (o["d_R"], o["d_hours"])) if "d_R" in o else " | Deribit n/a"
    act = "would size trend leg x1.5 (not applied: watch only)" if o["would_mult"] > 1 else "no change"
    return "EDGE GAUGE %s %s (watch only): Delta %.2f (ATM %d, %.1fh, expected move %.2f%%)%s -> %s" % (
        o["date"], o["t"], o["R"], o["k"], o["hours"], o["im"] * 100, d, act)


def main(now=None, public=None, get=None, sender=send, force=False):
    now = now or dt.datetime.now(IST)
    hm = now.hour * 100 + now.minute
    try:
        st = json.load(open(STF))
    except Exception:
        st = {}
    if not force and (not (2326 <= hm <= 2329) or st.get("date") == now.strftime("%Y-%m-%d")):
        return None
    o = measure(now.timestamp(), public, get)
    json.dump(o, open(STF + ".tmp", "w")); os.replace(STF + ".tmp", STF)
    new = not os.path.exists(LOG)
    keys = ["date", "t", "spot", "k", "c", "p", "hours", "im", "sd14", "R", "d_k", "d_hours", "d_im", "d_R", "d_err", "would_mult"]
    with open(LOG, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerow(o)
    sender(line(o))
    return o


if __name__ == "__main__":
    try:
        if "--now" in sys.argv:
            print(line(measure(time.time())))
        else:
            main()
    except Exception as e:
        print(time.strftime("%Y-%m-%d %H:%M"), "edgegauge failed:", type(e).__name__, str(e)[:200])
