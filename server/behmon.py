#!/usr/bin/env python3
"""behmon.py (9-Dec-2026, Sudip) - NIGHT BEHAVIOUR MONITOR for the live night sell. REPORT + ALARM ONLY: reads the bot's own
once-a-night strike log (logs/hedge_exists.csv) and public BTC prices; never touches the account, never changes a setting.

For every finished night: how far BTC went towards the main sold strike (share of the distance used, worst side), whether it
touched it, and whether it closed beyond it (average of the last 30 minutes before the 17:30 IST expiry, as in the backtest).
Written to logs/behaviour.csv. One line goes into the daily reports; a Telegram ALARM is sent once when a reading goes beyond
anything seen in the 6.9-year history (agreed 9-Dec):
   closed beyond the sold strike >= 3 times in the last 60 nights   (history: 0.7 % of the time, never more than 3)
   touches >= 7 in the last 90 nights                                (history: never more than 6)
   average distance used over the last 60 nights > 45 %              (history: 80th percentile 36 %; needs >= 30 nights)
The alarm says "review" - it changes nothing by itself.
   python behmon.py            record finished nights (cron, hourly; quiet when nothing new)
   python behmon.py show       print the report line"""
import os, sys, csv, json, time, datetime as dt

HOME = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
SRC = os.path.join(HOME, "logs", "hedge_exists.csv")
OUT = os.path.join(HOME, "logs", "behaviour.csv")
STF = os.path.join(HOME, "state", "behaviour_alarm.json")
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
UTC = dt.timezone.utc
LIM = dict(out_n=60, out_max=3, touch_n=90, touch_max=7, use_n=60, use_max=0.45, use_min_nights=30)
KEYS = ["night", "sale_ist", "spot", "call_strike", "put_strike", "high", "low", "close", "use", "close_use", "touch", "out", "side_hit"]


def nights_from_log(path=SRC):
    """{night: dict(sale=datetime IST, spot, CE=strike, PE=strike)} from the bot's first-sale log (first row per night and side)"""
    out = {}
    try:
        with open(path) as f:
            for r in csv.DictReader(f):
                n = r.get("night")
                if not n:
                    continue
                d = out.setdefault(n, dict(sale=dt.datetime.strptime(r["time_ist"], "%Y-%m-%d %H:%M").replace(tzinfo=IST), spot=float(r["spot"])))
                if r["side"] in ("CE", "PE") and r["side"] not in d:
                    d[r["side"]] = float(r["sold_strike"])
    except FileNotFoundError:
        pass
    return out


def expiry(night):
    d = dt.datetime.strptime(night, "%Y-%m-%d").replace(tzinfo=IST) + dt.timedelta(days=1)
    return d.replace(hour=17, minute=30)


def candles(start, end, public=None):
    if public is None:
        import delta_api as d
        public = d.public
    r = public("/v2/history/candles", {"resolution": "5m", "symbol": "BTCUSD", "start": int(start), "end": int(end)})["result"]
    return sorted(((int(c["time"]), float(c["high"]), float(c["low"]), float(c["close"])) for c in r), key=lambda x: x[0])


def measure(night, d, public=None):
    e = expiry(night).timestamp()
    cs = candles(d["sale"].timestamp(), e, public)
    if len(cs) < 24:
        raise RuntimeError("only %d price bars for %s" % (len(cs), night))
    win = [c for c in cs if c[0] <= e - 600]
    hi, lo = max(c[1] for c in win), min(c[2] for c in win)
    last = [c[3] for c in cs if e - 1800 <= c[0] < e] or [cs[-1][3]]
    close = sum(last) / len(last)
    S0 = d["spot"]
    use, cuse, hit = [], [], ""
    if d.get("CE") and d["CE"] > S0:
        use.append(((hi - S0) / (d["CE"] - S0), "CE")); cuse.append((close - S0) / (d["CE"] - S0))
    if d.get("PE") and d["PE"] < S0:
        use.append(((S0 - lo) / (S0 - d["PE"]), "PE")); cuse.append((S0 - close) / (S0 - d["PE"]))
    if not use:
        raise RuntimeError("no sold strike on the far side of BTC for %s" % night)
    u, hit = max(use)
    cu = max(0.0, max(cuse))
    return dict(night=night, sale_ist=d["sale"].strftime("%Y-%m-%d %H:%M"), spot=round(S0, 1), call_strike=d.get("CE", ""), put_strike=d.get("PE", ""),
                high=round(hi, 1), low=round(lo, 1), close=round(close, 1), use=round(u, 3), close_use=round(cu, 3),
                touch=int(u >= 1.0), out=int(cu > 1.0), side_hit=hit if u >= 1.0 else "")


def history(path=OUT):
    try:
        with open(path) as f:
            return list(csv.DictReader(f))
    except FileNotFoundError:
        return []


def record(now=None, public=None, sender=None):
    now = now or dt.datetime.now(IST)
    done = {r["night"] for r in history()}
    new = []
    for n, d in sorted(nights_from_log().items()):
        if n in done or expiry(n) + dt.timedelta(minutes=10) > now:
            continue
        try:
            new.append(measure(n, d, public))
        except Exception as e:
            print(now.strftime("%Y-%m-%d %H:%M"), "behmon: %s skipped (%s)" % (n, str(e)[:120]))
    if new:
        first = not os.path.exists(OUT)
        with open(OUT, "a", newline="") as f:
            w = csv.DictWriter(f, fieldnames=KEYS)
            if first:
                w.writeheader()
            for r in new:
                w.writerow(r)
        alarm(now, sender)
    return new


def readings(rows=None):
    rows = rows if rows is not None else history()
    rows = sorted(rows, key=lambda r: r["night"])
    o = rows[-LIM["out_n"]:]; t = rows[-LIM["touch_n"]:]; u = rows[-LIM["use_n"]:]
    out_n = sum(int(r["out"]) for r in o)
    touch_n = sum(int(r["touch"]) for r in t)
    avg_use = (sum(float(r["use"]) for r in u) / len(u)) if u else 0.0
    alarms = []
    if out_n >= LIM["out_max"]:
        alarms.append("closed beyond the sold strike %d times in the last %d nights (history: at most 3)" % (out_n, len(o)))
    if touch_n >= LIM["touch_max"]:
        alarms.append("%d touches in the last %d nights (history: at most 6)" % (touch_n, len(t)))
    if len(u) >= LIM["use_min_nights"] and avg_use > LIM["use_max"]:
        alarms.append("average distance used %.0f %% over the last %d nights (history: 80th percentile 36 %%)" % (avg_use * 100, len(u)))
    last = rows[-1] if rows else None
    touch_o = sum(int(r["touch"]) for r in o)
    return dict(nights=len(rows), touch_o=touch_o, out_n=out_n, out_w=len(o), touch_n=touch_n, touch_w=len(t), avg_use=avg_use, use_w=len(u), alarms=alarms, last=last)


def line(rows=None):
    g = readings(rows)
    if not g["nights"]:
        return "Behaviour monitor: no finished night recorded yet."
    L = g["last"]
    what = ("closed BEYOND the sold strike" if int(L["out"]) else "touched the sold strike and came back" if int(L["touch"]) else "stayed inside")
    s = ("Behaviour monitor: last night %s BTC used %.0f %% of the distance to the sold strike, %s. Last %d nights: closed beyond %d, touched %d, "
         "average distance used %.0f %% (history: median 24 %%, closed beyond about 1 night in 140). " % (
             L["night"], float(L["use"]) * 100, what, g["out_w"], g["out_n"], g["touch_o"], g["avg_use"] * 100))
    s += ("ALARM - outside the 6.9-year history: " + "; ".join(g["alarms"]) + ". Review; nothing changed automatically.") if g["alarms"] else "No alarm."
    return s


def alarm(now, sender=None):
    g = readings()
    key = "|".join(g["alarms"])
    try:
        st = json.load(open(STF))
    except Exception:
        st = {}
    if g["alarms"] and st.get("key") != key:
        txt = "BEHAVIOUR ALARM (review, nothing changed): " + "; ".join(g["alarms"])
        (sender or tg)(txt)
    st = dict(key=key if g["alarms"] else "", t=now.strftime("%Y-%m-%d %H:%M"))
    json.dump(st, open(STF + ".tmp", "w")); os.replace(STF + ".tmp", STF)


def tg(txt):
    try:
        import nightwatch as NW
        NW.tg_send(txt)
    except Exception as e:
        print("telegram failed:", type(e).__name__)


if __name__ == "__main__":
    try:
        if "show" in sys.argv:
            print(line())
        else:
            for r in record():
                print(time.strftime("%Y-%m-%d %H:%M"), "behmon recorded", r["night"], "use %.2f touch %s out %s" % (r["use"], r["touch"], r["out"]))
    except Exception as e:
        print(time.strftime("%Y-%m-%d %H:%M"), "behmon failed:", type(e).__name__, str(e)[:200])
