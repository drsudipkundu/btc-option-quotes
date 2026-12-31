"""Stage 67 (31-Dec-2026, Sudip 10:42 "what will be the selling and buying sequence"): smart sell of the TREND leg, hedge in step with the sale.
Every single sell order of the trend leg goes like this:
  1. strike first choice (later the farther ones, as smart sell always did);
  2. look at the live book: how many contracts of hedge are on offer for THIS strike within the limit. None -> this strike is not sold now;
  3. sell at most that many: offers at the middle price for 60 s in slices of 15 s, then into the bids down to 80 % of the start bid, 3 retries 3 min apart,
     then up to 4 farther strikes (once each);
  4. whatever was sold is hedged AT ONCE, before the next sell order. If the hedge is not complete, no more is sold in this round.
Part by part (Sudip 31-Dec 11:09 "sell 25 with 25 hedges now, and keep trying for the other 15"): a hedge for a PART of the quantity is enough to start
(at least part_min = 5 contracts, or all that is left); the rest of the 23:30 part is tried again every minute until 02:40, never at a nearer strike,
each time only with its own hedge on offer and only when everything sold so far is hedged. From 02:30 to 02:40 the second half is sold in the same way beside it (its own strike pick, its own hedges).
Sudip 31-Dec 11:21: nothing sold at all by 02:30 = the whole night quantity may still be sold until 02:40, with its hedge, never nearer than the 23:30 choice
(test: selling it at a fresh, nearer strike doubled the worst night, so that is not done).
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


def staged(bot, now, spot, key, kind, side, o0, qty, note, late=False):
    import nightlive as NL
    import s56 as S56
    P = bot.cfg
    pk, bot._pk67 = getattr(bot, "_pk67", None), None        # set only for the 23:30 sale (s56.block)
    bot._none67 = None
    _hm = bot.now_fn().hour * 100 + bot.now_fn().minute
    if pk and 230 <= _hm < 600:                              # first sale only at 02:30 or later: the second half follows at once, never nearer than this
        bot.S["s67late"] = dict(night=bot.S.get("night"), k0=float(o0["strike"]), side=side)
    want = left = int(round(qty / C))
    if want <= 0:
        return None
    id0, first, why, stop = bot.S["next_id"], None, [], False
    for i, o in enumerate([o0] + bot.further(o0, side, P["further"])):
        if left <= 0 or stop:
            break
        ref, walk = None, None
        polite = max(1, int(round(float(P["polite_s"]) / SLICE))) if (i == 0 and float(P["polite_s"]) > 0) else 0
        if late:
            polite = min(polite, 1)
        plan = ["polite"] * polite + ["sweep"] * ((int(P["retries"]) + 1) if i == 0 and not late else 1)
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
            if n < min(left, S56.part_min()):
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
    if left > 0 and not late:
        txt, sold = "; ".join(dict.fromkeys(why)) or "walk-away price / thin book", want - left
        if pk and sold > 0 and S56.part():
            u = int(S56.cfg()["until_hm"])
            bot.S["s67r"] = dict(night=bot.S.get("night"), key=key, kind=kind, side=side, pk=pk, k0=float(o0["strike"]), left=left, want=want, note=note,
                                 next=time.time() + float(S56.cfg()["retry_s"]), done=False)
            bot.save()
            bot.notify("%s sold %d of %d contracts - still trying for the other %d" % (bot.lab, sold, want, left),
                       "%s. Tried again every minute until %02d:%02d IST, only with a hedge on offer." % (txt, u // 100, u % 100))
        else:
            if pk and sold == 0 and "hedge" in txt:
                bot._none67 = txt
            bot.notify("%s sold %d of %d contracts - rest skipped" % (bot.lab, sold, want), txt)
    return first


def after_first(bot, p, o):
    """the 23:30 sale of the trend leg sold nothing because the hedge went away at the last moment: wait for a hedge as if it had never been there"""
    import s56 as S56
    txt, bot._none67 = getattr(bot, "_none67", None), None
    if txt and p.get("key") == "trend":
        S56.again(bot, p, o, txt)


def held(bot):
    """BTC of the first part still being tried on its own (never nearer than its strike): the second half does not count it"""
    R = bot.S.get("s67r")
    return round(R["left"] * C, 3) if R and not R.get("done") and R.get("night") == bot.S.get("night") else 0.0


def keep_late(bot, side, strike):
    """second half right after a first sale at 02:30 or later: not nearer than that first strike"""
    L = bot.S.get("s67late")
    if not L or L.get("night") != bot.S.get("night") or L.get("side") != side:
        return strike
    k0 = float(L["k0"])
    if strike in (0, 9999999):
        return k0
    return max(k0, strike) if side == "CE" else min(k0, strike)


def rest_tick(bot, now, spot, ch):
    """one try for the rest of the 23:30 part. Returns True when something changed"""
    import nightlive as NL, nightv7 as NV7, nightlogic as LG, s56 as S56, guard
    S, R = bot.S, bot.S.get("s67r")
    if not R or R.get("done") or R.get("night") != S.get("night"):
        return False

    def end(why):
        R["done"], R["why"] = True, why
        bot.notify("%s rest of the first part: %s" % (bot.lab, "all sold" if R["left"] <= 0 else "%d contracts not sold" % R["left"]), why)
        bot.save()
        return True

    V = S.get("v7")
    V = V if V and V.get("night") == S.get("night") and V.get("tag") == R["key"] else None
    c, hm = S56.cfg(), now.hour * 100 + now.minute
    if not (hm >= 2330 or hm < int(c["until_hm"])):
        return end("time is over; it goes with the 02:30 part" if V and not V.get("dead") and int(c["until_hm"]) <= 230 else "no hedge or no buyer within the limits until %02d:%02d IST" % (int(c["until_hm"]) // 100, int(c["until_hm"]) % 100))
    if not (S56.on(c) and S56.part(c) and R["side"] in c.get("sides", ["PE"])):
        return end("rule switched off")
    if any(l.get("kind") == "ins" for l in S["legs"]) or S.get("cut_night") == S.get("night"):
        return end("crash guard protection bought or /cut done")
    if V and V.get("dead") and V.get("why") != "all sold":
        return end("the split was stopped: %s" % V.get("why"))
    if bot.cfg.get("caution"):
        return end("/caution is on")
    if not any(l["dir"] == "S" and l.get("set") == R["key"] and l.get("kind") not in ("ins", "wing") for l in bot.open_legs()):
        return end("what was sold is already bought back")
    if time.time() < R.get("next", 0):
        return False
    R["next"] = time.time() + float(c["retry_s"])
    if not NV7._hedged(bot, dict(side=R["side"])):
        return False
    left = R["left"]
    if V:
        left = min(left, int(round((float(V["Q"]) - float(V.get("sold") or 0)) / C)))
    else:                                                    # no split: count what is really in the books (an order Delta confirmed late included)
        left = min(left, R["want"] - sum(int(round(l["qty"] / C)) for l in S["legs"] if l["dir"] == "S" and l.get("set") == R["key"] and l.get("kind") == R["kind"]))
    left = min(left, int(NV7._cap_room(bot) / C + 1e-6))
    if left < 1:
        R["left"] = 0 if V and V.get("why") == "all sold" else R["left"]
        return end("nothing more may be sold tonight (night quantity or limit reached)")
    ce, k = R["side"] == "CE", float(R["k0"])
    try:
        ind = getattr(bot, "_v7_ind", None)
        import s51 as S51
        x = float(LG.make_picks(spot, S51.ivmin(spot, ind, ch), ch, S.get("full", []), far=True)["%s_%s" % (R["side"].lower(), R["pk"])])
        if x not in (0, 9999999):
            k = max(k, x) if ce else min(k, x)               # farther is fine, nearer never
    except Exception as e:
        bot.log("s67 pick failed, first strike kept: %s" % e)
    o = next((z for z in ch if z["typ"] == R["side"] and abs(z["strike"] - k) < 1e-6), None)
    if not o or float(o.get("bid") or 0) < NL.MIN_BID or not S56.ok(bot, spot, o, left * C, R["kind"])[0]:
        return False
    try:
        guard.check_order(o["sym"], "sell", round(left * C, 3), False, bot.cl.positions())
    except guard.LimitBreach as e:
        return end("size limit: %s" % e)
    id0 = S["next_id"]
    leg = staged(bot, now, spot, R["key"], R["kind"], R["side"], o, round(left * C, 3), "rest of the first part", late=True)
    got = sum(int(round(l["qty"] / C)) for l in S["legs"] if l["id"] >= id0 and l["dir"] == "S" and l.get("set") == R["key"])
    if got:
        R["left"] -= got
        if V:
            V["sold"] = round(float(V.get("sold") or 0) + got * C, 3)
            V["parts"].append(dict(i=len(V["parts"]), sym=leg["sym"] if leg else o["sym"], qty=round(got * C, 3), spot=round(spot, 1)))
        if R["left"] <= 0:
            return end("sold with hedges")
        bot.save()
    return True
