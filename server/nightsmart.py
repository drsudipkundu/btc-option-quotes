"""STAGE 40 (11-Dec-2026, Sudip "Built and activate from tonight"): SMART TOUCH STRANGLE 1, back leg first, with a slope pause.

Armed when BTC touches the strike of an option sold tonight (trend leg or opposite leg, kinds "main"/"extra"), at least 2 h
before expiry, once per night. From then on, every 5 minutes, the bot prices a candidate strangle from the live chain:
  call and put each 1.5 x the expected move away from BTC (expected move = HV14 x sqrt(time left), at least 0.3 %),
  each with its own protection 3 % beyond; net premium = call bid + put bid - both protection asks;
  breakevens = put strike - net premium (lower) and call strike + net premium (upper).
The "inner" breakeven is the one on the side BTC came from (lower one when a CALL was touched, upper one when a PUT was touched).
  PHASE 1 (level L1): inner breakeven has reached tonight's breakeven on the touched side
          (average sold strike +/- (average sold price - average protection price)) -> sell the BACK leg
          (the put when a call was touched, the call when a put was touched) with its own 3 % protection.
  PHASE 2 (level L3): inner breakeven has reached tonight's protection strike on the touched side
          -> sell the TREND leg (call when a call was touched) with its own 3 % protection.
  PAUSE (each phase checked on its own): the sale waits until BTC's move is slowing:
          move of the last 15 min (per minute) smaller than the average move since tonight's first sale (per minute),
          both counted in the direction BTC ran. If BTC keeps running, the sale keeps waiting (phase 2 can be deferred).
  Both protections of the candidate must be offered at <= 50 % of their sold option's bid.
Size: full = the BTC still sold on the touched side (open trend/opposite legs) x size (1.0), checked again at each phase.
Selling: the normal live seller (smart sale, then its own protection bought at once by the normal hedge buyer, same ceilings and
5-min retries), money check, size limits and night cap as the touch strangle. After every sale a RECHECK confirms the sold
option and its protection are both in the book; missing protection is reported (the normal retry keeps buying it).
Not before 2 h to expiry ends; once each phase per night. The old touch strangle (night_touch.json) must stay OFF.
Backtest (agreed engine, stage 39 base, Rs per 0.01, Feb-2020..Dec-2026): profit 6,016 -> 6,263/yr, worst night -2,192 -> -1,640,
open loss -2,208 -> -2,208, drawdown 2,880 -> 2,492, return 218 % -> 227 %, fired 10 nights in 6.8 years.
Stage 42 (11-Dec-2026, option B): the trend leg waits trend_gap_min (30) minutes after the back leg was sold before its own check.
Switch: state/night_smart.json {"on": true} (optional "trend_gap_min": 0 = old stage 40 behaviour).  "on": false = off at once (nothing new is sold; sold legs stay as they are).
"""
import os, json, math, time as _t, datetime as _dt

HOME = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
CFG_F = os.path.join(HOME, "state", "night_smart.json")
CFG3_F = os.path.join(HOME, "state", "night_smart3.json")     # stage 41 smart third leg, own switch
C = 0.001
DEF = dict(on=False, size=1.0, k=1.5, wing=0.03, min_left_s=7200, min_d=0.003, pause_min=15, check_s=300, trend_gap_min=30, ovr_atr=None,
           wing_max_frac=0.5, money_check=True, money_safety=1.1, tries=3)
SOLD_KINDS = ("main", "extra")


def scfg():
    v = dict(DEF)
    try:
        v.update(json.load(open(CFG_F)))
    except Exception:
        pass
    return v


def s3cfg():
    v = dict(DEF)
    try:
        v.update(json.load(open(CFG3_F)))
    except Exception:
        pass
    return v


def floor_c(q):
    return int(max(0.0, q) / C + 1e-9) * C


def _ts(x):
    try:
        d = _dt.datetime.fromisoformat(str(x))
        if d.tzinfo is None:
            d = d.replace(tzinfo=_dt.timezone(_dt.timedelta(hours=5, minutes=30)))
        return d.timestamp()
    except Exception:
        return None


def _wing_of(chx, full, is_full, typ, k, spot, w):
    """first listed strike at least w x BTC beyond k (same order as the normal hedge buyer's target) with an ask"""
    if typ == "CE":
        c = sorted([o for o in chx if o["typ"] == "CE" and o["strike"] >= k + w * spot - 1e-9 and not is_full(o, full)], key=lambda o: o["strike"])
    else:
        c = sorted([o for o in chx if o["typ"] == "PE" and o["strike"] <= k - w * spot + 1e-9 and not is_full(o, full)], key=lambda o: -o["strike"])
    for o in c[:3]:
        if float(o.get("ask") or 0) > 0:
            return o
    return None


def _pick(chx, full, is_full, typ, tgt, min_bid):
    if typ == "CE":
        c = sorted([o for o in chx if o["typ"] == "CE" and o["strike"] >= tgt - 1e-9 and not is_full(o, full)], key=lambda o: o["strike"])
    else:
        c = sorted([o for o in chx if o["typ"] == "PE" and o["strike"] <= tgt + 1e-9 and not is_full(o, full)], key=lambda o: -o["strike"])
    for o in c[:3]:
        if float(o.get("bid") or 0) >= min_bid:
            return o
    return None


def levels(legs, side, smart_ids, sold_ok=None, wing_ok=None):
    """the touched side: (sold qty, average strike, breakeven L1, protection strike L3) from OPEN sold legs and their protections.
    Smart touch: tonight's trend/opposite legs and their protections (smart's own excluded).
    Third leg: the smart-touch legs and their own protections (sold_ok / wing_ok given)."""
    sold_ok = sold_ok or (lambda l: l.get("kind") in SOLD_KINDS)
    wing_ok = wing_ok or (lambda l: l.get("id") not in smart_ids)
    sold = [l for l in legs if l.get("dir") == "S" and sold_ok(l) and l["side"] == side and not l.get("closed")]
    if not sold:
        return None
    qs = sum(float(l["qty"]) for l in sold)
    ks = sum(float(l["strike"]) * float(l["qty"]) for l in sold) / qs
    wl = [l for l in legs if l.get("kind") == "wing" and l["side"] == side and not l.get("closed") and wing_ok(l)]
    pv = (sum(float(l["entry"]) * float(l["qty"]) for l in sold) - sum(float(l["entry"]) * float(l["qty"]) for l in wl)) / qs
    be = ks + pv if side == "CE" else ks - pv
    kw = (min(float(l["strike"]) for l in wl) if side == "CE" else max(float(l["strike"]) for l in wl)) if wl else None
    return round(qs, 3), ks, be, kw


def slowing(hist, now_ts, spot, t0, s0, side, pause_min):
    """True when the last pause_min minutes moved slower than the average since the sale, in the direction BTC ran"""
    pm = float(pause_min) * 60
    if t0 is None or s0 is None or now_ts - t0 <= pm:
        return False
    old = [x for x in hist if x[0] <= now_ts - pm]
    if not old:
        return False
    rec = (spot - old[-1][1]) / pm
    avg = (spot - s0) / (now_ts - t0)
    if side == "PE":
        rec, avg = -rec, -avg
    return rec < avg


def tick(self, now, spot, ch, ind, guard=None, is_full=None, min_bid=10.0):
    """called from nighttouch.tick every bot tick while tonight's sale is open: smart touch, then (stage 41) the smart third leg"""
    a = _run(self, now, spot, ch, ind, guard, is_full, min_bid, 1)
    b = False
    try:
        b = _run(self, now, spot, ch, ind, guard, is_full, min_bid, 3)
    except Exception as e:
        self.log("smart touch strangle 2 failed: %s" % e)
    c = False
    try:
        import nighttail                                          # 11-Dec-2026 stage 43: tail buy (state/night_tail.json)
        c = nighttail.tick(self, now, spot, ch, ind, guard=guard, is_full=is_full)
    except Exception as e:
        self.log("tail buy failed: %s" % e)
    return bool(a or b or c)


def _run(self, now, spot, ch, ind, guard, is_full, min_bid, L):
    """L = 1: smart touch (stage 40) on tonight's trend/opposite legs.
    L = 3: SMART TOUCH STRANGLE 2 (stage 41, called "smart third leg" until 11-Dec 17:43): same rules, armed only after the smart touch sold its trend leg (L3), on a touch of a
           smart-touch sold strike; levels from the smart-touch legs and their own protections. Own switch night_smart3.json."""
    cfg = scfg() if L == 1 else s3cfg()
    if not cfg.get("on"):
        return False
    S = self.S
    nt = S.get("night")
    if not nt or not S.get("exp") or not ind:
        return False
    try:
        import nighttouch as NT
        if NT.tcfg().get("on"):                                  # never together with the old touch strangle
            return False
    except Exception:
        pass
    if L == 3:
        try:
            import nightl3
            if str(nightl3.lcfg().get("mode", "off")) != "off":  # never together with the old third leg
                return False
        except Exception:
            pass
        T1 = S.get("smart") or {}
        if T1.get("night") != nt or float((T1.get("sold") or [0, 0])[1]) <= 0:
            return False                                         # only after the smart touch sold its trend leg
        smart_ids = set(T1.get("ids", []))
        sold_ok = lambda l: l.get("set") == "smart" and l.get("kind") == "touch"
        wing_ok = lambda l: l.get("id") in smart_ids
        KEY, LAB = "smart3", "smart touch strangle 2"
    else:
        sold_ok = wing_ok = None
        KEY, LAB = "smart", "smart touch strangle 1"
    is_full = is_full or (lambda o, full: False)
    T = S.get(KEY)
    if not T or T.get("night") != nt:
        T = S[KEY] = dict(night=nt, side=None, phase=0, h=[], told=[], next=0, sold=[0.0, 0.0], tries=[0, 0], ids=[], done=False)
    if T.get("done"):
        return False
    nowts = now.timestamp()
    if not T["h"] or nowts - T["h"][-1][0] >= 60:               # BTC price once a minute, last 2 h kept
        T["h"].append((nowts, round(float(spot), 1)))
        T["h"] = [x for x in T["h"] if x[0] >= nowts - 7200]
    if S.get("halt") or not self.cfg.get("armed"):
        return False
    left = S["exp"] - nowts
    if left < float(cfg["min_left_s"]):
        if T["side"] is not None and not T.get("late_told"):
            T["late_told"] = True
            self.notify(("%s " + LAB + " stopped") % self.lab, "less than 2 h to expiry - nothing more is sold tonight (phase %d reached)" % T["phase"])
            self.save()
        return False
    legs = S.get("legs", [])
    tonight = [l for l in legs if str(l.get("t", ""))[:10] >= str(nt)[:10]] or legs
    changed = False

    def tell(key, msg):
        if key not in T["told"]:
            T["told"].append(key)
            self.notify(("%s " + LAB + " waiting") % self.lab, msg)
            return True
        return False

    if T["side"] is None:
        for l in tonight:
            if l.get("dir") == "S" and (sold_ok(l) if sold_ok else l.get("kind") in SOLD_KINDS) and not l.get("closed") and (
                    (l["side"] == "CE" and spot >= l["strike"]) or (l["side"] == "PE" and spot <= l["strike"])):
                T["side"] = l["side"]
                T["trig"] = dict(sym=l["sym"], strike=l["strike"], spot=round(spot, 1), t=now.isoformat())
                T["next"] = 0
                self.notify(("%s " + LAB + " armed") % self.lab, "%s touched at BTC %.0f; back leg at L1 (breakeven), trend leg at L3 (protection), each after a %d-min slowdown check" % (
                    l["sym"], spot, int(cfg["pause_min"])))
                changed = True
                break
        if T["side"] is None:
            if changed:
                self.save()
            return changed
    if nowts < T.get("next", 0):
        if changed:
            self.save()
        return changed
    T["next"] = nowts + float(cfg["check_s"])
    side = T["side"]
    ph = T["phase"]
    excl = set(T["ids"]) | set((S.get("smart3") or {}).get("ids", []) if L == 1 else [])
    lv = levels(tonight, side, excl, sold_ok, wing_ok)
    if lv is None:
        T["done"] = True
        self.notify(("%s " + LAB + " ended") % self.lab, "tonight's sold option on the touched side is already closed - nothing to cover")
        self.save()
        return True
    qs_side, ks, be, kw = lv
    ref = be if ph == 0 else kw
    if ref is None:
        changed |= tell("noref%d" % ph, "no protection strike found on the touched side - phase %d cannot be measured" % (ph + 1))
        if changed:
            self.save()
        return changed
    hv = float(ind.get("hv14") or 0)
    if hv <= 0:
        return changed
    d = max(float(cfg["min_d"]), float(cfg["k"]) * hv * math.sqrt(max(left, 3600) / 86400.0 / 365.0))
    chx = [o for o in ch if o.get("exp") == S["exp"]]
    full = S.get("full", [])
    oc = _pick(chx, full, is_full, "CE", spot * (1 + d), min_bid)
    op = _pick(chx, full, is_full, "PE", spot * (1 - d), min_bid)
    if oc is None or op is None:
        changed |= tell("strike%d" % ph, "no sellable call/put %.1f %% away (bid >= %.0f) yet - still checking every 5 min" % (d * 100, min_bid))
        if changed:
            self.save()
        return changed
    wc = _wing_of(chx, full, is_full, "CE", oc["strike"], spot, float(cfg["wing"]))
    wp = _wing_of(chx, full, is_full, "PE", op["strike"], spot, float(cfg["wing"]))
    if wc is None or wp is None:
        changed |= tell("wing%d" % ph, "no protection 3 % beyond the candidate strikes on offer yet - still checking")
        if changed:
            self.save()
        return changed
    bc, bp, ac, ap = float(oc["bid"]), float(op["bid"]), float(wc["ask"]), float(wp["ask"])
    prem = bc + bp - ac - ap
    lo_be, up_be = op["strike"] - prem, oc["strike"] + prem
    inner = lo_be if side == "CE" else up_be
    hit = prem > 0 and ((inner >= ref) if side == "CE" else (inner <= ref))
    T["last"] = dict(t=now.isoformat(), spot=round(spot, 1), call=oc["strike"], put=op["strike"], prem=round(prem, 1),
                     inner=round(inner, 1), ref=round(ref, 1), level="L1" if ph == 0 else "L3")
    if not hit:
        return True
    if ph == 1 and T.get("t_back") and float(cfg.get("trend_gap_min") or 0) > 0 and nowts < T["t_back"] + float(cfg["trend_gap_min"]) * 60:
        # 11-Dec-2026 stage 42 (option B): the trend leg waits at least trend_gap_min after the back leg was sold, so one short bounce
        # cannot trigger both legs. Optional ovr_atr: BTC already ran ovr_atr x ATR beyond the back-leg sale price -> no wait.
        ovr = False
        try:
            if cfg.get("ovr_atr") and ind.get("atr") and T.get("s_back"):
                run = (spot - T["s_back"]) if side == "CE" else (T["s_back"] - spot)
                ovr = run >= float(cfg["ovr_atr"]) * float(ind["atr"])
        except Exception:
            ovr = False
        if not ovr:
            changed |= tell("gap%d" % ph, "level L3 reached; the trend leg waits %d min after the back leg (sold %s) before its own slowdown check" % (
                int(cfg["trend_gap_min"]), _dt.datetime.fromtimestamp(T["t_back"], _dt.timezone(_dt.timedelta(hours=5, minutes=30))).strftime("%H:%M")))
            if changed:
                self.save()
            return changed
    if not (ac <= float(cfg["wing_max_frac"]) * bc and ap <= float(cfg["wing_max_frac"]) * bp):
        changed |= tell("dear%d" % ph, "level %s reached but a protection costs more than half its sold option - still checking" % ("L1" if ph == 0 else "L3"))
        if changed:
            self.save()
        return changed
    t0 = None
    for l in tonight:
        if l.get("dir") == "S" and l.get("kind") in SOLD_KINDS:
            x = _ts(l.get("t"))
            if x is not None and (t0 is None or x < t0):
                t0 = x
    s0 = S.get("sale_spot") if S.get("sale_spot_n") == nt else None
    if not slowing(T["h"], nowts, spot, t0, s0, side, cfg["pause_min"]):
        changed |= tell("pause%d" % ph, "level %s reached (breakeven %.0f vs %.0f) - waiting for BTC to slow down (%d-min check)" % (
            "L1" if ph == 0 else "L3", inner, ref, int(cfg["pause_min"])))
        if changed:
            self.save()
        return changed
    # ---- sell this phase's leg
    back = "PE" if side == "CE" else "CE"
    sd = back if ph == 0 else side
    o = op if sd == "PE" else oc
    nm = "put" if sd == "PE" else "call"
    q_all = floor_c(qs_side * float(cfg["size"]))
    qs = floor_c(q_all - float(T["sold"][ph]))
    if qs < C - 1e-9:
        return _next_phase(self, T, ph, "size %.3f" % q_all, LAB)
    saved_w = self.cfg.get("wing")
    self.cfg["wing"] = float(cfg["wing"])
    try:
        ok = self.hedge_ok(o, spot)
    finally:
        self.cfg["wing"] = saved_w
    if not ok:
        changed |= tell("hedge%d" % ph, "%s %d: its protection is not on offer within the hedge limit - still checking" % (nm, o["strike"]))
        if changed:
            self.save()
        return changed
    if cfg.get("money_check", True):
        try:
            import nighttouch as NT
            fit, av, per = NT.money_fit(self, spot, float(o.get("bid") or 0), cfg["wing"], int(round(qs / C)), cfg.get("money_safety", 1.1))
        except Exception as e:
            fit, av, per = 0, None, 0.0
        if fit < 1:
            try:                                                  # stage 43 trigger B: money short for the next smart strangle -> tail buy
                import nighttail
                nighttail.want_b(self, side)
            except Exception:
                pass
            changed |= tell("money%d" % ph, "%s: free money %s does not cover 0.001 BTC (about %.2f USD each) - retried every 5 min" % (
                nm, "cannot be read" if av is None else "%.2f USD" % av, per))
            if changed:
                self.save()
            return changed
        if fit * C < qs - 1e-9:
            tell("moneypart%d" % ph, "%s: free money covers %.3f of %.3f BTC now; selling that, rest retried every 5 min" % (nm, fit * C, qs))
            qs = floor_c(fit * C)
    if guard is not None:
        try:
            pos = self.cl.positions()
            guard.check_order(o["sym"], "sell", qs, False, pos)
            lim = guard.limits()
            if guard.open_btc(pos) + 2 * qs > lim["max_open_btc"] + 1e-9:
                raise guard.LimitBreach("open %.3f + %.3f BTC is above the %.3f BTC total limit" % (guard.open_btc(pos), 2 * qs, lim["max_open_btc"]))
            n = int(round(qs / C))
            self._night_cap("sell", n)
            self._night_cap("buy", n)
        except Exception as e:
            changed |= tell("limit%d" % ph, "%s: size limit (%s) - still checking" % (nm, e))
            if changed:
                self.save()
            return changed
    note = LAB + " phase %d (%s, %s leg): %s touched at %.0f; now BTC %.0f; candidate %d/%d net %.1f, breakeven %.0f reached %s %.0f; slowing (%d-min)" % (
        ph + 1, "L1" if ph == 0 else "L3", "back" if ph == 0 else "trend", T["trig"]["sym"], T["trig"]["spot"], spot,
        oc["strike"], op["strike"], prem, inner, "breakeven" if ph == 0 else "protection", ref, int(cfg["pause_min"]))
    before = set(l.get("id") for l in S.get("legs", []))
    self.cfg["wing"] = float(cfg["wing"])
    try:
        l = self._open(now, spot, KEY, "touch", sd, o, qs, "S", note)
    finally:
        self.cfg["wing"] = saved_w
    new = [x for x in S.get("legs", []) if x.get("id") not in before]
    T["ids"] += [x.get("id") for x in new]
    if l:
        got = float(l.get("qty") or qs)
        T["sold"][ph] = round(float(T["sold"][ph]) + got, 3)
        if ph == 0 and not T.get("t_back"):
            T["t_back"] = nowts; T["s_back"] = round(float(spot), 1)
        # RECHECK: the sold option and its protection both in the book
        sold_q = round(sum(float(x["qty"]) for x in new if x.get("dir") == "S"), 3)
        wing_q = round(sum(float(x["qty"]) for x in new if x.get("kind") == "wing" and x.get("side") == sd), 3)
        chk = "all legs in place (sold %.3f, protection %.3f)" % (sold_q, wing_q) if wing_q >= sold_q - 1e-9 else \
            "PROTECTION SHORT: sold %.3f, protection %.3f - the normal hedge retry keeps buying every 5 min" % (sold_q, wing_q)
        T.setdefault("checks", []).append(chk)
        self.notify(("%s " + LAB + " %s sold") % (self.lab, nm), "%s %.3f BTC; %s; %s" % (o["sym"], got, chk, note))
        if T["sold"][ph] >= q_all - 1e-9:
            _next_phase(self, T, ph, None, LAB)
    else:
        T["tries"][ph] += 1
        if T["tries"][ph] >= int(cfg["tries"]):
            self.notify(("%s " + LAB + " %s given up") % (self.lab, nm), "not sold after %d tries (%s)" % (T["tries"][ph], o["sym"]))
            _next_phase(self, T, ph, None, LAB)
    self.save()
    return True


def _next_phase(self, T, ph, why, LAB="smart touch strangle 1"):
    T["phase"] = ph + 1
    if T["phase"] >= 2:
        T["done"] = True
    if why:
        self.notify(("%s " + LAB + " phase %d skipped") % (self.lab, ph + 1), why)
    T["next"] = 0
    self.save()
    return True
