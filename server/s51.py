"""STAGE 51 (15-Dec-2026, Sudip 08:29 "Yes built"): two helpers for the night sell.

1. ivmin(spot, ind, ch) - strike DISTANCE volatility = the LOWER of HV14 and the market's own implied volatility (Delta mark IV)
   at the reference strike of tonight's trend side (the nearest listed strike to BTC x (1 +/- 0.088192 x HV14)).
   Why: after a crash HV14 keeps the old storm for 14 days and aims at strikes nobody bids for (14-Dec: HV14 0.94 -> call 50,400
   bid 4.3, no sale; market IV ~0.7 would have aimed at 49,400-49,600, bid 10-12).
   Backtest real Delta 2024-26 +71/yr, same worst night; rule 9: better at every protection level.
   Switch: state/night_ivmin.json {"on": true}. Off / unreadable / no IV -> plain HV14 (old behaviour).

2. heat_cap(now, hv14, cfg) - TAIL option spend cap from a 0-100-like gauge Sudip asked for: BTC's volatility over the last 2 h
   (5-minute candles) / its 14-day volatility. For an option near BTC this equals our own fair price now / the normal price.
   cool (< 1) -> 0.25 x tonight's net premium, warm (1-2) -> 0.5, hot (>= 2) -> 0.75. Candles unreadable -> the plain "cap".
   Backtest (tail held to expiry): crash model worst night -3,275 -> -1,567, capital 4,093 -> 2,238; real Delta about the same.
   Switch: "heat": true in state/night_tail.json (plus "lock": 1000 = trail never fires = held to expiry).
"""
import os, json, math, urllib.request, datetime as _dt

HOME = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
IV_F = os.path.join(HOME, "state", "night_ivmin.json")
K_SIG = 0.088192
LAST = {}


def _on():
    try:
        return bool(json.load(open(IV_F)).get("on"))
    except Exception:
        return False


def ivmin(spot, ind, ch, force=None):
    hv = ind.get("hv14")
    LAST.clear(); LAST.update(hv14=hv, used=hv, why="off")
    if hv is None:
        return hv
    if not (force if force is not None else _on()):
        return hv
    try:
        side = "PE" if ind["c1"] > ind["sma50"] else "CE"
        tgt = spot * (1 + K_SIG * hv) if side == "CE" else spot * (1 - K_SIG * hv)
        opts = [o for o in ch if o.get("typ") == side and float(o.get("iv") or 0) > 0]
        if not opts:
            LAST["why"] = "no %s with an IV" % side; return hv
        o = min(opts, key=lambda x: abs(float(x["strike"]) - tgt))
        iv = float(o["iv"])
        if iv > 3:            # given in percent
            iv /= 100.0
        if not (0.05 <= iv <= 3.0):
            LAST["why"] = "IV %.3f out of range" % iv; return hv
        used = min(float(hv), iv)
        LAST.update(used=used, iv=iv, side=side, strike=o["strike"],
                    why="lower of HV14 %.3f and market IV %.3f at %s %g" % (hv, iv, side, o["strike"]))
        return used
    except Exception as e:
        LAST["why"] = "error %s" % e
        return hv


def candles_5m(now, hours=2.0):
    t = int(now.timestamp())
    u = "https://api.india.delta.exchange/v2/history/candles?resolution=5m&symbol=BTCUSD&start=%d&end=%d" % (t - int(hours * 3600) - 300, t)
    r = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "s51/1"}), timeout=10))["result"]
    r = sorted([c for c in r if c["time"] <= t], key=lambda c: c["time"])
    return [float(c["close"]) for c in r]


def heat(closes, hv14):
    if len(closes) < 5 or not hv14 or hv14 <= 0:
        return None
    lr = [math.log(closes[i] / closes[i - 1]) for i in range(1, len(closes)) if closes[i - 1] > 0 and closes[i] > 0]
    if len(lr) < 4:
        return None
    m = sum(lr) / len(lr)
    sd = math.sqrt(sum((x - m) ** 2 for x in lr) / len(lr))
    return sd * math.sqrt(12 * 24 * 365.0) / max(float(hv14), 0.05)


def heat_cap(now, hv14, cfg, closes=None):
    """(cap, note)"""
    base = float(cfg.get("cap", 0.5))
    if not cfg.get("heat"):
        return base, ""
    try:
        cl = closes if closes is not None else candles_5m(now)
        h = heat(cl, hv14)
    except Exception as e:
        return base, "heat gauge unreadable (%s) -> cap %.2f" % (e, base)
    if h is None:
        return base, "heat gauge: too few candles -> cap %.2f" % base
    h1, h2 = float(cfg.get("heat_h1", 1.0)), float(cfg.get("heat_h2", 2.0))
    cap = float(cfg.get("cap_cool", 0.25)) if h < h1 else (float(cfg.get("cap_warm", 0.5)) if h < h2 else float(cfg.get("cap_hot", 0.75)))
    word = "cool" if h < h1 else ("warm" if h < h2 else "hot")
    return cap, "heat gauge %.2f (%s: last-2h vol / 14-day vol) -> cap %.2f x premium" % (h, word, cap)
