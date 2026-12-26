"""STAGE 61 (26-Dec-2026, Sudip 16:38 "Built 61 ... keep trying till expiry but the price should be less than entry price"):
EXTRA PROTECTION WHEN IT IS CHEAP.
When a sold option has its full normal protection (far option) and that protection cost no more than `rel` (20 %) of the sale price,
the bot buys the SAME far option once more, so the sold option holds `mult` (2) times its quantity in protection.
 - decided once per sold option, from the prices actually paid; dearer protection -> never any extra for that option;
 - the extra is bought only at a price that is no more than what the normal protection cost (and no more than rel x the sale price);
 - if the book is thin it takes what is offered and keeps trying (every `every_s` seconds) until 15 minutes before expiry, or until the
   sold option is closed;
 - nothing is bought in a halt, while an earlier order is not yet settled (stage 58), or above the per-night / per-order size limits.
The extra is recorded as a normal far option of that sold option: it is released / kept (stage 60) / settled like any other.
Switch (read every time, no restart): state/night_s61.json {"on": true, "rel": 0.2, "mult": 2, "every_s": 60}; off or no file = nothing extra."""
import os, json, time
C = 0.001


def cfg():
    c = dict(on=False, rel=0.2, mult=2.0, every_s=60)
    try:
        c.update(json.load(open(os.path.join(os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot")), "state", "night_s61.json"))))
    except Exception:
        pass
    return c


def _wings(bot, s):
    return [w for w in bot.S.get("legs", []) if w.get("kind") == "wing" and w.get("cover") == s["id"] and not w.get("closed")]


def tick(bot, now, spot):
    """one look. True if something was bought."""
    c = cfg()
    if not c.get("on"):
        return False
    ts = time.time()
    if ts < getattr(bot, "_t61", 0):
        return False
    bot._t61 = ts + float(c.get("every_s", 60))
    if bot.S.get("halt") or bot.S.get("pend58"):
        return False
    rel, mult = float(c.get("rel", 0.2)), float(c.get("mult", 2.0))
    if rel <= 0 or mult <= 1:
        return False
    done = False
    for s in [l for l in bot.open_legs() if l.get("dir") == "S" and l.get("kind") not in ("ins", "wing")]:
        st = s.get("x61")
        if st in ("no", "done"):
            continue
        ws = _wings(bot, s)
        have = sum(float(w["qty"]) for w in ws)
        sq, se = float(s["qty"]), float(s["entry"])
        if not ws or have < sq - 1e-9 or se <= 0:
            continue                                   # normal protection not complete yet: decide when it is
        if st is None:
            paid = sum(float(w["entry"]) * float(w["qty"]) for w in ws) / have
            ref = max(ws, key=lambda w: float(w["qty"]))
            if paid <= rel * se + 1e-9:
                s["x61"] = "try"; s["x61_px"] = round(paid, 4); s["x61_sym"] = ref["sym"]; s["x61_strike"] = ref["strike"]
                bot.log("s61 %s: protection cost %.2f = %.0f %% of the sale price %.2f (limit %.0f %%) -> extra protection %s wanted, at %.2f or less" % (
                    s["sym"], paid, paid / se * 100, se, rel * 100, ref["sym"], paid))
            else:
                s["x61"] = "no"
                bot.log("s61 %s: protection cost %.2f = %.0f %% of the sale price %.2f, above %.0f %% -> no extra protection" % (s["sym"], paid, paid / se * 100, se, rel * 100))
            bot.save()
            if s["x61"] == "no":
                continue
        miss = int(round((mult * sq - have) / C + 1e-9))
        if miss < 1:
            s["x61"] = "done"; bot.save()
            continue
        sym = s["x61_sym"]
        top = min(float(s["x61_px"]), rel * se)
        try:
            t = bot.cl.ticker(sym)
            ask = float(t.get("ask") or 0)
        except Exception as e:
            bot.log("s61 price of %s not read: %s" % (sym, e))
            continue
        if ask <= 0 or ask > top + 1e-9:
            continue                                   # not cheap enough now: try again later
        import guard
        try:
            import s58 as S58
            old = S58.ctx(bot, set="wing", kind="wing", cover=s["id"])
        except Exception:
            S58, old = None, None
        try:
            f, a, fe = bot._sweep(sym, "buy", miss, top, False, bot.cfg["fill_wait_s"])
        except guard.LimitBreach as e:
            s["x61"] = "done"; bot.save()
            bot.log("s61 %s: extra protection stopped by a size limit: %s" % (s["sym"], e))
            continue
        except Exception as e:
            bot.log("s61 %s: extra protection order failed: %s" % (s["sym"], e))
            continue
        finally:
            if S58 is not None:
                bot._ctx58 = old
        if not f:
            continue
        leg = dict(id=bot.S["next_id"], set="wing", kind="wing", side=s["side"], sym=sym, strike=s["x61_strike"], qty=round(f * C, 3), dir="B",
                   entry=a, t=now.isoformat(), closed=False, exit=None, fee=fe, cover=s["id"], x61=True)
        bot.S["next_id"] += 1
        bot.S["legs"].append(leg)
        if f >= miss:
            s["x61"] = "done"
        bot.save()
        bot.row(now, "BUY", leg, a, fe, 0.0, "extra protection (stage 61) for %s" % s["sym"])
        bot.notify("%s EXTRA HEDGE BOUGHT %s %d contracts @ %.1f" % (getattr(bot, "lab", "NIGHT"), sym, f, a),
                   "extra far option for %s (sold @ %.1f): the normal protection cost %.1f = %.0f %% of the sale price (rule: %.0f %% or less), so it is held %g times. %s" % (
                       s["sym"], se, float(s["x61_px"]), float(s["x61_px"]) / se * 100, rel * 100, mult,
                       "Complete." if f >= miss else "%d of %d contracts so far; trying for the rest at %.1f or less." % (f, miss, top)))
        done = True
    return done
