"""edgehook.py (7-Dec-2026, Sudip) - EDGE GAUGE size-up for the LIVE night sell (v7), version (e), double check.
Rule agreed 7-Dec:  trend leg x1.5 when  Deribit gauge > 1.5  AND  Delta gauge > 1.3
  - Deribit missing -> Delta alone must be > 1.4;  Delta missing -> no size-up;  both missing or the two differ by more than
    25 % -> no size-up + warning;  the night's own size multiplier is MULTIPLIED by 1.5 and capped at 1.5 (as backtested,
    version e): unflagged 0.5 -> 0.75, flagged-unhedged 1.0 -> 1.5, flagged 1.5 stays 1.5;  needs a far option on offer
    beyond the strike (same check as flag size-ups).
Gauges come from edgegauge.py (state/edge_gauge.json, measured 23:26-23:29 IST); a reading older than 40 min is ignored.
SWITCH: state/night_edge.json {"on": true|false}. OFF (default): nothing changes, the decision is only logged and reported.
Acts only on the live seller (label NLIVE...), only on the trend leg. Any error -> size unchanged."""
import os, json, csv, time, datetime as dt

H = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
DEF = dict(on=False, deribit=1.5, delta=1.3, delta_alone=1.4, mult=1.5, cap=1.5, max_ratio=1.25, max_age_min=40)
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


def conf():
    c = dict(DEF)
    try:
        c.update(json.load(open(os.path.join(H, "state", "night_edge.json"))))
    except Exception:
        pass
    return c


def gauge(now_ts, c):
    try:
        g = json.load(open(os.path.join(H, "state", "edge_gauge.json")))
        t = dt.datetime.strptime(g["date"] + " " + g["t"], "%Y-%m-%d %H:%M").replace(tzinfo=IST).timestamp()
        if not (-300 <= now_ts - t <= 60 * c["max_age_min"]):
            return None
        return g
    except Exception:
        return None


def decide(g, c):
    """(size up?, reason)"""
    if not g:
        return False, "no fresh gauge reading"
    lr = g.get("R"); dr = g.get("d_R")
    lr = float(lr) if lr not in (None, "") else None
    dr = float(dr) if dr not in (None, "") else None
    if lr is None:
        return False, "Delta gauge missing -> no size-up"
    if dr is None:
        ok = lr > c["delta_alone"]
        return ok, "Deribit missing; Delta %.2f %s %.1f" % (lr, ">" if ok else "<=", c["delta_alone"])
    ratio = lr / dr if dr > 0 else 99
    if not (1 / c["max_ratio"] <= ratio <= c["max_ratio"]):
        return False, "WARNING gauges disagree: Delta %.2f vs Deribit %.2f -> no size-up" % (lr, dr)
    ok = dr > c["deribit"] and lr > c["delta"]
    return ok, "Deribit %.2f (needs > %.1f), Delta %.2f (needs > %.1f)" % (dr, c["deribit"], lr, c["delta"])


def apply(bot, now, tag, o, spot, rq, rnote):
    if tag != "trend" or not str(getattr(bot, "lab", "")).startswith("NLIVE") or not rq or rq <= 0:
        return rq, rnote
    c = conf(); S = bot.S; night = S.get("night")
    yes, why = decide(gauge(now.timestamp(), c), c)
    m0 = float(S.get("rich_mult", 1.0)) if S.get("rich_night") == night else 1.0
    m1 = min(m0 * c["mult"], c["cap"])
    act = "no change"
    if yes and m1 <= m0 + 1e-9:
        act = "already x%.2g from the flags - stays x%.2g" % (m0, m0); yes = False
    elif yes and callable(getattr(bot, "hedge_ok", None)) and not bot.hedge_ok(o, spot):
        act = "no far option on offer beyond the strike - no size-up"; yes = False
    new = rq
    if yes:
        if c["on"]:
            new = rq / m0 * m1
            S["rich_night"], S["rich_mult"] = night, m1
            act = "trend leg size x%.2g -> x%.2g (%.4g -> %.4g)" % (m0, m1, rq, new)
        else:
            act = "WOULD change trend leg size x%.2g -> x%.2g (switched off - not applied)" % (m0, m1)
    msg = "edge gauge: %s -> %s" % (why, act)
    try:
        bot.log("%s %s" % (bot.lab, msg))
    except Exception:
        pass
    try:
        p = os.path.join(H, "logs", "edge_decisions.csv"); new_f = not os.path.exists(p)
        with open(p, "a", newline="") as f:
            w = csv.writer(f)
            if new_f:
                w.writerow(["night", "time", "on", "reason", "action", "qty_before", "qty_after"])
            w.writerow([night, now.strftime("%H:%M:%S"), c["on"], why, act, round(rq, 4), round(new, 4)])
    except Exception:
        pass
    if S.get("edge_told") != night and (yes or "WARNING" in why or "WOULD" in act):
        S["edge_told"] = night
        try:
            bot.notify("%s EDGE GAUGE %s" % (bot.lab, "ON: trend leg x%.2g tonight" % m1 if (yes and c["on"]) else
                                               ("would size up (switched off)" if "WOULD" in act else "warning")), msg)
        except Exception:
            pass
    return new, (rnote + "; " if rnote else "") + msg
