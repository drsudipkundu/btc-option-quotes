"""Opposite leg: HEDGE FIRST, then sell lot by lot (5-Dec-2026, Sudip's decision).
The opposite (1x, kind 'extra') leg of the 23:30 sale is no longer sold first and protected after.
 1. Buy the protection first: the far option 4 % beyond (same _buy_wings smart buy: target strike, then 1 in, 1 out ...,
    polite middle price -> ask -> step up), with the usual ceiling (puts wing_max_put, calls wing_max, x the option's bid now).
 2. Sell only as many contracts of the opposite leg as protection was bought (same smart sell via LiveNight._open).
 3. Whatever is not protected yet: try again every retry_s (5 min) until until_hm (02:30 IST), strike re-picked from the
    then-price by the same far-strike rule (+ v7 shift when tonight's shift was on). After 02:30 the rest is not sold.
The trend leg is unchanged. Settings: state/night_oppfirst.json (on, retry_s, until_hm). on=false -> old behaviour.
CHAIN-AWARE PAIR (8-Dec-2026, Sudip, after the 7-Dec night: protection bought, sale found no bidder, protection sold back):
 a. LOOK BEFORE BUYING: the order book of the sale strike must show a bidder at or above our walk-away price.
 b. PAIR: the sale strike (the pick, then up to cfg.further strikes further out) and its protection (far option within the
    ceiling, on offer in the book) are chosen together; protection is bought only for the quantity the book can take now,
    then that quantity is sold at once.
 c. KEEP: protection bought but not yet sold against is kept for the next 5-min try (not sold back) while it still fits the
    new strike (fit_lo..fit_hi of BTC beyond it); protection that no longer fits is handed back to the normal sell-back.
    At 02:30 (give-up) everything left over goes to the normal sell-back. pair=false / keep=false -> behaviour of 5-Dec.
Backtest: project doc opposite-leg-hedge-first-keep-trying-till-0230-backtest-50pct-best-costs-about-32-per-yr-2026-12-05.
"""
import os, json, time, math

HOME = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
CFG_F = os.path.join(HOME, "state", "night_oppfirst.json")
C = 0.001
DEF = dict(on=True, retry_s=300, until_hm=230, pair=True, keep=True, fit_lo=0.02, fit_hi=0.065)


def ocfg():
    v = dict(DEF)
    try:
        v.update(json.load(open(CFG_F)))
    except Exception:
        pass
    return v


def on():
    return bool(ocfg().get("on"))


def _hm(now):
    return now.hour * 100 + now.minute


def _in_window(now, until_hm):
    hm = _hm(now)
    return hm >= 2330 or hm < until_hm


def _wings(self, V):
    return [l for l in self.S["legs"] if l.get("kind") == "wing" and l.get("oppf") == V["night"] and not l.get("closed")]


def _sold(self, V):
    return [l for l in self.S["legs"] if l.get("oppf") == V["night"] and l["dir"] == "S"]


def _recover(self, V):
    """point every protection bought for the opposite leg at the sold opposite legs (so the normal retry/release logic sees them covered)"""
    sold = _sold(self, V)
    if not sold:
        return
    room = {l["id"]: l["qty"] for l in sold if not l.get("closed")}
    if not room:
        return
    for w in sorted(_wings(self, V), key=lambda x: x["id"]):
        tgt = max(room, key=lambda k: room[k])
        w["cover"] = tgt
        room[tgt] = round(room[tgt] - w["qty"], 3)


def _tick_round(p, tick, up):
    n = p / tick
    return round((math.ceil(n - 1e-9) if up else math.floor(n + 1e-9)) * tick, 8)


def _until_ts(now, until_hm):
    """the next give-up time (until_hm IST) as a timestamp on the machine clock"""
    d = now.replace(hour=until_hm // 100, minute=until_hm % 100, second=0, microsecond=0)
    if now.hour * 100 + now.minute >= until_hm:
        d = d + __import__("datetime").timedelta(days=1)
    return time.time() + (d - now).total_seconds()


def _hold(self, now, V, on_hold):
    """on_hold: protection NOT yet sold against waits for the next try (the normal sell-back skips a far option until its
    rel_try + 5 min; set to the give-up time, so it frees itself even if the bot is restarted). Everything else is handed back."""
    every = float(self.cfg.get("wing_sell_every_s", 300))
    spare_ids = set(w["id"] for w in _spare_wings(self, V)[0]) if on_hold else set()
    for w in _wings(self, V):
        if w["id"] in spare_ids:
            w["rel_try"] = _until_ts(now, int(ocfg()["until_hm"])) - every
            w["oppf_hold"] = True
        elif w.get("oppf_hold"):
            w["rel_try"] = 0
            w.pop("oppf_hold", None)


def _spare_wings(self, V):
    """(protection not yet sold against, newest first; its quantity)"""
    ws = sorted(_wings(self, V), key=lambda x: -x["id"])
    spare = round(sum(w["qty"] for w in ws) - sum(l["qty"] for l in _sold(self, V) if not l.get("closed")), 3)
    out, acc = [], 0.0
    for w in ws:
        if acc >= spare - 1e-9:
            break
        out.append(w)
        acc += w["qty"]
    return out, max(0.0, spare)


def _drop_unfit(self, now, spot, o, V):
    """kept protection that no longer fits the strike picked now is handed back to the normal sell-back"""
    c = ocfg()
    ws, spare = _spare_wings(self, V)
    n = 0
    for w in ws:
        d = (o["strike"] - w["strike"]) / spot if V["side"] == "PE" else (w["strike"] - o["strike"]) / spot
        if not (float(c["fit_lo"]) - 1e-9 <= d <= float(c["fit_hi"]) + 1e-9):
            w["oppf"] = None
            w["rel_try"] = 0
            w.pop("oppf_hold", None)
            V["wing"] = round(V["wing"] - w["qty"], 3)
            n += 1
            self.log("%s opposite leg: kept protection %s is %.1f %% beyond the new strike %s - handed back (sell-back when a bidder appears)" % (
                self.lab, w["sym"], d * 100, o["sym"]))
    return n


def _sell_depth(self, o):
    """(contracts bid for at or above our walk-away price on this strike, the bid now, the walk-away price) from the live book"""
    import nightlogic as NL
    t = self.cl.ticker(o["sym"])
    ref = float(t.get("bid") or 0)
    if ref < NL.MIN_BID:
        return 0, ref, 0.0
    walk = max(NL.MIN_BID, _tick_round(ref * float(self.cfg["walk"]), t.get("tick") or 0.5, True))
    bids, _ = self.book(o["sym"])
    return int(sum(sz for px, sz in bids if px >= walk - 1e-9)), ref, walk


def _hedge_depth(self, spot, pseudo, enough):
    """contracts of protection on offer within the price ceiling for this sale strike (live books of the far candidates)"""
    P = self.cfg
    w = float(P.get("wing") or 0)
    if w <= 0:
        return 0
    top = float(P.get("wing_max_put", 0.3) if pseudo["side"] == "PE" else P["wing_max"]) * pseudo["entry"]
    n = 0
    for hc in self._wing_cands(pseudo, spot, w):
        a0 = float(hc.get("ask") or 0)
        if a0 <= 0 or a0 > top:
            continue
        ask = float(self.cl.ticker(hc["sym"]).get("ask") or 0)
        if ask <= 0 or ask > top:
            continue
        cap = min(ask * float(P["wing_cap"]), top)
        _, asks = self.book(hc["sym"])
        n += int(sum(sz for px, sz in asks if px <= cap + 1e-9))
        if n >= enough:
            break
    return n


def _pair(self, spot, o, left_n, have_n, V):
    """the sale strike and its protection picked together.
    returns (sale option, contracts of NEW protection to buy, contracts to sell, bid now, why-not text)"""
    import nightlogic as NL
    why = []
    for c in [o] + self.further(o, V["side"], int(self.cfg.get("further", 4))):
        if float(c.get("bid") or 0) < NL.MIN_BID:
            why.append("%d bid under %d" % (c["strike"], NL.MIN_BID))
            continue
        depth, ref, walk = _sell_depth(self, c)
        if depth < 1:
            why.append("%d no bidder at %.1f or better" % (c["strike"], walk) if walk else "%d bid under %d" % (c["strike"], NL.MIN_BID))
            continue
        sell_n = min(left_n, depth)
        new_n = max(0, sell_n - have_n)
        if new_n >= 1:
            pseudo = dict(id=-1, side=V["side"], sym=c["sym"], strike=c["strike"], qty=new_n * C, entry=ref, dir="S", kind=V["kind"])
            h = _hedge_depth(self, spot, pseudo, new_n)
            new_n = min(new_n, h)
            if new_n < 1 and have_n < 1:
                why.append("%d no protection on offer within the limit" % c["strike"])
                continue
        return c, new_n, min(sell_n, have_n + new_n), ref, "; ".join(why)
    return None, 0, 0, 0.0, "; ".join(why)


def start(self, now, spot, ch, ind, p, o, rq, note):
    """called by nightv7.first_sale instead of _open for the opposite leg at 23:30"""
    S = self.S
    V = dict(night=S.get("night"), tag=p["key"], kind=p["kind"], side=p["side"], pk=p.get("pk"), Q=round(rq, 3), sold=0.0, wing=0.0,
             tries=0, next=0.0, done=False, told=False, note=note or "", sym=o["sym"])
    S["oppf"] = V
    self.save()
    self.log("%s opposite leg hedge-first: want %.3f BTC of %s" % (self.lab, rq, o["sym"]))
    return attempt(self, now, spot, o)


def _pick(self, spot, ch, ind, V):
    """later tries: the opposite strike from the price now (same far-strike rule; + v7 1 % shift when tonight's shift was on)"""
    import nightlogic as NL
    S = self.S
    try:
        pk = NL.make_picks(spot, ind["hv14"], ch, S.get("full", []), far=True)
        k = pk.get("%s_%s" % (V["side"].lower(), V["pk"]))
        o = NL.find(ch, V["side"], k) if k not in (None, 0, 9999999) else None
        if not o:
            return None
        D = S.get("v7_shift") or {}
        if D.get("night") == S.get("night") and D.get("ok"):
            import nightv7 as NV7
            o1, _ = NV7.shift_pick(ch, V["side"], o, spot, float(NV7.v7cfg().get("shift_pct", 0.01)), S.get("full", []), NL.MIN_BID)
            o = o1
        return o
    except Exception as e:
        self.log("oppfirst pick failed: %s" % e)
        return None


def attempt(self, now, spot, o):
    S, V = self.S, self.S.get("oppf")
    if not V or V.get("done"):
        return None
    import nightlogic as NL
    V["tries"] += 1
    V["next"] = time.time() + float(ocfg()["retry_s"])
    left = round(V["Q"] - V["sold"], 3)
    if left < C - 1e-9:
        V["done"] = True
        self.save()
        return None
    if S.get("halt") or not self.cfg.get("armed"):
        self.save()
        return None
    if not o or float(o.get("bid") or 0) < NL.MIN_BID:
        self.save()
        return None
    cfgo = ocfg()
    if cfgo.get("keep"):
        _drop_unfit(self, now, spot, o, V)
    spare = round(sum(w["qty"] for w in _wings(self, V)) - sum(l["qty"] for l in _sold(self, V) if not l.get("closed")), 3)
    need = round(left - max(0.0, spare), 3)
    first, why_not, entry = None, "", float(o["bid"])
    if cfgo.get("pair"):
        # chain-aware: look at the books first; choose the sale strike and its protection together
        try:
            c, new_n, sell_n, ref, why_not = _pair(self, spot, o, int(round(left / C)), int(max(0.0, spare) / C + 1e-9), V)
        except Exception as e:
            self.log("oppfirst pair check failed (%s) - no order this try" % e)
            c, new_n, sell_n, ref, why_not = None, 0, 0, 0.0, "book check failed"
        if c is None:
            V["why"] = why_not
            if cfgo.get("keep"):
                _hold(self, now, V, True)
            if not V["told"]:
                V["told"] = True
                self.notify("%s OPPOSITE LEG waiting: sold %.3f of %.3f BTC" % (self.lab, V["sold"], V["Q"]),
                            "hedge-first, books checked before buying: %s. Nothing bought. Trying again every %d min until %02d:%02d IST, then the rest is not sold" % (
                                (why_not or "no pair fits")[:300], int(cfgo["retry_s"]) // 60, int(cfgo["until_hm"]) // 100, int(cfgo["until_hm"]) % 100))
            self.save()
            return None
        o, entry = c, ref
        need = round(new_n * C, 3)
        left = round(min(left, sell_n * C), 3)       # tonight's try sells only what the book takes and protection covers
    # 1. protection first (smart buy, the normal ceiling x the option's bid now). A pseudo sold leg tells _buy_wings what to protect.
    if need >= C - 1e-9:
        pid = S["next_id"]
        S["next_id"] += 1
        pseudo = dict(id=pid, side=V["side"], sym=o["sym"], strike=o["strike"], qty=need, entry=entry, dir="S", kind=V["kind"])
        n0 = len(S["legs"])
        real_notify = self.notify
        self.notify = lambda a, b="": None if "HEDGE NOT COMPLETE" in a else real_notify(a, b)
        try:
            self._buy_wings(now, spot, [pseudo])
        except Exception as e:
            self.log("oppfirst protection buy failed: %s" % e)
        finally:
            self.notify = real_notify
        for l in S["legs"][n0:]:
            if l.get("kind") == "wing" and l.get("cover") == pid:
                l["oppf"] = V["night"]
                V["wing"] = round(V["wing"] + l["qty"], 3)
        spare = round(sum(w["qty"] for w in _wings(self, V)) - sum(l["qty"] for l in _sold(self, V) if not l.get("closed")), 3)
    # 2. sell only what is protected (smart sell; no second protection buy inside _open)
    q = round(min(left, max(0.0, spare)), 3)
    q = int(q / C + 1e-9) * C
    if q >= C - 1e-9:
        id0 = S["next_id"]
        self._buy_wings = lambda *a, **k: None
        try:
            first = self._open(now, spot, V["tag"], V["kind"], V["side"], o, round(q, 3), "S",
                               (V["note"] + "; " if V["note"] else "") + "hedge-first: protected before the sale")
        finally:
            try:
                del self._buy_wings
            except AttributeError:
                pass
        got = round(sum(l["qty"] for l in S["legs"] if l["id"] >= id0 and l["dir"] == "S" and l.get("set") == V["tag"]), 3)
        for l in S["legs"]:
            if l["id"] >= id0 and l["dir"] == "S" and l.get("set") == V["tag"]:
                l["oppf"] = V["night"]
        V["sold"] = round(V["sold"] + got, 3)
        _recover(self, V)
    left = round(V["Q"] - V["sold"], 3)
    if left < C - 1e-9:
        V["done"] = True
        _hold(self, now, V, False)
        self.notify("%s OPPOSITE LEG sold %.3f BTC, fully protected first" % (self.lab, V["sold"]),
                    "hedge-first: protection %.3f BTC held, bought before the sale (try %d)" % (
                        round(sum(w["qty"] for w in _wings(self, V)), 3), V["tries"]))
    elif ocfg().get("keep"):
        _hold(self, now, V, True)                    # unsold protection waits for the next try instead of being sold back
    if left >= C - 1e-9 and not V["told"]:
        V["told"] = True
        self.notify("%s OPPOSITE LEG waiting for protection: sold %.3f of %.3f BTC" % (self.lab, V["sold"], V["Q"]),
                    "hedge-first: no far option within the price limit for the rest yet; trying again every %d min until %02d:%02d IST, then the rest is not sold" % (
                        int(ocfg()["retry_s"]) // 60, int(ocfg()["until_hm"]) // 100, int(ocfg()["until_hm"]) % 100))
    self.save()
    return first


def tick(self, now, spot, ch, ind, stopped=False):
    """every loop: later tries until 02:30; then close the book for tonight"""
    S, V = self.S, self.S.get("oppf")
    if not V or V.get("done") or V.get("night") != S.get("night"):
        return False
    c = ocfg()
    if not c.get("on"):
        return False
    if not _in_window(now, int(c["until_hm"])) or S.get("finished"):
        V["done"] = True
        _hold(self, now, V, False)
        if V["sold"] < V["Q"] - 1e-9:
            self.notify("%s OPPOSITE LEG: %.3f of %.3f BTC sold" % (self.lab, V["sold"], V["Q"]),
                        "hedge-first: no protection within the price limit for the rest by %02d:%02d IST, so the rest is not sold tonight" % (
                            int(c["until_hm"]) // 100, int(c["until_hm"]) % 100))
        self.save()
        return True
    if stopped or S.get("halt") or now.timestamp() < S.get("brake_block_until", 0):
        return False
    if time.time() < V.get("next", 0):
        return False
    if S.get("exp"):
        ch = [x for x in ch if x["exp"] == S["exp"]]
    o = _pick(self, spot, ch, ind, V)
    attempt(self, now, spot, o)
    return True
