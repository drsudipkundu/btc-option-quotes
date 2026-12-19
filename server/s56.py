"""STAGE 56 (19-Dec-2026, Sudip 11:17 "This gap needs to be closed now in next stage"): no PUT of the trend leg is sold unless
its protection can be bought at that moment. Until now calls were picked with protection in view, puts were not.
 - First sale (23:30): the far put must be on offer within the normal limit (wing_max_put = 50 % of the sold put's bid), for the whole
   quantity. If not, nothing is sold and the bot looks again every minute until until_hm (02:30 IST), strike re-picked every time.
 - Later parts of the split and the 02:30 leftover: the same check before every put sale (tries end at 02:40 as in stage 55).
 - The opposite leg is unchanged (it already buys its protection first). Calls are unchanged.
 - The night is not closed in the books while the put is still being tried.
 - Stopped by: /exit, /killv7, a /cut, the loss brakes, pause / halt. A check that fails by error = not sold (safe side).
Only the live seller (nightlive.py) uses it; paper copies keep the old rule.
Switch, read every tick (no restart): state/night_putgap.json {"on": true, "until_hm": 230, "retry_s": 60}.  "on": false = stage 55.
Tests (real Delta 2024-26, MIX): profit 3,469 -> 3,415 a year per 0.01, losing nights 15 -> 8, worst night same."""
import os, json, time

HOME = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
CF = os.path.join(HOME, "state", "night_putgap.json")
C = 0.001
DEF = dict(on=False, until_hm=230, retry_s=60, procs=["nightlive.py"])


def cfg():
    c = dict(DEF)
    try:
        c.update(json.load(open(CF)))
    except Exception:
        pass
    return c


def on(c=None):
    import s54
    c = cfg() if c is None else c
    return bool(c.get("on")) and s54.proc() in c.get("procs", ["nightlive.py"])


def _hm(now):
    return now.hour * 100 + now.minute


def _pg(bot):
    g = bot.S.get("pg")
    return g if g and g.get("night") and g.get("night") == bot.S.get("night") else None


def ok(bot, spot, o, qty, kind="main"):
    """(True, "") when the far put for this sale is on offer now, within the limit, for the whole quantity; else (False, why)"""
    try:
        if float(bot.cfg.get("wing") or 0) <= 0:
            return True, ""                                  # protection is switched off altogether
        import oppfirst as OF
        n = max(1, int(round(float(qty) / C)))
        bid = float(o.get("bid") or 0)
        leg = dict(id=-1, side=o["typ"], sym=o["sym"], strike=o["strike"], qty=n * C, entry=bid, dir="S", kind=kind)
        have = OF._hedge_depth(bot, spot, leg, n)
        if have >= n:
            return True, ""
        top = float(bot.cfg.get("wing_max_put", 0.3) if o["typ"] == "PE" else bot.cfg.get("wing_max", 0.5)) * bid
        return False, "no protection for put %d (bid %.1f): %s at %.1f or less" % (
            o["strike"], bid, "nothing on offer" if have < 1 else "only %d of %d contracts on offer" % (have, n), top)
    except Exception as e:
        return False, "protection check failed (%s)" % str(e)[:80]


def block(bot, now, spot, p, o):
    """first sale of the trend put: None = go on and sell; a text = not now (shown as the reason in the reports)"""
    if p.get("key") != "trend" or p.get("side") != "PE":
        return None
    c = cfg()
    if not on(c):
        return None
    S, g = bot.S, _pg(bot)
    if g and g.get("dead"):
        return "trend: " + str(g.get("why"))
    if g and time.time() < g.get("next", 0):
        return "trend: " + str(g.get("why"))
    import nightv7 as NV7
    v = NV7.v7cfg()
    q = float(p["qty"])
    if p.get("pk") == "m" and p.get("kind") == "main" and v.get("on") and v.get("split"):
        q = q * float(v["first"])
    good, why = ok(bot, spot, o, q, p.get("kind") or "main")
    if good:
        if g:
            g["sold_after_wait"] = True
            bot.save()
        return None
    new = g is None
    if new:
        g = S["pg"] = dict(night=S.get("night"), p=dict(p), tries=0, dead=False)
    g.update(why=why, next=time.time() + float(c["retry_s"]), tries=g["tries"] + 1)
    bot.save()
    if new:
        u = int(c["until_hm"])
        bot.notify("%s PUT NOT SOLD YET" % bot.lab, "%s. Looking again every minute until %02d:%02d IST; nothing is sold without protection." % (why, u // 100, u % 100))
    return "trend: " + why


def waiting(bot, now):
    """True while tonight's put is still being tried (the night stays open, the loop stays awake)"""
    g = _pg(bot)
    if not g or g.get("dead"):
        return False
    S, c = bot.S, cfg()
    if "trend" in (S.get("fired") or []) or S.get("finished") == S.get("night"):
        return False
    hm, u = _hm(now), int(c["until_hm"])
    why = None
    if not on(c):
        why = "put check switched off"
    elif S.get("cut_night") == S.get("night"):
        why = "a /cut was done tonight"
    elif not (hm >= 2330 or hm < u) or now.timestamp() > float(S.get("exp") or 0) - 3600:
        why = "no protection within the limit until %02d:%02d IST: no trend put tonight" % (u // 100, u % 100)
    if why:
        g["dead"], g["why"] = True, why
        bot.notify("%s trend put not sold tonight" % bot.lab, "%s (%d tries)" % (why, g["tries"]))
        bot.save()
        return False
    return True


def late(bot, now):
    """after 23:58: only the waiting put may still be sold"""
    return _hm(now) < 2330 or _hm(now) > 2358


def late_plan(bot, now):
    g = _pg(bot)
    return [dict(g["p"])] if g and late(bot, now) else None


def awake(bot, now):
    """keeps the main loop running while the put is being tried, or when the night still has to be closed in the books"""
    if waiting(bot, now):
        return True
    S = bot.S
    return bool(_pg(bot) and S.get("legs") and not S.get("finished") and not bot.open_legs())


def stop(bot, why):
    g = _pg(bot)
    if g and not g.get("dead") and "trend" not in (bot.S.get("fired") or []):
        g["dead"], g["why"] = True, why
        bot.save()


# ---- used by nightv7
def skip_shift(bot, p):
    """a put that is waiting is not sold now: it does not count in the all-or-nothing shift decision"""
    g = _pg(bot)
    return bool(g and p.get("key") == "trend" and "trend" not in (bot.S.get("fired") or []))


def shift_need(bot, spot, p, need):
    """the shifted put must have protection on offer too"""
    if p.get("key") != "trend" or p.get("side") != "PE" or not on():
        return need
    q = float(p["qty"]) * 0.5
    return lambda x: (need is None or need(x)) and ok(bot, spot, x, q)[0]


def waited(bot, tag):
    g = _pg(bot)
    return bool(g and tag == "trend" and g.get("sold_after_wait"))


def part_why(bot, spot, side, o, qty):
    """later parts of the split: None = sell, text = wait"""
    if side != "PE" or not on():
        return None
    good, why = ok(bot, spot, o, qty)
    return None if good else why
