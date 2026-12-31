"""Stage 66 (31-Dec-2026): strikes that Delta has listed but not opened yet ("Under Auction, post only") are not used for new orders,
and the emergency protection (crash guard) also looks inward, up to the sold strike, when the far strikes are closed or do not fill.
Settings (optional file state/s66.json): on, cache_s, tries (per strike), msg_s."""
import os, json, time
DEF = dict(on=True, cache_s=10, tries=2, msg_s=300)
H = os.path.dirname(os.path.abspath(__file__))


def cfg():
    c = dict(DEF)
    try:
        c.update(json.load(open(os.path.join(H, "state", "s66.json"))))
    except Exception:
        pass
    return c


def closed(bot, sym):
    """why a new order on this option cannot trade now ('' = it can). Unknown or no answer = treated as open: never blocks by mistake"""
    c = cfg()
    if not c["on"]:
        return ""
    M = bot.__dict__.setdefault("_s66c", {})
    x = M.get(sym)
    if x and time.time() - x[0] < float(c["cache_s"]):
        return x[1]
    why = ""
    try:
        r = bot.cl._http("GET", "/v2/products/%s" % sym).get("result")
        st = str((r or {}).get("trading_status") or "") if isinstance(r, dict) else ""
        if st.startswith("disrupted"):
            why = "not open yet (%s)" % st
    except Exception:
        pass
    if not why:
        try:
            t = bot.cl.ticker(sym)
            if t["bid"] > 0 and t["ask"] > 0 and t["bid"] > t["ask"] + 1e-9:     # bids above asks = nothing is being matched
                why = "under auction (bid %.1f above ask %.1f)" % (t["bid"], t["ask"])
        except Exception:
            pass
    M[sym] = (time.time(), why)
    return why


def block(bot, sym, side, n, reduce_only):
    """True = do not send this new order"""
    if reduce_only:
        return False
    why = closed(bot, sym)
    if why:
        L = bot.__dict__.setdefault("_s66l", {})
        if time.time() - L.get(sym, 0) > 60:
            L[sym] = time.time()
            bot.log("s66 %s %s x%d not sent: %s" % (side, sym, n, why))
    return bool(why)


def cands(bot, o0, typ, k, is_full):
    """emergency protection: the wanted strike, up to k farther ones, then inward (farthest first) up to the sold strike"""
    out = [o0] + bot.further(o0, typ, k)
    sold = [l["strike"] for l in bot.open_legs() if l["dir"] == "S" and l["side"] == typ and l.get("kind") not in ("ins", "wing")]
    if not sold:
        return out
    S = bot.S
    same = [o for o in (bot.ch or []) if o["typ"] == typ and (not S.get("exp") or o.get("exp") in (None, S["exp"])) and not is_full(o, S.get("full", []))]
    if typ == "CE":
        inn = sorted([o for o in same if max(sold) < o["strike"] < o0["strike"]], key=lambda o: -o["strike"])
    else:
        inn = sorted([o for o in same if o0["strike"] < o["strike"] < min(sold)], key=lambda o: o["strike"])
    return out + inn


def insurance(bot, o0, want, typ, is_full, tick_round):
    """replaces buy_insurance: skips closed strikes, a few tries per strike, goes on until everything is bought; tells Sudip if not"""
    P, c = bot.cfg, cfg()
    fills, left, seen = [], int(want), []
    for o in cands(bot, o0, typ, P["further"], is_full):
        if left <= 0:
            break
        why = closed(bot, o["sym"])
        if why:
            seen.append("%.0f %s" % (o["strike"], why)); continue
        t = bot.cl.ticker(o["sym"])
        if t["ask"] <= 0:
            seen.append("%.0f no offer" % o["strike"]); continue
        cap = tick_round(t["ask"] * P["ins_cap"], t["tick"] or 0.5, False)
        got = 0
        for i in range(max(1, int(c["tries"]))):
            f, a, fe = bot._sweep(o["sym"], "buy", left, cap, False, P["fill_wait_s"])
            if f:
                fills.append((o, f, a, fe)); left -= f; got += f
            if left <= 0:
                break
            if i < int(c["tries"]) - 1:
                bot.sleep(2)
        seen.append("%.0f bought %d (ask %.1f)" % (o["strike"], got, t["ask"]))
    bot.log("s66 emergency protection: %d of %d bought | %s" % (want - left, want, " | ".join(seen) or "no strike beyond the sold one"))
    if left > 0 and time.time() - bot.__dict__.get("_s66m", 0) > float(c["msg_s"]):
        bot._s66m = time.time()
        bot.notify("%s EMERGENCY PROTECTION NOT COMPLETE: %d of %d bought" % (bot.lab, want - left, want),
                   "%s\nThe stop order on Delta stays for the part that is not protected. The bot tries again." % ("; ".join(seen) or "no strike beyond the sold one"))
    return fills
