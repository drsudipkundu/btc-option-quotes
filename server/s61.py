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
Switch (read every time, no restart): state/night_s61.json {"on": true, "rel": 0.2, "mult": 2, "every_s": 60}; off or no file = nothing extra.

STAGE 62 (26-Dec-2026, Sudip 17:20 "split that extra qty: half as stage 61, rest half dynamic", 19:44 "Ok built"): HALF ALWAYS, HALF DYNAMIC.
With "split": 0.5 and "pt": 0.005 in the same switch file, the extra is in two halves:
 - the first half is bought whenever the protection cost `rel` or less of the sale price (as stage 61);
 - the second half only when the chance of BTC touching the sold strike before expiry is `pt` (0.5 %) or more. The chance is worked out once,
   when the extra is decided: 2 x N(-|ln(strike / BTC)| / (HV14 x sqrt(time left))), HV14 as stored by the bot for the night.
 If the chance cannot be worked out (HV14 or expiry missing) the full extra is bought, as in stage 61.
 "split": 0 or "pt": 0 = stage 61 exactly (full extra whenever cheap).

STAGE 73 (2-Jan-2027, Sudip 10:41 "touch chance logic 0.5 try whole night ... built live"): KEEP LOOKING AFTER A "TOO DEAR" DECISION.
With "recheck": true and "min_pt": 0.005, a sold option refused an extra (protection cost above `rel`) is looked at again every `every_s` seconds:
the same far option is bought when its ask is `rel` x sale price or less AND the touch chance at that moment is `min_pt` or more.
No time limit. "recheck": false = as before."""
import os, json, time, math
C = 0.001


def cfg():
    c = dict(on=False, rel=0.2, mult=2.0, every_s=60, split=0.0, pt=0.0)
    try:
        c.update(json.load(open(os.path.join(os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot")), "state", "night_s61.json"))))
    except Exception:
        pass
    return c


def touch_chance(bot, s, now, spot):
    """chance that BTC touches the sold strike before expiry (0..1); None if it cannot be worked out"""
    try:
        hv = float(bot.S.get("hv14_night") or 0)
        left_h = (float(bot.S["exp"]) - now.timestamp()) / 3600.0
        k = float(s["strike"]); sp = float(spot)
        if hv <= 0 or left_h <= 0 or k <= 0 or sp <= 0:
            return None
        d = abs(math.log(k / sp)) / (hv * math.sqrt(left_h / 8760.0))
        return max(0.0, min(1.0, 1.0 + math.erf(-d / math.sqrt(2.0))))
    except Exception:
        return None


def _wings(bot, s):
    return [w for w in bot.S.get("legs", []) if w.get("kind") == "wing" and w.get("cover") == s["id"] and not w.get("closed")]


def _recheck(bot, s, c, now, spot, rel, mult):
    """2-Jan-2027 test: the first cost was too dear; look again and take the extra if the same far option is offered at rel x sale price or less"""
    hm = now.hour * 100 + now.minute
    u = int(c.get("until_hm") or 0)
    if u and not (hm >= 2300 or hm < u):
        return False
    top = rel * float(s["entry"])
    try:
        ask = float(bot.cl.ticker(s["x61_sym"]).get("ask") or 0)
    except Exception:
        return False
    if ask <= 0 or ask > top + 1e-9:
        return False
    ch = touch_chance(bot, s, now, spot)
    if ch is not None and ch < float(c.get("min_pt") or 0):
        return False
    m, split, ptmin = mult, float(c.get("split") or 0), float(c.get("pt") or 0)
    if ch is not None and 0 < split < 1 and ptmin > 0 and ch < ptmin:
        m = 1.0 + (mult - 1.0) * split
    s["x61"] = "try"; s["x61_px"] = round(top, 4); s["x61_mult"] = round(m, 4); s["x61_why"] = "bought later when it became cheap"; s["x61_late"] = True
    return True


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
        if st == "no" and c.get("recheck") and s.get("x61_sym") and _recheck(bot, s, c, now, spot, rel, mult):
            st = "try"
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
                m, why = mult, "full extra"
                split, ptmin = float(c.get("split") or 0), float(c.get("pt") or 0)
                if 0 < split < 1 and ptmin > 0:                       # stage 62: half always, half dynamic
                    ch = touch_chance(bot, s, now, spot)
                    if ch is None:
                        why = "full extra (touch chance could not be worked out)"
                    elif ch >= ptmin:
                        why = "full extra: chance of BTC touching %.0f is %.1f %% (rule: %.1f %% or more)" % (float(s["strike"]), ch * 100, ptmin * 100)
                    else:
                        m = 1.0 + (mult - 1.0) * split
                        why = "only the first part of the extra: chance of BTC touching %.0f is %.2f %%, under %.1f %%" % (float(s["strike"]), ch * 100, ptmin * 100)
                    s["x61_pt"] = None if ch is None else round(ch, 5)
                s["x61"] = "try"; s["x61_px"] = round(paid, 4); s["x61_sym"] = ref["sym"]; s["x61_strike"] = ref["strike"]; s["x61_mult"] = round(m, 4); s["x61_why"] = why
                bot.log("s61 %s: protection cost %.2f = %.0f %% of the sale price %.2f (limit %.0f %%) -> extra protection %s wanted (held %g times; %s), at %.2f or less" % (
                    s["sym"], paid, paid / se * 100, se, rel * 100, ref["sym"], m, why, paid))
            else:
                s["x61"] = "no"
                s["x61_sym"] = ref["sym"]; s["x61_strike"] = ref["strike"]
                bot.log("s61 %s: protection cost %.2f = %.0f %% of the sale price %.2f, above %.0f %% -> no extra protection" % (s["sym"], paid, paid / se * 100, se, rel * 100))
            bot.save()
            if s["x61"] == "no":
                continue
        mult_s = float(s.get("x61_mult") or mult)
        miss = int(round((mult_s * sq - have) / C + 1e-9))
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
                   "extra far option for %s (sold @ %.1f): %s, so it is held %g times (%s). %s" % (
                       s["sym"], se,
                       ("the first protection was too dear for an extra; the far option is now at %.0f %% of the sale price or less" % (rel * 100)) if s.get("x61_late")
                       else "the normal protection cost %.1f = %.0f %% of the sale price (rule: %.0f %% or less)" % (float(s["x61_px"]), float(s["x61_px"]) / se * 100, rel * 100),
                       mult_s, s.get("x61_why") or "full extra",
                       "Complete." if f >= miss else "%d of %d contracts so far; trying for the rest at %.1f or less." % (f, miss, top)))
        done = True
    return done
