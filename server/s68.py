"""STAGE 68 (31-Dec-2026, Sudip 14:32 "Paper plus half size live"): TREND LEG at the touch, HALF size.
When BTC is at or beyond a strike sold by tonight's night sale (main leg or opposite leg), the bot sells ONE more option on that side:
 - strike: `k` (1.5) x the expected move for the time left beyond BTC (about 13 % chance of being touched by the bell-curve formula), first of the
   next 3 listed strikes; always farther than everything sold on that side, never a strike we hold as protection, bid 10 USD or more;
 - quantity: `f` (0.5) x the open quantity of the touched side's night sale;
 - sold the stage 67 way: only with its own hedge on offer (50 % limit, MIX distance), part by part, hedge bought at once after every sale;
 - tried every `retry_s` (5 min) while BTC is still at or beyond the sold strike; once per side per night; not in the last `min_left_s` (20 min).
Nothing is sold in a halt, pause, loss-brake block, after a /cut, after emergency protection was bought on that side, or while an earlier sale on
that side is not fully hedged. Size limits (guard) apply.
Test 31-Dec (Rs per 0.01 BTC a year, now -> half size): real 2,152 -> 2,092, Deribit 5,628 -> 5,174 (worst night -1,148 -> -1,561), model 7,522 -> 7,391;
recorded Delta quotes Oct-Dec 2026: 3 sales, 3 wins. Sudip's decision: live at half size, paper copy at full size beside it.
Switch (read every time, no restart): state/night_tleg.json {"on": true, "k": 1.5, "f": 0.5}; "on": false or no file = stage 67 exactly."""
import os, json, time, math
C = 0.001
HOME = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
CF = os.path.join(HOME, "state", "night_tleg.json")
DEF = dict(on=False, k=1.5, f=0.5, min_left_s=1200, retry_s=300, procs=["nightlive.py"])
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
        if d.get("done"):
            continue
        ce = side == "CE"
        src = [l for l in op if l["dir"] == "S" and l["side"] == side and l.get("kind") in SRC]
        if not src:
            continue
        K0 = min(l["strike"] for l in src) if ce else max(l["strike"] for l in src)
        if not ((spot >= K0) if ce else (spot <= K0)):
            continue                                         # only while BTC is at or beyond the sold strike
        name = "call" if ce else "put"
        if any(l.get("kind") == "ins" and l["side"] == side for l in op):
            d.update(done=True, why="emergency protection was bought on this side"); bot.save(); changed = True
            continue
        if not d.get("arm"):
            d.update(arm=now.isoformat(), K0=K0); changed = True
        if time.time() < d.get("next", 0):
            continue
        d["next"] = time.time() + float(c["retry_s"]); d["tries"] = d.get("tries", 0) + 1; changed = True
        q = int(float(c["f"]) * sum(int(round(l["qty"] / C)) for l in src) + 1e-9)
        if q < 1:
            d.update(done=True, why="half size is below 0.001 BTC"); continue
        if not NV7._hedged(bot, dict(side=side)):
            _tell(bot, d, "hw", "trend leg waits", "BTC %.0f is at the sold %s %d, but an earlier sale on this side is not fully hedged yet: no trend leg until it is" % (spot, name, K0))
            continue
        tg = spot * math.exp((1 if ce else -1) * float(c["k"]) * hv * math.sqrt(left / 31536000.0))
        held = {float(l["strike"]) for l in op if l["side"] == side}
        sold_all = [float(l["strike"]) for l in op if l["dir"] == "S" and l["side"] == side and l.get("kind") not in ("ins", "wing")]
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
            d.update(done=True, sold=round(got * C, 3), sym=o["sym"], spot=round(spot, 1))
            bot.notify("%s TREND LEG sold %s %d contracts" % (bot.lab, o["sym"], got),
                       "BTC %.0f reached the sold %s %d with %.1f hours left. Half size: %d of %d contracts wanted; strike %.1f %% from BTC; sold only with its own hedge." % (
                           spot, name, K0, left / 3600.0, got, q, abs(o["strike"] / spot - 1) * 100))
        bot.save()
    return changed
