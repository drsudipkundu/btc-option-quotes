"""Third strangle for the LIVE night bot - stage 31 (9-Dec-2026, Sudip's decisions 8-Dec 22:15-22:21).

Sequence of a night: 1st = the normal 23:30 sale; a sold strike is touched -> 2nd = the touch strangle (nighttouch.py).
THIS MODULE: when BTC then touches the OUTER sold strike of the touch strangle (the one on the side BTC is moving to),
at least 2 h before expiry, once per night:
  sell ONE more option on the MOVING side only, 1.5 x the expected move away from BTC at that moment,
  protected by a far option ~3 % beyond; size = the touch strangle's quantity x size_mult (1.0 = same).
  The other side is never sold (fresh-engine test 8-Dec: the other side loses on reversals; moving side protected gained on 10/10).
Order rules = the bot's existing smart, chain-aware, hedge-first rules (oppfirst.py helpers):
  look at the order book first; sale strike + protection chosen as one pair; protection is bought BEFORE the sale and only for
  what the book can take; only the protected quantity is sold; protection whose sale failed is kept for the next 5-min try and
  handed back to the normal sell-back when the window ends; smart seller / smart hedge buyer / price limits / size limits /
  night caps / brakes / exchange stop / kill switch all apply as to every other leg.
SWITCH  state/night_l3.json  {"mode": "off" | "on" | "auto"}   (installed "off")
  auto = fires at the touch only for the quantity the free money in the account covers at that moment (9-Dec-2026, Sudip:
  no money parked in advance; the touch strangle firing is the early warning for the sweep bots). on = no money check.
Backtest: Drive strangle/fresh_engine_v7_2026-12-07/l3_third_strangle_test_2026-12-08.zip (10 nights in 6.9 years).
"""
import os, json, math, time

HOME = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
CFG_F = os.path.join(HOME, "state", "night_l3.json")
C = 0.001
DEF = dict(mode="off", size_mult=1.0, k=1.5, wing=0.03, min_left_s=7200, min_d=0.003, retry_s=300, money_safety=1.1)


def lcfg():
    v = dict(DEF)
    try:
        v.update(json.load(open(CFG_F)))
    except Exception:
        pass
    return v


def active(cfg=None):
    """(active?, why).  on = always fires at the touch; auto (9-Dec-2026, Sudip) = fires at the touch only for the quantity the
    free money in the account covers at that moment (nothing reserved in advance; see _money_fit)"""
    m = str((cfg or lcfg()).get("mode", "off")).lower()
    if m == "on":
        return True, "on"
    if m == "auto":
        return True, "auto"
    return False, "off"


def _money_fit(self, cfg, spot, ref, sell_n):
    """auto mode: how many lots the free money covers. Money per lot = the full gap between the sold strike and its protection
    (the most one protected lot can lose) + the protection's price (taken as no more than the sale price), x money_safety.
    Returns (lots, available USD or None, USD per lot)."""
    per = (float(cfg["wing"]) * spot * 1.15 + float(ref)) * C * float(cfg.get("money_safety", 1.1))
    av = None
    try:
        av = self._avail()
    except Exception:
        av = None
    if av is None:
        return 0, None, per
    return min(int(sell_n), int(max(0.0, av) / per + 1e-9)), av, per


def floor_c(q):
    return int(max(0.0, q) / C + 1e-9) * C


def _wings(self, nt):
    return [l for l in self.S["legs"] if l.get("kind") == "wing" and l.get("l3") == nt and not l.get("closed")]


def _sold(self, nt):
    return [l for l in self.S["legs"] if l.get("l3") == nt and l["dir"] == "S"]


def _spare(self, nt):
    return round(sum(w["qty"] for w in _wings(self, nt)) - sum(l["qty"] for l in _sold(self, nt) if not l.get("closed")), 3)


def _hold(self, nt, until_ts):
    """protection not yet sold against waits for the next try (the normal sell-back skips a far option until rel_try + 5 min);
    until_ts None -> hand everything back"""
    every = float(self.cfg.get("wing_sell_every_s", 300))
    sp = _spare(self, nt)
    acc = 0.0
    for w in sorted(_wings(self, nt), key=lambda x: -x["id"]):
        if until_ts is not None and acc < sp - 1e-9:
            w["rel_try"] = until_ts - every
            w["l3_hold"] = True
            acc += w["qty"]
        elif w.get("l3_hold"):
            w["rel_try"] = 0
            w.pop("l3_hold", None)


def _repoint(self, nt):
    sold = [l for l in _sold(self, nt) if not l.get("closed")]
    if sold:
        for w in _wings(self, nt):
            w["cover"] = sold[0]["id"]


def outer_leg(S, nt):
    """the touch strangle's sold option on the side BTC is moving to (the side of the strike that was touched), if still open"""
    T = S.get("touch") or {}
    tr = T.get("trig")
    if T.get("night") != nt or not tr:
        return None, None
    side = tr["side"]
    for l in S["legs"]:
        if l.get("set") == "touch" and l.get("kind") == "touch" and l.get("dir") == "S" and l["side"] == side and not l.get("closed"):
            return l, tr
    return None, tr


def tick(self, now, spot, ch, ind, guard=None, is_full=None, min_bid=10.0):
    """called every tick from nighttouch.tick. Returns True if state changed."""
    import oppfirst as OF
    import nighttouch as NT
    cfg = lcfg()
    S = self.S
    nt = S.get("night")
    if not nt or not S.get("exp") or not ind:
        return False
    L = S.get("l3")
    if not L or L.get("night") != nt:
        L = None
    if L and L.get("done"):
        return False
    left = S["exp"] - now.timestamp()
    in_time = left >= float(cfg["min_left_s"])
    if L and L.get("trig") and (not in_time or S.get("finished")):
        L["done"] = True
        _hold(self, nt, None)
        if L.get("sold", 0) < L["q"] - 1e-9 and not L.get("told_end"):
            L["told_end"] = True
            self.notify("%s third strangle: %.3f of %.3f BTC sold" % (self.lab, L.get("sold", 0.0), L["q"]),
                        "window over (2 h before expiry); any protection left is handed to the normal sell-back")
        self.save()
        return True
    ok, why = active(cfg)
    if not ok or not in_time or S.get("halt") or not self.cfg.get("armed"):
        return False
    leg, tr = outer_leg(S, nt)
    if L is None:
        if leg is None:
            return False
        if not ((leg["side"] == "PE" and spot <= leg["strike"]) or (leg["side"] == "CE" and spot >= leg["strike"])):
            return False
        q = floor_c(float(tr.get("q") or 0) * float(cfg["size_mult"]))
        L = S["l3"] = dict(night=nt, trig=dict(sym=leg["sym"], strike=leg["strike"], side=leg["side"], spot=round(spot, 1), t=now.isoformat()),
                           q=q, sold=0.0, done=False, told=[], tries=0, next=0)
        self.notify("%s third strangle armed (%s)" % (self.lab, why),
                    "%s (outer strike of the touch strangle) touched at BTC %.0f; selling one more %s, %.3f BTC, protection first" % (
                        leg["sym"], spot, "put" if leg["side"] == "PE" else "call", q))
        self.save()
    if time.time() < L.get("next", 0):
        return False
    L["tries"] += 1
    L["next"] = time.time() + float(cfg["retry_s"])
    sd = L["trig"]["side"]
    nm = "put" if sd == "PE" else "call"
    q_left = floor_c(L["q"] - L["sold"])
    hv = float(ind.get("hv14") or 0)
    if q_left < C - 1e-9 or hv <= 0:
        L["done"] = True
        _hold(self, nt, None)
        self.save()
        return True

    def tell(key, msg):
        if key not in L["told"]:
            L["told"].append(key)
            self.notify("%s third strangle waiting" % self.lab, msg)

    sig = hv * math.sqrt(max(left, 3600) / 86400.0 / 365.0)
    d = max(float(cfg["min_d"]), float(cfg["k"]) * sig)
    chx = [o for o in ch if o.get("exp") == S["exp"]]
    # never sell a strike we hold as protection (the exchange would net the two and the protection would be gone)
    held = set(l["sym"] for l in S["legs"] if l["dir"] == "B" and not l.get("closed"))
    tgt = spot * (1 + d) if sd == "CE" else spot * (1 - d)
    fl = (lambda x, full: False) if is_full is None else is_full
    cand = sorted([x for x in chx if x["typ"] == sd and (x["strike"] >= tgt - 1e-9 if sd == "CE" else x["strike"] <= tgt + 1e-9)
                   and x["sym"] not in held and not fl(x, S.get("full", [])) and float(x.get("bid") or 0) >= min_bid],
                  key=lambda x: x["strike"] if sd == "CE" else -x["strike"])[:3]
    o = cand[0] if cand else None
    if o is None:
        tell("strike", "%s: no sellable strike %.1f %% away (bid >= %.0f) yet - trying every %d min" % (nm, d * 100, min_bid, int(cfg["retry_s"]) // 60))
        self.save()
        return True
    saved_w, saved_f = self.cfg.get("wing"), self.cfg.get("further")
    self.cfg["wing"] = float(cfg["wing"])
    self.cfg["further"] = 0
    first = None
    try:
        # chain-aware pair: books first, sale strike + protection together
        have_n = int(max(0.0, _spare(self, nt)) / C + 1e-9)
        c, new_n, sell_n, ref, why_not = None, 0, 0, 0.0, ""
        whys = []
        for o in cand:                                   # one strike at a time (no automatic 'further' strikes: they could be held ones)
            try:
                c, new_n, sell_n, ref, w1 = OF._pair(self, spot, o, int(round(q_left / C)), have_n, dict(side=sd, kind="l3"))
            except Exception as e:
                self.log("third strangle pair check failed (%s) - no order this try" % e)
                c, new_n, sell_n, ref, w1 = None, 0, 0, 0.0, "book check failed"
            if c is not None:
                break
            whys.append(w1)
        why_not = "; ".join(x for x in whys if x)
        if c is None:
            tell("pair", "%s: books checked before buying: %s. Nothing bought; trying every %d min until 2 h before expiry" % (
                nm, (why_not or "no pair fits")[:300], int(cfg["retry_s"]) // 60))
            _hold(self, nt, time.time() + max(0.0, left - float(cfg["min_left_s"])))
            self.save()
            return True
        if why == "auto":                                # money check: only what the free money covers now
            fit_n, av, per = _money_fit(self, cfg, spot, ref, sell_n)
            if fit_n < sell_n:
                L["money_short"] = True
                if fit_n < 1:
                    tell("money", "%s: free money %s USD does not cover even one lot (about %.2f USD per 0.001 BTC). Nothing bought; trying every %d min" % (
                        nm, "cannot be read," if av is None else "%.2f" % av, per, int(cfg["retry_s"]) // 60))
                    _hold(self, nt, time.time() + max(0.0, left - float(cfg["min_left_s"])))
                    self.save()
                    return True
                tell("money_part", "%s: free money %.2f USD covers %.3f of %.3f BTC now (about %.2f USD per 0.001 BTC); selling that much, rest retried every %d min" % (
                    nm, av, fit_n * C, sell_n * C, per, int(cfg["retry_s"]) // 60))
                sell_n = fit_n
                new_n = max(0, min(new_n, sell_n - have_n))
        if guard is not None:
            try:
                pos = self.cl.positions()
                qq = sell_n * C
                guard.check_order(c["sym"], "sell", qq, False, pos)
                lim = guard.limits()
                if guard.open_btc(pos) + qq + new_n * C > lim["max_open_btc"] + 1e-9:
                    raise guard.LimitBreach("open %.3f + %.3f BTC is above the %.3f BTC total limit" % (guard.open_btc(pos), qq + new_n * C, lim["max_open_btc"]))
                self._night_cap("sell", sell_n)
                if new_n:
                    self._night_cap("buy", new_n)
            except Exception as e:
                tell("limit", "%s: size limit (%s) - trying every %d min" % (nm, e, int(cfg["retry_s"]) // 60))
                self.save()
                return True
        # 1. protection first
        if new_n >= 1:
            pid = S["next_id"]
            S["next_id"] += 1
            pseudo = dict(id=pid, side=sd, sym=c["sym"], strike=c["strike"], qty=round(new_n * C, 3), entry=ref, dir="S", kind="l3")
            n0 = len(S["legs"])
            real_notify = self.notify
            self.notify = lambda a, b="": None if "HEDGE NOT COMPLETE" in a else real_notify(a, b)
            try:
                self._buy_wings(now, spot, [pseudo])
            except Exception as e:
                self.log("third strangle protection buy failed: %s" % e)
            finally:
                self.notify = real_notify
            for l in S["legs"][n0:]:
                if l.get("kind") == "wing" and l.get("cover") == pid:
                    l["l3"] = nt
        # 2. sell only what is protected
        q = floor_c(min(q_left, sell_n * C, max(0.0, _spare(self, nt))))
        if q >= C - 1e-9:
            id0 = S["next_id"]
            note = "third strangle %s: %s touched at %.0f; now BTC %.0f, %.1f %% = %.1f x expected move (HV14 %.2f, %.1f h left); protected before the sale" % (
                nm, L["trig"]["sym"], L["trig"]["spot"], spot, d * 100, float(cfg["k"]), hv, left / 3600.0)
            self._buy_wings = lambda *a, **k: None
            try:
                first = self._open(now, spot, "l3", "l3", sd, c, round(q, 3), "S", note)
            finally:
                try:
                    del self._buy_wings
                except AttributeError:
                    pass
            got = 0.0
            for l in S["legs"]:
                if l["id"] >= id0 and l["dir"] == "S" and l.get("set") == "l3":
                    l["l3"] = nt
                    got += l["qty"]
            L["sold"] = round(L["sold"] + got, 3)
            _repoint(self, nt)
    finally:
        self.cfg["wing"] = saved_w
        self.cfg["further"] = saved_f
    if L["sold"] >= L["q"] - 1e-9:
        L["done"] = True
        _hold(self, nt, None)
        self.notify("%s third strangle %s sold" % (self.lab, nm), "%.3f BTC, protection %.3f BTC bought first (try %d)" % (
            L["sold"], round(sum(w["qty"] for w in _wings(self, nt)), 3), L["tries"]))
    else:
        _hold(self, nt, time.time() + max(0.0, left - float(cfg["min_left_s"])))
        tell("rest", "%s: sold %.3f of %.3f BTC so far; the rest when the book and protection allow (every %d min, until 2 h before expiry)" % (
            nm, L["sold"], L["q"], int(cfg["retry_s"]) // 60))
    self.save()
    return True
