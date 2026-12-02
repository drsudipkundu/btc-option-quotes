"""v7 night sell (2-Dec-2026): split entry + 1% shift on the 23:30 sale, for the LIVE night bot (nightlive.py).
Sudip's decisions 1-Dec / 2-Dec (see project notes START-BUILD-v7 and INSTALL-PLAN + addendum):
 - MOVED 3x NIGHTS (trend leg, plan key 'trend', kind 'main', moved pick 'm'): sell HALF of the night quantity at 23:30; then 4 equal parts,
   each after a 1.5% ADVERSE move from the BTC price at the previous sale, each at a NEW strike picked by the SAME far-strike rule
   (nightlogic.make_picks far=True, the 1-Dec 0.125 x HV14 step-in) from the then-price, each with its own hedge (existing _buy_wings);
   the leftover is sold at 02:30 IST. Size is fixed by the 23:30 flag for the whole night (no re-flag).
 - A later part is sold ONLY when every earlier sale's hedges are bought (same safety rule as the old top-up). The split REPLACES the old top-up.
 - 23:30 sale, BOTH legs (trend and the opposite 1x leg), all nights: 1% of BTC farther than the normal/far strike (first listed strike at or
   beyond the target) when it has bid >= MIN_BID and is not OI-full (and - when the trend leg is sized up x1.5 - a far option exists beyond it).
   ALL-OR-NOTHING per night: if any leg sold that night cannot be shifted, no leg is shifted. Later split parts are not shifted.
 - Unchanged: 30% cap, brakes, hedge rules, crash guard, other nights' logic.
Settings: state/night_v7.json  (master switch 'on': false = the old behaviour: no shift, no split, old top-up).
Nothing here places an order by itself: the sale goes through LiveNight._open (smart seller, guard limits, night cap) exactly as before.
"""
import os, json, time, math, datetime as dt

HOME = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
CFG_F = os.path.join(HOME, "state", "night_v7.json")
C = 0.001
DEF = dict(on=True, split=True, first=0.5, steps=4, trigger=0.015, leftover_hm=230, giveup_hm=600, retry_s=300, max_tries=3,
           shift=True, shift_pct=0.01, shift_scope="trend")


def v7cfg():
    v = dict(DEF)
    try:
        v.update(json.load(open(CFG_F)))
    except Exception:
        pass
    return v


def floor_c(q):
    """down to whole contracts (0.001 BTC)"""
    return int(max(0.0, q) / C + 1e-9) * C


def adverse(side, ref_spot, spot, trigger):
    """True when BTC moved against the sold side by >= trigger from ref_spot (put side: fell; call side: rose)"""
    if not ref_spot or ref_spot <= 0:
        return False
    mv = (spot / ref_spot - 1.0)
    return (-mv if side == "PE" else mv) >= trigger - 1e-12


def shift_pick(ch, side, o0, spot, pct, full, min_bid, need_hedge=None):
    """the strike pct x spot farther than o0 (nearest listed strike at or beyond that target), if it has a usable bid.
    need_hedge: optional callable(o) -> bool that the shifted option must pass. Returns (option, note)."""
    put = side == "PE"
    tgt = o0["strike"] - pct * spot if put else o0["strike"] + pct * spot
    cand = [o for o in ch if o["typ"] == side and not _full(o, full) and ((o["strike"] <= tgt + 1e-9) if put else (o["strike"] >= tgt - 1e-9))]
    if not cand:
        return o0, "no strike beyond %.0f listed: far strike kept" % tgt
    o1 = max(cand, key=lambda o: o["strike"]) if put else min(cand, key=lambda o: o["strike"])
    if o1["bid"] < min_bid:
        return o0, "shift target %d has bid %.1f below %.0f: far strike kept" % (o1["strike"], o1["bid"], min_bid)
    if need_hedge is not None and not need_hedge(o1):
        return o0, "shift target %d has no far option on offer for the size-up: far strike kept" % o1["strike"]
    return o1, "shifted %.0f -> %d (+%.1f %%), bid %.1f" % (o0["strike"], o1["strike"], pct * 100, o1["bid"])


def _full(o, full):
    import nightlogic as NL
    return NL.is_full(o, full)


def night_shift(self, spot, ch, ind, cfg, tag, side, o):
    """decided ONCE per night for every leg that can be sold now: all legs shift, or none. Returns (option to sell, note)."""
    import nightlogic as NL
    S = self.S
    D = S.get("v7_shift")
    if not D or D.get("night") != S.get("night"):
        D = dict(night=S.get("night"), ok=True, legs={}, why="")
        pk = S.get("picks") or {}
        for p in self.plan(ind):
            k = pk.get("%s_%s" % (p["side"].lower(), p["pk"]))
            oo = NL.find(ch, p["side"], k) if k not in (None, 0, 9999999) else None
            if not oo or oo["bid"] < NL.MIN_BID:
                continue                              # this leg is not sold now: it does not count
            need = None
            if p["key"] == "trend" and S.get("rich_night") == S.get("night") and float(S.get("rich_mult", 1.0)) > 1.0:
                need = lambda x: self.hedge_ok(x, spot)   # live size-up rule: a far option must be on offer
            o1, sn = shift_pick(ch, p["side"], oo, spot, float(cfg["shift_pct"]), S.get("full", []), NL.MIN_BID, need)
            if o1["strike"] == oo["strike"]:
                D["ok"], D["why"] = False, "%s leg: %s" % (p["key"], sn)
                break
            D["legs"][p["key"]] = [oo["strike"], o1["strike"]]
        if not D["legs"]:
            D["ok"] = False
        S["v7_shift"] = D
        self.save()
    if not D["ok"]:
        return o, "no shift tonight (all-or-nothing): %s" % (D.get("why") or "nothing to shift")
    pair = D["legs"].get(tag)
    if not pair or abs(pair[0] - o["strike"]) > 1e-6:
        return o, "no shift for this leg (not in tonight's shift decision)"
    o1 = NL.find(ch, side, pair[1])
    if not o1 or o1["bid"] < NL.MIN_BID:
        return o, "shift target %d lost its bid: far strike kept" % pair[1]
    return o1, "shifted %.0f -> %d (+%.1f %% or more), bid %.1f" % (o["strike"], o1["strike"], float(cfg["shift_pct"]) * 100, o1["bid"])


# ------------------------------------------------------------------ the 23:30 sale
def first_sale(self, now, spot, ch, ind, p, o, rq, rnote):
    """called instead of LiveNight._open(...) for each planned leg of the 23:30 window. Returns what _open returns."""
    import nightlogic as NL
    cfg = v7cfg()
    S, tag, side = self.S, p["key"], p["side"]
    note = rnote or ""
    if not cfg.get("on"):
        return self._open(now, spot, tag, p["kind"], side, o, round(rq, 3), "S", note)
    # --- 1% shift on top of the far strike: BOTH legs, all-or-nothing per night (as in the test)
    if cfg.get("shift"):
        o1, sn = night_shift(self, spot, ch, ind, cfg, tag, side, o)
        note = (note + "; " if note else "") + "v7 " + sn
        self.log("%s v7 shift (%s): %s" % (self.lab, tag, sn))
        o = o1
    if tag != "trend":
        return self._open(now, spot, tag, p["kind"], side, o, round(rq, 3), "S", note)
    # --- split on moved 3x nights
    moved_main = p.get("pk") == "m" and p.get("kind") == "main"
    if not (cfg.get("split") and moved_main):
        return self._open(now, spot, tag, p["kind"], side, o, round(rq, 3), "S", note)
    steps = int(cfg["steps"])
    q1 = floor_c(rq * float(cfg["first"]))
    rest = floor_c(rq - q1)
    step_q = floor_c(rest / steps) if steps > 0 else 0.0
    if step_q < C - 1e-9:                      # too small to split: sell it in one go
        return self._open(now, spot, tag, p["kind"], side, o, round(rq, 3), "S", note)
    S["v7"] = dict(night=S.get("night"), tag=tag, side=side, kind=p["kind"], Q=round(rq, 3), q1=round(q1, 3), step_q=round(step_q, 3),
                   steps=steps, done=0, tries=0, sold=0.0, last_spot=spot, left_done=False, dead=False, why="", try_at=0.0, told=[], parts=[])
    self.save()
    self.notify("%s v7 SPLIT tonight (%s side)" % (self.lab, "put" if side == "PE" else "call"),
                "night quantity %.3f BTC: first %.3f now, then %d x %.3f after each %.1f %% adverse move (new strike each time), leftover at %02d:%02d IST. %s" % (
                    rq, q1, steps, step_q, float(cfg["trigger"]) * 100, cfg["leftover_hm"] // 100, cfg["leftover_hm"] % 100, note))
    id0 = S["next_id"]
    leg = self._open(now, spot, tag, p["kind"], side, o, round(q1, 3), "S", note + ("; " if note else "") + "v7 part 0 of split")
    V = S["v7"]
    if leg:
        got = _new_sold(self, V, id0)
        V["sold"] = round(V["sold"] + got, 3)
        V["last_spot"] = spot
        V["parts"].append(dict(i=0, sym=leg["sym"], qty=got, spot=round(spot, 1)))
    else:
        V["dead"], V["why"] = True, "first sale not filled"
    self.save()
    return leg


# ------------------------------------------------------------------ later parts
def _sold_qty(self, V):
    """BTC sold so far tonight by the split (own counter: a later buy-back does not make room for a new sale)"""
    return round(float(V.get("sold") or 0.0), 3)


def _new_sold(self, V, id0):
    """BTC sold by the legs created since leg id id0 (one _open call can fill at several strikes)"""
    return round(sum(l["qty"] for l in self.S["legs"] if l["id"] >= id0 and l["dir"] == "S" and l.get("set") == V["tag"]), 3)


def _hedged(self, V):
    """every sold leg of the trend side is fully covered by its far options (or hedging is off)"""
    if float(self.cfg.get("wing") or 0) <= 0:
        return True
    for l in self.S["legs"]:
        if l["closed"] or l["dir"] != "S" or l["side"] != V["side"] or l.get("kind") in ("ins", "wing"):
            continue
        cov = sum(w["qty"] for w in self.S["legs"] if w.get("kind") == "wing" and w.get("cover") == l["id"] and not w["closed"])
        if cov < l["qty"] - 1e-9:
            return False
    return True


def _cap_room(self):
    """BTC still allowed to sell tonight under state/limits.json max_sold_night_btc (same rule as LiveNight._night_cap)"""
    nt = self.S.get("night")
    q = self.S.get("qcap")
    sold = q["sold"] if q and q.get("night") == nt else 0.0
    try:
        lim = json.load(open(os.path.join(HOME, "state", "limits.json")))
    except Exception:
        lim = {}
    dflt = round(max(0.15, 7 * max(float(self.cfg.get("base", 0.02)), float(self.cfg.get("base_big") or 0))), 3)
    return float(lim.get("max_sold_night_btc", dflt)) - sold


def _once(self, V, key, title, body):
    if key not in V["told"]:
        V["told"].append(key)
        self.notify("%s %s" % (self.lab, title), body)


def v7_tick(self, now, spot, ch):
    """replaces the old top-up (called from LiveNight._topup every tick from 23:30 until 06:00). Returns True if the state changed."""
    import nightlogic as NL
    import guard
    S = self.S
    V = S.get("v7")
    cfg = v7cfg()
    if not cfg.get("on"):
        return False
    if not V or V.get("night") != S.get("night") or V.get("dead"):
        return False
    hm = now.hour * 100 + now.minute
    if not self.open_legs():
        return False
    ind = getattr(self, "_v7_ind", None)
    changed = False

    def kill(why):
        V["dead"], V["why"] = True, why
        self.notify("%s v7 split stopped" % self.lab, why)
        self.save()
        return True

    if any(l.get("kind") == "ins" for l in self.open_legs()):
        return kill("crash guard insurance bought: no more parts tonight")
    if S.get("cut_night") == S.get("night"):
        return kill("a /cut was done tonight: no more parts")
    if not any(l["dir"] == "S" and l["side"] == V["side"] and l.get("kind") not in ("ins", "wing") for l in self.open_legs()):
        return kill("the %s side is already bought back: no more parts tonight" % ("put" if V["side"] == "PE" else "call"))
    sold = _sold_qty(self, V)
    room = round(V["Q"] - sold, 3)
    if room < C - 1e-9:
        V["dead"], V["why"] = True, "all sold"
        self.save()
        return True
    if time.time() < V.get("try_at", 0) or ind is None or ind.get("hv14") is None:
        return False
    side = V["side"]
    leftover_time = (hm < 600 and hm >= cfg["leftover_hm"])
    steps_left = V["done"] < V["steps"]
    due = False
    if steps_left and adverse(side, V["last_spot"], spot, float(cfg["trigger"])):
        due = True
        qty = min(V["step_q"], room)
        label = "part %d of %d" % (V["done"] + 1, V["steps"])
    if leftover_time:
        due, qty, label = True, room, "leftover"
    if not due or qty < C - 1e-9:
        return False
    if not _hedged(self, V):
        _once(self, V, "hedgewait-%s" % label, "v7 %s waits" % label, "earlier sale's hedges are not all bought yet: no new part until they are")
        return False
    cr = _cap_room(self)
    if cr < C - 1e-9:
        return kill("night sold-total limit reached (room %.3f BTC): %.3f of %.3f BTC sold" % (cr, sold, V["Q"]))
    qty = floor_c(min(qty, cr))
    pk = NL.make_picks(spot, ind["hv14"], ch, S.get("full", []), far=True)
    S["picks"] = pk
    strike = pk["pe_m"] if side == "PE" else pk["ce_m"]
    o = NL.find(ch, side, strike) if strike not in (0, 9999999) else None
    why = None
    if o is None:
        why = "no free far-strike pick"
    elif o["bid"] < NL.MIN_BID:
        why = "bid %.1f at %d is below the $%.0f floor" % (o["bid"], strike, NL.MIN_BID)
    if not why:
        try:
            guard.check_order(o["sym"], "sell", qty, False, self.cl.positions())
        except guard.LimitBreach as e:
            return kill("size limit: %s" % e)
    if why:                                    # nothing is ordered; look again in a minute (the leftover at 02:30 tries again anyway)
        V["try_at"] = time.time() + 60
        _once(self, V, "why-%s-%s" % (label, why[:20]), "v7 %s not sold yet" % label, why)
        self.save()
        return True
    note = "v7 %s, spot %.0f (previous sale at %.0f)" % (label, spot, V["last_spot"])
    id0 = S["next_id"]
    leg = self._open(now, spot, V["tag"], V["kind"], side, o, round(qty, 3), "S", note)
    if leg:
        got = _new_sold(self, V, id0)
        V["sold"] = round(V["sold"] + got, 3)
        V["parts"].append(dict(i=len(V["parts"]), sym=leg["sym"], qty=round(got, 3), spot=round(spot, 1)))
        V["tries"] = 0
        V["last_spot"] = spot
        if label == "leftover":
            V["left_done"] = True
        else:
            V["done"] += 1
        self.notify("%s v7 %s sold" % (self.lab, label), "%s: %.3f BTC at spot %.0f; total sold %.3f of %.3f BTC" % (
            leg["sym"], got, spot, _sold_qty(self, V), V["Q"]))
    else:
        V["tries"] += 1
        V["try_at"] = time.time() + float(cfg["retry_s"])
        if V["tries"] >= int(cfg["max_tries"]) and label != "leftover":
            V["done"] += 1; V["tries"] = 0; V["last_spot"] = spot
            self.notify("%s v7 %s given up" % (self.lab, label), "not sold after %d tries; the next part needs a new %.1f %% adverse move" % (
                int(cfg["max_tries"]), float(cfg["trigger"]) * 100))
    self.save()
    return True
