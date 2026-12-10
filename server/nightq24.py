"""Stage 37 (10-Dec-2026, Sudip): quiet-day rule with EITHER window.

Today's rule looks at the previous completed UTC day (move >= 0.5 % or range >= HV14 x 0.063).
Stage 37 also lets the night trade when the same test passes over the LAST 24 HOURS up to the
sale check. The 24-hour window only decides trade / no trade: size stays by today's rule
(a night that passes only by the 24-hour window is sold as a quiet night, 1x).

Switch: state/night_q24.json  {"on": true}   (missing file = on; {"on": false} = today's rule only)
"""
import os, json, time

HOME = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
DAILY = 0.0629941
MOVE = 0.005


def on():
    try:
        return bool(json.load(open(os.path.join(HOME, "state", "night_q24.json"))).get("on", True))
    except Exception:
        return True


def window(feed, now_ts):
    """1-hour BTCUSD candles of the last 24 h + the spot now -> dict(ref, hi, lo, spot, n, t)."""
    r = feed.d.public("/v2/history/candles", {"resolution": "1h", "symbol": "BTCUSD",
                                              "start": int(now_ts - 90000), "end": int(now_ts)})["result"]
    cs = sorted([c for c in r if c["time"] >= now_ts - 86400], key=lambda c: c["time"])
    if len(cs) < 20:
        return None
    spot = float(feed.spot())
    return dict(ref=float(cs[0]["open"]), hi=max(max(float(c["high"]) for c in cs), spot),
                lo=min(min(float(c["low"]) for c in cs), spot), spot=spot, n=len(cs), t=int(now_ts))


def check(ind):
    """-> (passes, note). Never raises."""
    try:
        if not on():
            return False, "24-hour window switched off"
        w = ind.get("w24")
        if not w or not ind.get("hv14"):
            return False, "24-hour window not available"
        mv = abs(w["spot"] / w["ref"] - 1)
        rg = (w["hi"] - w["lo"]) / w["ref"]
        need = ind["hv14"] * DAILY
        ok = mv >= MOVE or rg >= need
        return ok, ("last 24 h: move %.2f %% (needs 0.5 %%), range %.2f %% (needs %.2f %%)" % (mv * 100, rg * 100, need * 100))
    except Exception as e:
        return False, "24-hour window error: %s" % e
