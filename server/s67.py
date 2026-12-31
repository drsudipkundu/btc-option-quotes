"""Stage 67 (31-Dec-2026, Sudip 10:42 "what will be the selling and buying sequence"): smart sell of the TREND leg, hedge in step with the sale.
Every single sell order of the trend leg goes like this:
  1. strike first choice (later the farther ones, as smart sell always did);
  2. look at the live book: how many contracts of hedge are on offer for THIS strike within the limit. None -> this strike is not sold now;
  3. sell at most that many: offers at the middle price for 60 s in slices of 15 s, then into the bids down to 80 % of the start bid, 3 retries 3 min apart,
     then up to 4 farther strikes (once each);
  4. whatever was sold is hedged AT ONCE, before the next sell order. If the hedge is not complete, no more is sold in this round.
Used only where the rule "no sale without protection on offer" is on (state/night_putgap.json, s56.py). Everything else sells as before."""
import time

C = 0.001
SLICE = 15


def gate(bot, key, side):
    import s56 as S56
    c = S56.cfg()
    return key == "trend" and float(bot.cfg.get("wing") or 0) > 0 and S56.on(c) and side in c.get("sides", ["PE"])


def room(bot, spot, o, kind, n, bid):
    """contracts of hedge on offer now for a sale at this strike (0 when the check fails)"""
    try:
        import oppfirst as OF
        leg = dict(id=-1, side=o["typ"], sym=o["sym"], strike=o["strike"], qty=n * C, entry=bid, dir="S", kind=kind)
        return min(n, int(OF._hedge_depth(bot, spot, leg, n)))
    except Exception as e:
        bot.log("s67 hedge check failed: %s" % e)
        return 0


def step(bot, o, n):
    """called by sell_smart: exactly one sell order"""
    how, px = bot._st67
    if how == "polite":
        f, a, fe = bot._order(o["sym"], "sell", n, px, False, SLICE)
    else:
        f, a, fe = bot._sweep(o["sym"], "sell", n, px, False, bot.cfg["fill_wait_s"])
    return [(o, f, a, fe)] if f else []


def bare(bot, id0):
    """contracts sold in this round that are not hedged"""
    n = 0
    for l in bot.S["legs"]:
        if l["id"] >= id0 and l["dir"] == "S" and not l["closed"] and l.get("kind") not in ("ins", "wing"):
            n += max(0, int(round((l["qty"] - sum(w["qty"] for w in bot.S["legs"] if w.get("kind") == "wing" and w.get("cover") == l["id"] and not w["closed"])) / C)))
    return n


def staged(bot, now, spot, key, kind, side, o0, qty, note):
    import nightlive as NL
    P = bot.cfg
    want = left = int(round(qty / C))
    if want <= 0:
        return None
    id0, first, why, stop = bot.S["next_id"], None, [], False
    for i, o in enumerate([o0] + bot.further(o0, side, P["further"])):
        if left <= 0 or stop:
            break
        ref, walk = None, None
        polite = max(1, int(round(float(P["polite_s"]) / SLICE))) if (i == 0 and float(P["polite_s"]) > 0) else 0
        plan = ["polite"] * polite + ["sweep"] * ((int(P["retries"]) + 1) if i == 0 else 1)
        for j, how in enumerate(plan):
            if left <= 0 or stop:
                break
            t = bot.cl.ticker(o["sym"])
            if ref is None:
                ref = t["bid"]
                if ref < NL.MIN_BID:
                    why.append("%d bid under %g" % (o["strike"], NL.MIN_BID)); break
                walk = max(NL.MIN_BID, NL.tick_round(ref * P["walk"], t["tick"] or 0.5, True))
            n = room(bot, spot, o, kind, left, max(t["bid"], NL.MIN_BID)) if t["bid"] >= NL.MIN_BID else 0
            if n < 1:
                why.append("%d no hedge on offer within the limit" % o["strike"])
                if i > 0:
                    break
                if how == "polite":
                    bot.sleep(SLICE); continue
                break                                        # no hedge: no long wait here, look at the farther strikes
            else:
                px = walk
                if how == "polite":
                    px = NL.tick_round((t["bid"] + t["ask"]) / 2, t["tick"] or 0.5, True) if t["ask"] > t["bid"] else 0
                    if px <= t["bid"]:
                        continue
                k0 = bot.S["next_id"]
                bot._st67 = (how, px)
                try:
                    leg = bot._open(now, spot, key, kind, side, o, round(n * C, 3), "S", note)      # books the sale and buys its hedge at once
                finally:
                    bot._st67 = None
                if bot.S.get("halt"):
                    stop = True
                got = sum(int(round(l["qty"] / C)) for l in bot.S["legs"] if l["id"] >= k0 and l["dir"] == "S" and l.get("set") == key)
                left -= got
                first = first or leg
                if bare(bot, id0) > 0:
                    why.append("%d hedge not complete: no more sold now" % o["strike"]); stop = True
            if left > 0 and not stop and how == "sweep" and j < len(plan) - 1:
                if bot.now_fn().hour * 100 + bot.now_fn().minute >= 2355:
                    break
                bot.sleep(P["retry_wait_s"])
    if left > 0:
        bot.notify("%s sold %d of %d contracts - rest skipped" % (bot.lab, want - left, want), "; ".join(dict.fromkeys(why)) or "walk-away price / thin book")
    return first
