"""STAGE 58 (23-Dec-2026, Sudip 04:41 "Built it. Agreed."): an order counts as finished only when Delta says so.
Fault of the night 22-Dec: a waiting protection bid (13 @ 18) was not cancelled by Delta, LiveNight._order ignored the failed cancel and
returned "0 filled"; 5 minutes later the bot bought 13 more, then the old bid filled too -> 13 extra, position mismatch, halt.
Now, for EVERY order that goes through LiveNight._order (sales, protection, insurance, tail, buy-backs):
 - after the wait the order is cancelled and READ; repeated (up to `tries`) until Delta shows cancelled / closed / rejected / all filled;
 - every failed cancel or read is written to the log with its reason;
 - an order that still cannot be confirmed is kept in S["pend58"]; it is cancelled and read again every `every_s` seconds;
 - while it is unsettled no new order of the same kind (buy or sell, calls or puts) is sent; closing (reduce-only) orders are allowed;
 - a fill that comes later is written into the books (sale, protection, buy-back) with its real price, so nothing is bought or sold twice.
Also: an order whose reply was lost (time-out, 5xx) is looked up by our own tag before anything else is done.
No trading rule changes. Switch: state/night_s58.json {"on": true}; off = old behaviour."""
import os, json, time, datetime as dt
C = 0.001
DEF = dict(on=True, tries=5, every_s=15, lost_looks=2, blind_s=600, drop_h=20)
FINAL = ("cancelled", "rejected", "closed")


def cfg():
    c = dict(DEF)
    try:
        c.update(json.load(open(os.path.join(os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot")), "state", "night_s58.json"))))
    except Exception:
        pass
    return c


def _pend(bot):
    return bot.S.setdefault("pend58", [])


def _final(o):
    return o["state"] in FINAL or (o["size"] > 0 and o["filled"] >= o["size"])


def ctx(bot, **k):
    """who asked for the next orders (so a late fill can be booked as the right leg)"""
    old = getattr(bot, "_ctx58", None)
    bot._ctx58 = k
    return old


def _by_tag(bot, sym, cid, side=None, n=None):
    """find our own order by its tag. returns (order or None, True if Delta could be asked)"""
    import liveorders as LO
    if not hasattr(bot.cl, "_p"):
        return None, True
    for path, q in (("/v2/orders", {"states": "open,pending"}), ("/v2/orders/history", {"page_size": 50})):
        for r in bot.cl._p("GET", path, q).get("result") or []:
            if str(r.get("client_order_id") or "") == cid and r.get("product_symbol") in (None, sym) and r.get("side") in (None, side) and (n is None or int(r.get("size") or 0) == int(n)):
                return LO.norm(r), True
    return None, True


def _settle(bot, oid, sym, last, tries, pause=True):
    """cancel + read until final. returns (last known order, confirmed)"""
    o = last
    for i in range(tries):
        try:
            bot.cl.cancel(oid, sym)
        except Exception as e:
            bot.log("s58 cancel of order %s %s failed (try %d): %s" % (oid, sym, i + 1, e))
        try:
            o = bot.cl.order(oid)
            if _final(o):
                return o, True
        except Exception as e:
            bot.log("s58 read of order %s %s failed (try %d): %s" % (oid, sym, i + 1, e))
        if pause and i < tries - 1:
            bot.sleep(1 + i)
    return o, False


def blocked(bot, sym, side, reduce_only):
    if reduce_only:
        return None
    k = getattr(bot, "_ctx58", None) or {}
    before_sale = side == "buy" and k.get("kind") == "wing" and not any(l["id"] == k.get("cover") and l["dir"] == "S" for l in bot.S.get("legs", []))
    for p in _pend(bot):
        if not p["ro"] and p["sym"][0] == sym[0] and (p["side"] == side or before_sale):
            return p                                       # before_sale: protection for a sale still to be made waits while a sale is unsettled
    return None


def tag(bot, base):
    """one tag = one order (the old tag repeats within 0.1 s)"""
    bot._seq58 = (getattr(bot, "_seq58", 0) + 1) % 10000
    return "%s%04d" % (base, bot._seq58)


def refusal(e):
    """a clear no from Delta (4xx): the order does not exist there"""
    st = getattr(e, "status", None)
    return (st is not None and 400 <= int(st) < 500) or "HTTP 4" in str(e)


def tp_wait(bot, leg):
    """an unsettled closing order on this option: no new resting buy-back yet"""
    return any(p["ro"] and p["side"] == "buy" and p["sym"] == leg["sym"] for p in _pend(bot))


def tp_lost(bot, leg, n, px, cid, e):
    """the reply to a resting buy-back order was lost: look for it, cancel it, book what it filled; then a new one is placed"""
    if not cfg().get("on") or refusal(e) or not hasattr(bot.cl, "_p"):
        return
    bot.log("s58 reply lost for the buy-back order on %s: %s - looking it up by tag %s" % (leg["sym"], e, cid))
    _pend(bot).append(dict(oid=None, cid=cid, sym=leg["sym"], side="buy", n=int(n), px=px, ro=True, booked=0, bval=0.0, bfee=0.0, t=time.time(), looks=0,
                           night=bot.S.get("night"), ctx={}))


def order(bot, sym, side, n, price, reduce_only, wait_s, cid):
    """replaces the body of LiveNight._order after the size checks. returns (filled, avg, fee)"""
    c = cfg()
    cid = tag(bot, cid)
    p = blocked(bot, sym, side, reduce_only)               # settled and booked only at the top of a step, never in the middle of a buy or sale
    if p:
        bot.log("s58 no new %s order on %s: the earlier order %s on %s is not settled yet" % (side, sym, p.get("oid") or p["cid"], p["sym"]))
        return 0, 0.0, 0.0
    rec = dict(oid=None, cid=cid, sym=sym, side=side, n=int(n), px=price, ro=bool(reduce_only), booked=0, bval=0.0, bfee=0.0,
               t=time.time(), looks=0, night=bot.S.get("night"), ctx=dict(getattr(bot, "_ctx58", None) or {}))

    def keep(o):
        if o:
            rec.update(oid=o["id"], booked=o["filled"], bval=o["filled"] * o["avg"], bfee=o["fee"])
        _pend(bot).append(rec)
        bot.save()
        bot.notify("%s ORDER NOT CONFIRMED %s" % (bot.lab, sym), "%s %d @ %s: Delta has not confirmed that this order is finished. No new %s order on this side until it is; "
                   "a late fill will be booked by itself." % (side, n, price, side))
    try:
        o = bot.cl.place(sym, side, int(n), price, reduce_only, cid)
    except Exception as e:
        if refusal(e) or not hasattr(bot.cl, "_p"):
            raise                                          # a clear refusal: nothing is on Delta
        bot.log("s58 reply lost for %s %d %s @ %s: %s - looking it up by tag %s" % (side, n, sym, price, e, cid))
        o = None
        for i in range(3):
            bot.sleep(1 + i)
            try:
                o, _ = _by_tag(bot, sym, cid, side, n)
            except Exception as x:
                bot.log("s58 look-up failed: %s" % x)
            if o:
                break
        if not o:                                          # not seen yet: it may still appear, so it is watched
            keep(None)
            return 0, 0.0, 0.0
    t_end = time.time() + wait_s
    while not _final(o) and time.time() < t_end:
        bot.sleep(1)
        try:
            o = bot.cl.order(o["id"])
        except Exception as e:
            bot.log("s58 read of order %s failed while waiting: %s" % (o["id"], e))
    if not _final(o):
        o, ok = _settle(bot, o["id"], sym, o, int(c["tries"]))
        if not ok:
            keep(o)
    return o["filled"], o["avg"], o["fee"]


# ------------------------------------------------------------------ later: settle and book
def _book(bot, now, p, f, avg, fee):
    S, side_t = bot.S, ("CE" if p["sym"][0] == "C" else "PE")
    x = p.get("ctx") or {}
    qty, tag = round(f * C, 3), "late fill of order %s" % (p.get("oid") or p["cid"])
    head = "%s LATE FILL booked: %s %s %d contracts @ %.1f" % (bot.lab, "BOUGHT" if p["side"] == "buy" else "SOLD", p["sym"], f, avg)
    over = p["night"] != S.get("night") or now.timestamp() > float(S.get("exp") or 0)
    if S.get("finished") and not over and not p["ro"]:
        S["finished"] = None                               # the night was closed too early: this leg opens it again
    if over:
        bot.notify("%s CHECK DELTA BY HAND" % bot.lab, "order %s %s filled %d @ %.1f after its night was closed in the books; not booked." % (p.get("oid"), p["sym"], f, avg))
        return
    if p["ro"]:                                            # a closing order
        d = "S" if p["side"] == "buy" else "B"
        for l in [l for l in S["legs"] if not l.get("closed") and l["sym"] == p["sym"] and l["dir"] == d]:
            if f <= 0:
                break
            m = int(round(l["qty"] / C)); k = min(f, m); part, share = k * C, k / float(m); fe = fee * k / max(1, f)
            pnl = ((l["entry"] - avg) if d == "S" else (avg - l["entry"])) * part - l["fee"] * share - fe
            S["total_pnl"] += pnl
            if k >= m:
                l["closed"], l["exit"], l["pnl"] = True, avg, pnl + l.get("pnl_part", 0.0)
            else:
                l["qty"] = round(l["qty"] - part, 3); l["fee"] -= l["fee"] * share; l["pnl_part"] = l.get("pnl_part", 0.0) + pnl
            bot.row(now, "EXIT-LATE", dict(l, qty=round(part, 3)), avg, fe, pnl, tag)
            f -= k; fee -= fe
        if f > 0:
            bot.notify("%s CHECK DELTA BY HAND" % bot.lab, "closing order %s %s filled %d more than the books have open." % (p.get("oid"), p["sym"], f))
        else:
            bot.notify(head, "a closing order that Delta had not confirmed")
        return
    buy = p["side"] == "buy"
    leg = dict(id=S["next_id"], set=x.get("set") or ("wing" if buy else "trend"), kind=x.get("kind") or ("wing" if buy else "main"), side=side_t, sym=p["sym"],
               strike=float(p["sym"].split("-")[2]), qty=qty, dir="B" if buy else "S", entry=avg, t=now.isoformat(), closed=False, exit=None, fee=fee, late58=True)
    if x.get("cover") is not None:
        leg["cover"] = x["cover"]
    S["next_id"] += 1
    S["legs"].append(leg)
    bot.row(now, "BUY" if buy else "SELL", leg, avg, fee, 0.0, tag)
    O = S.get("oppf") or {}
    opp = O.get("night") == S.get("night") and O.get("side") == side_t
    if not buy:
        if leg["set"] not in S.get("fired", []):
            S.setdefault("fired", []).append(leg["set"])
        V = S.get("v7") or {}
        if V.get("night") == S.get("night") and V.get("tag") == leg["set"] and V.get("side") == side_t:
            V["sold"] = round(float(V.get("sold") or 0) + qty, 3)
        if opp and O.get("tag") == leg["set"]:
            leg["oppf"] = O["night"]
            O["sold"] = round(float(O.get("sold") or 0) + qty, 3)
        bot._wing_retry_t = 0                              # protection for it is looked for at once
    elif leg["kind"] == "wing" and opp and not any(l["id"] == leg.get("cover") and l["dir"] == "S" for l in S["legs"]):
        leg["oppf"] = O["night"]                           # bought for the opposite leg before its sale
        O["wing"] = round(float(O.get("wing") or 0) + qty, 3)
    if opp:
        try:
            import oppfirst
            oppfirst._recover(bot, O)
            if buy and leg.get("oppf") and not O.get("done"):
                oppfirst._hold(bot, now, O, True)          # it waits for its sale (not sold back, not bought again)
                O["next"] = 0
        except Exception as e:
            bot.log("s58 recover failed: %s" % e)
    bot.notify(head, "an order that Delta had not confirmed before; now in the books")


def tick(bot, now):
    """top of every step: settle the unconfirmed orders and book late fills. returns True if something changed"""
    P = _pend(bot)
    if not P:
        return False
    c, ts = cfg(), time.time()
    if ts - float(getattr(bot, "_t58", 0) or 0) < float(c["every_s"]):
        return False
    bot._t58, changed = ts, False
    for p in list(P):
        if ts - p["t"] > float(c["drop_h"]) * 3600:
            P.remove(p); changed = True
            bot.notify("%s CHECK DELTA BY HAND" % bot.lab, "order %s on %s could not be confirmed for %g h; no longer watched." % (p.get("oid") or p["cid"], p["sym"], float(c["drop_h"])))
            continue
        if not p.get("oid"):                               # the reply was lost: is it on Delta at all?
            try:
                o, _ = _by_tag(bot, p["sym"], p["cid"], p["side"], p["n"])
            except Exception as e:
                bot.log("s58 look-up of %s failed: %s" % (p["cid"], e))
                continue
            if not o:
                if ts - float(p.get("look_t") or 0) >= 5:
                    p["looks"] += 1; p["look_t"] = ts
                if p["looks"] >= int(c["lost_looks"]):
                    bot.log("s58 order %s on %s never reached Delta - forgotten" % (p["cid"], p["sym"]))
                    P.remove(p)
                changed = True
                continue
            p["oid"] = o["id"]
        o, ok = _settle(bot, p["oid"], p["sym"], None, 1, pause=False)
        if o is None:
            continue
        new = o["filled"] - p["booked"]
        if new > 0:
            val, fe = o["filled"] * o["avg"], o["fee"]
            avg, dfe = (val - p["bval"]) / new, fe - p["bfee"]
            p.update(booked=o["filled"], bval=val, bfee=fe)
            _book(bot, now, p, new, avg, dfe)
            changed = True
            if not p["ro"]:
                try:
                    bot._night_cap(p["side"], new, True)
                except Exception as e:
                    bot.log("s58 night total: %s" % e)
        if ok:
            bot.log("s58 order %s on %s settled: %s, %d of %d filled" % (p["oid"], p["sym"], o["state"], o["filled"], p["n"]))
            P.remove(p)
            changed = True
    O = bot.S.get("oppf") or {}
    if O and not O.get("done") and any(not p["ro"] and ("CE" if p["sym"][0] == "C" else "PE") == O.get("side") for p in P):
        O["next"] = max(float(O.get("next") or 0), ts + 60)   # the opposite leg waits (its protection is not sold back or bought again) until this is settled
    if changed:
        bot.save()
    return changed


def blind(bot):
    """an order is unconfirmed: its fill may not be in the books yet, so a difference with Delta proves nothing (at most blind_s seconds)"""
    ts, m = time.time(), float(cfg()["blind_s"])
    return any(ts - p["t"] < m for p in _pend(bot))


def awake(bot, now):
    """main loop: keep stepping while a night whose legs are all closed is not yet written off (it waited for an unconfirmed order)"""
    S = bot.S
    return bool(S.get("night") and S.get("legs") and not S.get("finished") and not bot.open_legs() and now.timestamp() < float(S.get("exp") or 0) + 3600)


def keep_tp(bot, leg, oid, why):
    """a resting 90 % buy-back whose cancel or last read failed: never forget it"""
    if not cfg().get("on"):
        return
    bot.log("s58 buy-back order %s on %s not confirmed cancelled: %s" % (oid, leg["sym"], why))
    seen = int(leg.get("tp_seen") or 0)
    _pend(bot).append(dict(oid=oid, cid="tp", sym=leg["sym"], side="buy", n=int(round(leg["qty"] / C)), px=leg.get("tp_px"), ro=True, booked=seen,
                           bval=seen * float(leg.get("tp_px") or 0), bfee=0.0, t=time.time(), looks=0, night=bot.S.get("night"), ctx={}))
