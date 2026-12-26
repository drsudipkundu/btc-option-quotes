"""STAGE 60 (26-Dec-2026, Sudip 13:21 "stage 60 run"): KEEP A LEFTOVER FAR OPTION THAT IS WORTH ALMOST NOTHING.
When the sold option of a side is bought back, its far option (protection) is sold every 5 minutes if anybody bids. From this stage, while the
whole leftover far option would fetch no more than the limit (1 USD at base 0.05 BTC, scaled with the base), it is NOT sold: it stays as free
protection till expiry. As soon as it is worth more than the limit it is sold as before. If the price cannot be read, the old behaviour applies.
Places no new kind of order; only skips a sale. The night then stays open until that far option is sold or expires (17:20 / 17:30 IST).
Switch (read every time, no restart): state/night_s60.json {"on": true, "usd_at_005": 1.0}; off or no file = old behaviour."""
import os, json


def cfg():
    c = dict(on=False, usd_at_005=1.0)
    try:
        c.update(json.load(open(os.path.join(os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot")), "state", "night_s60.json"))))
    except Exception:
        pass
    return c


def limit(bot, c=None):
    c = c or cfg()
    try:
        return max(0.0, float(c.get("usd_at_005", 1.0))) * float(getattr(bot, "base", 0) or 0) / 0.05
    except Exception:
        return 0.0


def keep(bot, leg):
    """True = do not sell this leftover far option now (it is worth no more than the limit)"""
    c = cfg()
    if not c.get("on") or leg.get("kind") != "wing":
        return False
    lim = limit(bot, c)
    if lim <= 0:
        return False
    try:
        bid = float(bot.cl.ticker(leg["sym"]).get("bid") or 0)
        val = bid * float(leg["qty"])
    except Exception as e:
        bot.log("s60: price of %s could not be read (%s) - selling as before" % (leg.get("sym"), e))
        return False
    if val <= lim + 1e-9:
        if not leg.get("s60"):
            leg["s60"] = True
            msg = "would fetch %.2f USD (bid %.1f x %.3f BTC); the limit is %.2f USD. It is kept as free protection till expiry and sold only if it becomes worth more." % (val, bid, float(leg["qty"]), lim)
            bot.log("s60 kept %s: %s" % (leg["sym"], msg))
            try:
                bot.notify("%s leftover far option KEPT %s" % (getattr(bot, "lab", "NIGHT"), leg["sym"]), msg)
            except Exception:
                pass
        return True
    if leg.get("s60"):
        leg["s60"] = False
        bot.log("s60 %s is now worth %.2f USD (limit %.2f) - selling it" % (leg["sym"], val, lim))
    return False
