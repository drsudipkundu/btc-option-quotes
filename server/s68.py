"""STAGE 68 + 70 + 74: the TREND LEG, own hedge; since stage 74 in slices, at most 5 x the night sale of the side.
Stage 68 (31-Dec-2026): when BTC is at or beyond a strike sold by tonight's night sale (main leg or opposite leg), the bot sells ONE more option on that side:
 - strike: `k` (1.5) x the expected move for the time left beyond BTC, first of the next 3 listed strikes; always farther than everything sold on
   that side, never a strike we hold as protection, bid 10 USD or more;
 - quantity: at most `f` (0.5) x the open quantity of the touched side's night sale;
 - sold the stage 67 way: only with its own hedge on offer (50 % limit, MIX distance), part by part, hedge bought at once after every sale;
 - tried every `retry_s` (5 min); once per side per night; not in the last `min_left_s` (20 min).
Stage 70 (1-Jan-2027, Sudip "Option a"; switched on by the settings slow_n / lat / dyn, without them the bot is stage 68 exactly):
 - WAIT FOR THE SLOWDOWN (`slow_n` = 30): after the touch nothing is sold until BTC has made NO NEW HIGH (call side) / NO NEW LOW (put side) for
   slow_n minutes, measured on 1-minute prices since the night sale. Prices not readable = no sale.
 - STAYS ARMED (`lat` = 0.5): once touched, the sale may also come after BTC has gone back inside, as long as the chance of touching the sold
   strike again in the time left is `lat` or more. No time limit.
 - SIZE LIMITS: the quantity is cut to what state/limits.json still leaves (per order, open total, sold and bought per night; all multiples of the
   base), so a higher `f` later is never refused as a whole; less than 1 contract of room = no trend leg.
 - QUANTITY (`dyn`): only as much as recovers the open loss of that side's night sale (cost to close it now - premium received - gain on its hedge)
   from the trend leg's net premium (its bid - its hedge's ask), never more than `f` x the open quantity. No open loss = no trend leg.
Stage 74 (2-Jan-2027, Sudip 17:34 "phased and sliced version till it covers the 2nd breakeven and cap max 5 x", 18:15 "install it tonight"):
 - IN SLICES (`phase`): after the first trend leg the side stays armed; a further slice is sold when the open loss of the side's night sale that the
   open slices' net premium (premium received - their hedges) does not cover has grown beyond `phase_step` (0.2) x that net premium. Each slice
   waits for the slowdown and `retry_s` again, picks its strike afresh (it may be the strike of an earlier slice) and has its own hedge.
 - CEILING (`phase_depth`): never aims at more than the deepest point of the loss valley of the side's night sale
   (distance sold strike -> farthest hedge strike x quantity - premium received + hedge cost); beyond it the hedges take over.
 - CAP (`phase_total`): all slices sold that night on the side together at most `f` (5) x the open quantity of the side's night sale;
   a slice that was bought back frees no room.
 - TAIL COUNTED (`tail_in_loss`): the gain of a tail option bought on the side is taken off the open loss.
 Without `phase` the bot is stage 70 exactly. No slices after the side's night sale is closed or emergency protection was bought.
 Tests 2-Jan-2027 (Rs per 0.01 BTC a year, stage 73 -> this): real Delta 2,108 -> 2,547, worst night -586 same; invented crash market 236 -> 1,012,
 worst night -3,777 -> -3,757, open loss -5,997 -> -10,365. The replay fills any quantity at the quote and does not check free money.
Nothing is sold in a halt, pause, loss-brake block, after a /cut, after emergency protection was bought on that side, or while an earlier sale on
that side is not fully hedged. Size limits (guard) apply.
Tests 1-Jan-2027 (Rs per 0.01 BTC a year, the trend leg alone, at the touch -> after the slowdown): real -59 -> +97, Deribit -454 -> +82, model -130 -> +53;
trend legs lost 5 of 16 -> 0 of 16, 19 of 68 -> 3 of 57, 13 of 40 -> 1 of 31. Invented markets disagree (worse in 5 of 8): live at half size, the old
rule stays on paper (trendpaper.py rule T), review after 5 live sales.
Switch (read every time, no restart): state/night_tleg.json {"on": true, "k": 1.5, "f": 5, "slow_n": 30, "lat": 0.5, "dyn": true, "phase": true,
"phase_step": 0.2, "phase_total": true, "phase_depth": true, "tail_in_loss": true}; stage 70: {"on": true, "k": 1.5, "f": 0.5, "slow_n": 30, "lat": 0.5, "dyn": true};
"on": false or no file = stage 67 exactly; without slow_n / lat / dyn = stage 68 exactly."""
import os, json, time, math
C = 0.001
HOME = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
CF = os.path.join(HOME, "state", "night_tleg.json")
DEF = dict(on=False, k=1.5, f=0.5, min_left_s=1200, retry_s=300, procs=["nightlive.py"], slow_n=0, lat=None, dyn=False)
SRC = ("main", "quiet", "extra")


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


def _st(bot):
    T = bot.S.get("tleg")
    if not T or T.get("night") != bot.S.get("night"):
        T = bot.S["tleg"] = dict(night=bot.S.get("night"), CE={}, PE={})
    return T


def _tell(bot, d, key, title, body):
    if d.get("told") != key:
        d["told"] = key
        bot.notify("%s %s" % (bot.lab, title), body)


def candles(t0, t1):
    """1-minute BTCUSD candles [{time, high, low}] from t0 to t1 (seconds). Read-only price request."""
    import delta_api as d
    out, a, t1 = {}, int(t0), int(t1) + 1
    for _ in range(8):                                   # at most 8 requests of 10 hours each; never an endless loop
        if a >= t1:
            break
        b = min(t1, a + 600 * 60)
        for x in d.public("/v2/history/candles", {"resolution": "1m", "symbol": "BTCUSD", "start": a, "end": b}).get("result") or []:
            out[int(x["time"])] = dict(time=int(x["time"]), high=float(x["high"]), low=float(x["low"]))
        a = b
    return [out[k] for k in sorted(out)]


def _ts(l, dflt):
    try:
        import datetime as _dt
        return _dt.datetime.fromisoformat(str(l.get("t"))).timestamp()
    except Exception:
        return dflt


def slowed(now_ts, t0, ce, n_min):
    """(True / False / None, text). True = no new high (ce) / low in the last n_min minutes compared with everything since t0. None = cannot tell"""
    cut = now_ts - n_min * 60.0
    if cut - t0 < 60:
        return None, "the night sale is less than %d minutes old" % n_min
    cs = candles(t0, now_ts)
    old = [c for c in cs if c["time"] + 60 <= cut]
    rec = [c for c in cs if c["time"] + 60 > cut]
    if not old or len(rec) < max(3, n_min // 2) or now_ts - max(c["time"] for c in rec) > 300:
        return None, "the 1-minute prices are not complete"
    if ce:
        a, b = max(c["high"] for c in rec), max(c["high"] for c in old)
        return a <= b, "highest %.0f in the last %d minutes, %.0f before" % (a, n_min, b)
    a, b = min(c["low"] for c in rec), min(c["low"] for c in old)
    return a >= b, "lowest %.0f in the last %d minutes, %.0f before" % (a, n_min, b)


def chance(K, spot, hv, left, ce):
    if (spot >= K) if ce else (spot <= K):
        return 1.0
    z = abs(math.log(K / spot)) / max(hv * math.sqrt(max(left, 1.0) / 31536000.0), 1e-9)
    return math.erfc(z / math.sqrt(2))


def open_loss(bot, ch, op, src, tail=False):
    """USD it costs to close the side's night sale now, minus the premium received, minus the gain on its hedges. None = a price is missing"""
    by = {x["sym"]: x for x in ch}
    v = 0.0
    for l in src:
        a = float((by.get(l["sym"]) or {}).get("ask") or 0)
        if a <= 0:
            return None
        v += (a - float(l["entry"])) * l["qty"]
        for w in op:
            if w.get("kind") == "wing" and w.get("cover") == l["id"]:
                v -= (float((by.get(w["sym"]) or {}).get("bid") or 0) - float(w["entry"])) * w["qty"]
    if tail and src:                                         # stage 74: a tail option bought on this side counts as well
        for w in op:
            if w.get("kind") == "tail" and w.get("dir") == "B" and w.get("side") == src[0]["side"]:
                v -= (float((by.get(w["sym"]) or {}).get("bid") or 0) - float(w["entry"])) * w["qty"]
    return v


def hedge_ask(bot, spot, o, q):
    """ask of the hedge this trend leg would get (MIX distance). None = not readable"""
    import wingmix
    leg = dict(id=-1, side=o["typ"], sym=o["sym"], strike=o["strike"], qty=q * C, entry=float(o.get("bid") or 0), dir="S", kind="tleg")
    w = wingmix.pick_w(bot, leg, spot, float(bot.cfg.get("wing") or 0))
    for x in bot._wing_cands_raw(leg, spot, w):
        if float(x.get("ask") or 0) > 0:
            return float(x["ask"])
    return None


def limit_room(bot):
    """(contracts a trend leg plus its hedge may still take under state/limits.json, text). (None, "") = limits not readable: guard decides as before.
    Limits (autosize.py, all x base): per order, open total (sold + hedge both count), sold per night, bought per night."""
    try:
        import guard
        lim = guard.limits()
        try:
            raw = json.load(open(os.path.join(HOME, "state", "limits.json")))
        except Exception:
            raw = {}
        q = bot.S.get("qcap") or {}
        if q.get("night") != bot.S.get("night"):
            q = dict(sold=0.0, bought=0.0)
        dflt = round(max(0.15, 7 * max(float(bot.cfg.get("base", 0.02)), float(bot.cfg.get("base_big") or 0))), 3)
        r = dict(order=lim["max_order_btc"], open=(lim["max_open_btc"] - guard.open_btc(bot.cl.positions())) / 2.0,
                 sold=float(raw.get("max_sold_night_btc", dflt)) - float(q.get("sold", 0.0)), bought=float(raw.get("max_bought_night_btc", dflt)) - float(q.get("bought", 0.0)))
        k = min(r, key=lambda x: r[x])
        names = dict(order="per-order limit", open="open-total limit", sold="sold-per-night limit", bought="bought-per-night limit")
        return int(max(0.0, r[k]) / C + 1e-6), "%s, %.3f BTC left" % (names[k], max(0.0, r[k]))
    except Exception as e:
        bot.log("s70 limit room not readable: %s" % e)
        return None, ""


def tick(bot, now, spot, ch, ind):
    c = cfg()
    if not on(c):
        return False
    S = bot.S
    if not S.get("night") or not S.get("exp") or S.get("cut_night") == S.get("night") or S.get("halt"):
        return False
    left = float(S["exp"]) - now.timestamp()
    hv = float(S.get("hv14_night") or (ind or {}).get("hv14") or 0)
    if left < float(c["min_left_s"]) or hv <= 0 or spot <= 0:
        return False
    import nightlive as NL, nightv7 as NV7, s56 as S56, s66 as S66, s67 as S67, guard
    T, changed = _st(bot), False
    ch = [o for o in ch if o["exp"] == S["exp"]]
    op = bot.open_legs()
    for side in ("CE", "PE"):
        d = T[side]
        ph = bool(c.get("phase"))                            # TEST 2-Jan-2027: trend leg in phases (a new slice when the uncovered open loss has grown)
        if d.get("done") and (not ph or not d.get("sold") or d.get("end")):
            continue
        ce = side == "CE"
        src = [l for l in op if l["dir"] == "S" and l["side"] == side and l.get("kind") in SRC]
        if not src:
            continue
        K0 = min(l["strike"] for l in src) if ce else max(l["strike"] for l in src)
        at = (spot >= K0) if ce else (spot <= K0)
        if at and not d.get("touch"):
            d["touch"] = now.isoformat(); changed = True
        lat = c.get("lat")
        if lat is not None and d.get("touch"):
            if chance(K0, spot, hv, left, ce) < float(lat) - 1e-9:
                continue                                     # stage 70: touched earlier, but BTC has gone too far back inside
        elif not at:
            continue                                         # only while BTC is at or beyond the sold strike
        name = "call" if ce else "put"
        if any(l.get("kind") == "ins" and l["side"] == side for l in op):
            d.update(done=True, end=True, why="emergency protection was bought on this side"); bot.save(); changed = True
            continue
        if not d.get("arm"):
            d.update(arm=now.isoformat(), K0=K0); changed = True
        if time.time() < d.get("next", 0):
            continue
        d["next"] = time.time() + float(c["retry_s"]); d["tries"] = d.get("tries", 0) + 1; changed = True
        tl_open = [l for l in op if l["dir"] == "S" and l["side"] == side and l.get("kind") == "tleg"]
        tl_all = [l for l in S["legs"] if l["dir"] == "S" and l["side"] == side and l.get("kind") == "tleg"]
        q = int(float(c["f"]) * sum(int(round(l["qty"] / C)) for l in src) + 1e-9) - (sum(int(round(l["qty"] / C)) for l in (tl_all if c.get("phase_total") else tl_open)) if ph else 0)
        if q < 1:
            if ph and d.get("sold"):
                continue                                     # the limit is used up
            d.update(done=True, why="half size is below 0.001 BTC"); continue
        if not NV7._hedged(bot, dict(side=side)):
            _tell(bot, d, "hw", "trend leg waits", "BTC %.0f is at the sold %s %d, but an earlier sale on this side is not fully hedged yet: no trend leg until it is" % (spot, name, K0))
            continue
        n_slow = int(c.get("slow_n") or 0)
        if n_slow > 0:                                       # stage 70: wait until BTC has stopped making new highs / lows
            try:
                ok_s, txt = slowed(now.timestamp(), min(_ts(l, now.timestamp()) for l in src), ce, n_slow)
            except Exception as e:
                ok_s, txt = None, "prices not readable (%s)" % type(e).__name__
            d["slow"] = txt
            if not ok_s:
                _tell(bot, d, "s%s" % ("f" if ok_s is False else "n"), "trend leg waits for the slowdown",
                      "BTC %.0f has touched the sold %s %d. No trend leg until BTC makes no new %s for %d minutes (%s). Looking again every %d minutes." % (
                          spot, name, K0, "high" if ce else "low", n_slow, txt, int(float(c["retry_s"]) / 60)))
                continue
        tg = spot * math.exp((1 if ce else -1) * float(c["k"]) * hv * math.sqrt(left / 31536000.0))
        held = {float(l["strike"]) for l in op if l["side"] == side and not (ph and l in tl_open)}
        sold_all = [float(l["strike"]) for l in op if l["dir"] == "S" and l["side"] == side and l.get("kind") not in ("ins", "wing") and not (ph and l in tl_open)]
        far = max(sold_all) if ce else min(sold_all)
        same = sorted([x for x in ch if x["typ"] == side and not NL.is_full(x, S.get("full", []))], key=lambda x: x["strike"] if ce else -x["strike"])
        cand = [x for x in same if ((x["strike"] >= tg - 1e-9 and x["strike"] > far) if ce else (x["strike"] <= tg + 1e-9 and x["strike"] < far)) and float(x["strike"]) not in held][:3]
        o, why = None, "no %s strike listed beyond %.0f" % (name, tg)
        for x in cand:
            if float(x.get("bid") or 0) < NL.MIN_BID:
                why = "%s %d bids %.1f, under %.0f USD" % (name, x["strike"], float(x.get("bid") or 0), NL.MIN_BID); continue
            w66 = S66.closed(bot, x["sym"])
            if w66:
                why = "%s %d %s" % (name, x["strike"], w66); continue
            good, w = S56.ok(bot, spot, x, q * C, "tleg")
            if not good:
                why = w; continue
            o = x; break
        if o is None:
            _tell(bot, d, "w", "trend leg not sold yet", "BTC %.0f is at the sold %s %d. %s. Looking again every %d minutes while BTC stays there." % (spot, name, K0, why, int(float(c["retry_s"]) / 60)))
            continue
        qcap, dtxt = q, ""
        if c.get("dyn"):                                     # stage 70: only as much as recovers the open loss of this side, at most the limit
            try:
                loss = (open_loss(bot, ch, op, src, True) if c.get("tail_in_loss") else open_loss(bot, ch, op, src)); ha = hedge_ask(bot, spot, o, q)
            except Exception as e:
                loss, ha = None, None; bot.log("s70 quantity check failed: %s" % e)
            if loss is not None and ha is not None:
                net = float(o.get("bid") or 0) - ha
                if ph:
                    bank = 0.0
                    for l in tl_open:
                        bank += float(l["entry"]) * l["qty"] - sum(float(w["entry"]) * w["qty"] for w in op if w.get("kind") == "wing" and w.get("cover") == l["id"])
                    if c.get("phase_depth"):                  # never aim at more than the deepest point of the valley (loss at the hedge strike)
                        depth = 0.0
                        for l in src:
                            ws = [w for w in op if w.get("kind") == "wing" and w.get("cover") == l["id"]]
                            if not ws or sum(w["qty"] for w in ws) < l["qty"] - 1e-9:
                                depth = float("inf"); break
                            depth += max(abs(float(w["strike"]) - float(l["strike"])) for w in ws) * l["qty"] - float(l["entry"]) * l["qty"] + sum(float(w["entry"]) * w["qty"] for w in ws)
                        loss = min(loss, depth)
                    loss -= bank
                    if loss <= max(0.0, float(c.get("phase_step", 0.2)) * bank) or net <= 0:
                        continue                             # nothing (more) to recover now: keep watching
                if loss <= 0:
                    d.update(done=True, why="no open loss on the %s side to recover (%.2f USD)" % (name, loss)); bot.notify("%s trend leg not needed" % bot.lab, d["why"]); bot.save(); changed = True
                    continue
                if net > 0:
                    q = max(1, min(qcap, int(math.ceil(loss / net / C - 1e-9))))
                dtxt = " Open loss of the side %.2f USD, net premium %.1f USD: %d contracts would recover it, limit %d." % (loss, net, int(math.ceil(loss / net / C - 1e-9)) if net > 0 else 0, qcap)
        room, rtxt = limit_room(bot)                         # stage 70: never more than the size limits leave (all of them are multiples of the base)
        if room is not None and room < q:
            if room < 1:
                d.update(done=True, why="size limits leave no room for a trend leg: %s" % rtxt); bot.notify("%s trend leg not sold" % bot.lab, d["why"]); bot.save(); changed = True
                continue
            dtxt += " Size limits leave room for %d contracts only (%s)." % (room, rtxt); q = room
        try:
            guard.check_order(o["sym"], "sell", round(q * C, 3), False, bot.cl.positions())
        except guard.LimitBreach as e:
            d.update(done=True, why="size limit: %s" % e); bot.notify("%s trend leg not sold" % bot.lab, d["why"]); continue
        id0 = S["next_id"]
        bot.further = lambda *a, **k: []                     # this strike only: farther strikes may be our own hedges
        try:
            S67.staged(bot, now, spot, "tleg", "tleg", side, o, round(q * C, 3), "trend leg: BTC %.0f at the sold %s %d" % (spot, name, K0), late=True)
        finally:
            bot.__dict__.pop("further", None)
        got = sum(int(round(l["qty"] / C)) for l in S["legs"] if l["id"] >= id0 and l["dir"] == "S" and l.get("set") == "tleg")
        if got:
            d.update(done=True, sold=round(got * C + float(d.get("sold") or 0), 3), sym=o["sym"], spot=round(spot, 1), n=int(d.get("n") or 0) + 1)
            bot.notify("%s TREND LEG sold %s %d contracts" % (bot.lab, o["sym"], got),
                       "BTC %.0f, sold %s %d was touched, %.1f hours left. %d of %d contracts wanted; strike %.1f %% from BTC; sold only with its own hedge.%s%s" % (
                           spot, name, K0, left / 3600.0, got, q, abs(o["strike"] / spot - 1) * 100, (" Slowdown: %s." % d.get("slow")) if d.get("slow") else "", dtxt))
        bot.save()
    return changed
