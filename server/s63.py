"""STAGE 63 (27-Dec-2026, Sudip 26-Dec: "On those days main moto should be getting out with as minimum loss as possible"): GET-OUT EXIT.
Only on a night when BTC is BEYOND one of our sold strikes. Every minute the bot works out what the whole night would give if everything
were closed now (real order-book prices for the full quantity, fees included, parts already closed counted), and closes everything when
 - more than `h0` hours are left: the night would end at the TARGET or better. Target = `a` x the night's net premium while `h1` or more
   hours are left, falling in a straight line to zero at `h0` hours (as the NIFTYBEES decay exit);
 - `h0` hours or less are left: the loss is small, i.e. not more than `lam` x (part of the last `h0` hours gone) x the worst loss still
   possible at expiry.
Nothing happens while BTC is on the safe side of every sold strike, 23:30-23:59, in a halt, with an unsettled order (stage 58), or when the
order book cannot take the full quantity of every sold option.
Switch (read every time, no restart): state/night_s63.json {"on": true, "paper": true, "a": 1.0, "h1": 8, "h0": 4, "lam": 0.15, "every_s": 60}
 paper true = only says once per night what it would have done (Telegram + logs/getout_paper.csv); nothing is closed. No file = off."""
import os, json, time, csv


def home():
    return os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))


def cfg():
    c = dict(on=False, paper=True, a=1.0, h1=8.0, h0=4.0, lam=0.15, every_s=60)
    try:
        c.update(json.load(open(os.path.join(home(), "state", "night_s63.json"))))
    except Exception:
        pass
    return c


def _fee(spot, p, q):
    return min(0.0001 * spot, 0.035 * p) * q * 1.18


def _walk(rows, need):
    """average price of `need` contracts over [(price, size)]; (None, taken) if the book is too thin"""
    got, val = 0, 0.0
    for p, z in rows:
        t = min(need - got, int(z))
        if t > 0 and p > 0:
            got += t; val += t * p
        if got >= need:
            return val / need, got
    return None, got


def value(bot, spot, C):
    """(result of the night if everything is closed now, None) or (None, why not)"""
    v = 0.0
    for l in bot.S["legs"]:
        if l["closed"]:
            v += float(l.get("pnl") or 0.0); continue
        v += float(l.get("pnl_part") or 0.0) - float(l.get("fee") or 0.0)
        n = int(round(l["qty"] / C)); q = n * C; e = float(l["entry"])
        bids, asks = bot.book(l["sym"])
        if l["dir"] == "S":
            p, got = _walk(asks, n)
            if p is None:
                return None, "only %d of %d contracts of %s on offer" % (got, n, l["sym"])
            v += (e - p) * q - _fee(spot, p, q)
        else:
            p, got = _walk(bids, n)
            if p is None:                                  # what cannot be sold counts as worth nothing
                p, got = _walk(bids, got) if got else (0.0, 0)
            v += (p or 0.0) * got * C - e * q - _fee(spot, p or 0.0, got * C)
    return v, None


def worst(bot, spot):
    """worst result of the night at expiry with the legs as they are"""
    op = [l for l in bot.S["legs"] if not l["closed"]]
    base = sum(float(l.get("pnl") or 0) for l in bot.S["legs"] if l["closed"]) + sum(float(l.get("pnl_part") or 0) - float(l.get("fee") or 0) for l in op)
    ks = sorted({float(l["strike"]) for l in op})
    if not ks:
        return base
    out = []
    for x in [ks[0] * 0.8] + ks + [ks[-1] * 1.2]:
        s = base
        for l in op:
            z = max(0.0, x - float(l["strike"])) if l["side"] == "CE" else max(0.0, float(l["strike"]) - x)
            s += ((float(l["entry"]) - z) if l["dir"] == "S" else (z - float(l["entry"]))) * float(l["qty"])
        out.append(s)
    return min(out)


def premium(bot):
    """net premium of the night: all sold options minus all far options bought"""
    sold = [l for l in bot.S["legs"] if l["dir"] == "S"]; far = [l for l in bot.S["legs"] if l["dir"] == "B"]
    q = lambda l: float(l.get("q0") or l["qty"])
    return max(0.0, sum(l["entry"] * q(l) for l in sold) - sum(l["entry"] * q(l) for l in far))


def target(c, pr, wst, left):
    """(smallest acceptable result, text)"""
    h1, h0 = float(c["h1"]), float(c["h0"])
    if left >= h0:
        f = 1.0 if left >= h1 else max(0.0, (left - h0) / max(1e-9, h1 - h0))
        return float(c["a"]) * pr * f, "%.0f %% of the net premium %.2f" % (100 * float(c["a"]) * f, pr)
    f = float(c["lam"]) * (h0 - left) / h0
    return f * min(0.0, wst), "a loss of not more than %.1f %% of the worst still possible (%.2f)" % (100 * f, wst)


def tick(bot, now, spot, C, stop=None):
    c = cfg()
    if not c.get("on") or 2330 <= now.hour * 100 + now.minute <= 2359:
        return False
    if time.time() < getattr(bot, "_t63", 0):
        return False
    if bot.S.get("halt") or bot.S.get("pend58") or not bot.S.get("exp"):
        return False
    past = [l for l in bot.open_legs() if l["dir"] == "S" and l.get("kind") != "ins" and
            ((spot >= float(l["strike"])) if l["side"] == "CE" else (spot <= float(l["strike"])))]
    if not past:
        return False
    bot._t63 = time.time() + float(c.get("every_s", 60))
    left = (float(bot.S["exp"]) - now.timestamp()) / 3600.0
    if left <= 0.25:
        return False
    v, why = value(bot, spot, C)
    if v is None:
        bot.log("s63 BTC %.0f beyond %s, no exit: %s" % (spot, past[0]["sym"], why)); return False
    pr = premium(bot); w = worst(bot, spot); tg, txt = target(c, pr, w, left)
    bot.log("s63 BTC %.0f beyond %s, %.1f h left: closing all now gives %.2f USD, wanted %.2f (%s)" % (spot, past[0]["sym"], left, v, tg, txt))
    if v < tg - 1e-9:
        return False
    say = "BTC %.0f is beyond the sold strike %.0f with %.1f hours left. Closing everything now gives about %.2f USD for the night; the rule accepts %.2f or better (%s)." % (
        spot, float(past[0]["strike"]), left, v, tg, txt)
    if c.get("paper", True):
        if bot.S.get("g63_paper") != bot.S.get("night"):
            bot.S["g63_paper"] = bot.S.get("night"); bot.save()
            p = os.path.join(home(), "logs", "getout_paper.csv"); new = not os.path.exists(p)
            with open(p, "a", newline="") as f:
                o = csv.writer(f)
                if new:
                    o.writerow(["time_ist", "night", "spot", "strike", "hours_left", "exit_result_usd", "accepted_usd", "net_premium_usd", "worst_usd"])
                o.writerow([now.strftime("%Y-%m-%d %H:%M"), bot.S.get("night"), round(spot, 1), past[0]["strike"], round(left, 2), round(v, 3), round(tg, 3), round(pr, 3), round(w, 3)])
            bot.notify("%s GET-OUT (paper) - nothing closed" % getattr(bot, "lab", "NIGHT"), say + " This is only a paper note.")
        return False
    bot.notify("%s GET-OUT EXIT - closing the night" % getattr(bot, "lab", "NIGHT"), say)
    if stop:
        stop()                                             # no later parts tonight (stages 55 and 56)
    bot.S["g63_night"] = bot.S.get("night"); bot.save()
    bot._close_all(now, spot, None, "GETOUT", "get-out exit (stage 63)")
    return True
