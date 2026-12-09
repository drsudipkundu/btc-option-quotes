"""Touch strangle for the LIVE night bot (5-Dec-2026, Sudip's decision 18:05 IST: live from tonight, full size).

When BTC touches the strike of ANY option sold tonight (trend leg or the opposite leg), at least 2 h before expiry, once per night:
  sell a CALL and a PUT on the same expiry, each placed 1.5 x the expected move away from BTC
  (expected move = HV14 x sqrt(time left to expiry)), each protected by a far option ~3 % beyond (the normal smart hedge buyer).
  Size = what was sold tonight on the touched leg's set (trend set incl. its size-up / opposite set 1x) x size_mult (1.0 = full).
Rules shared with every other sale: smart seller (polite bid, walk-away), resting 90 % buy-back, smart hedge buyer with the
50 % first-try limit and the 5-minute retries (50 -> 90 %), crash guard, size limits (state/limits.json), night cap, brakes, 17:20 exit.
Each side (call, put) is independent (Sudip 18:23): a side is sold only when ITS far option is on offer within the hedge limit and
it passes the size limits; until then the bot keeps watching (every tick) until 2 h before expiry, telling once per reason.
Each side is sold at most once per night; strikes are worked out from the BTC price at the moment that side is sold.
Backtest: Drive backtest-lab-btc/strangle/both_legs_touch_all_scenarios_2026-12-05 (vol1.5, 3 %: +400/+800 Rs/yr per 0.01, 35 trades).
Settings: state/night_touch.json  {"on": true, "size_mult": 1.0, "k": 1.5, "wing": 0.03, "min_left_s": 7200, "min_d": 0.003}
"""
import os, json, math

HOME = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
CFG_F = os.path.join(HOME, "state", "night_touch.json")
C = 0.001
DEF = dict(on=True, size_mult=1.0, k=1.5, wing=0.03, min_left_s=7200, min_d=0.003)
SOLD_KINDS = ("main", "extra")


def tcfg():
    v = dict(DEF)
    try:
        v.update(json.load(open(CFG_F)))
    except Exception:
        pass
    return v


def floor_c(q):
    return int(max(0.0, q) / C + 1e-9) * C


def touched(legs, spot):
    """first sold leg (tonight's trend/opposite sales) whose strike BTC has reached; legs = list of leg dicts"""
    for l in legs:
        if l.get("dir") != "S" or l.get("kind") not in SOLD_KINDS:
            continue
        if (l["side"] == "PE" and spot <= l["strike"]) or (l["side"] == "CE" and spot >= l["strike"]):
            return l
    return None


def set_qty(legs, leg):
    """BTC sold tonight on the same set and side as the touched leg (closed or not)"""
    return round(sum(l["qty"] for l in legs if l.get("dir") == "S" and l.get("set") == leg.get("set") and l["side"] == leg["side"]
                     and l.get("kind") in SOLD_KINDS), 3)


def pick(ch, typ, tgt, full, is_full, min_bid):
    """first listed strike at or beyond tgt (call: >= tgt, put: <= tgt), not OI-full, with a usable bid"""
    if typ == "CE":
        c = sorted([o for o in ch if o["typ"] == "CE" and o["strike"] >= tgt - 1e-9 and not is_full(o, full)], key=lambda o: o["strike"])
    else:
        c = sorted([o for o in ch if o["typ"] == "PE" and o["strike"] <= tgt + 1e-9 and not is_full(o, full)], key=lambda o: -o["strike"])
    for o in c[:3]:
        if float(o.get("bid") or 0) >= min_bid:
            return o
    return None


def tick(self, now, spot, ch, ind, guard=None, is_full=None, min_bid=10.0):
    """called from LiveNight.step every tick: the touch strangle, then (9-Dec-2026, stage 31) the third strangle (nightl3.py)"""
    a = _tick_touch(self, now, spot, ch, ind, guard=guard, is_full=is_full, min_bid=min_bid)
    b = False
    try:
        import nightl3
        b = nightl3.tick(self, now, spot, ch, ind, guard=guard, is_full=is_full, min_bid=min_bid)
    except Exception as e:
        self.log("third strangle failed: %s" % e)
    return bool(a or b)


def _tick_touch(self, now, spot, ch, ind, guard=None, is_full=None, min_bid=10.0):
    """called from tick() while tonight's sale is open. Returns True if state changed."""
    import time as _t
    cfg = tcfg()
    if not cfg.get("on"):
        return False
    S = self.S
    nt = S.get("night")
    if not nt or not S.get("exp") or not ind:
        return False
    T = S.get("touch")
    if not T or T.get("night") != nt or "CE" not in T:
        T = S["touch"] = dict(night=nt, trig=None, CE=dict(done=False, told=[], tries=0, next=0), PE=dict(done=False, told=[], tries=0, next=0))
    if T["CE"]["done"] and T["PE"]["done"]:
        return False
    if S.get("halt") or not self.cfg.get("armed"):
        return False
    left = S["exp"] - now.timestamp()
    if left < float(cfg["min_left_s"]):
        return False
    tonight = [l for l in S["legs"] if str(l.get("t", ""))[:10] >= str(nt)[:10]] or S["legs"]
    changed = False
    if T["trig"] is None:
        leg = touched(tonight, spot)
        if leg is None:
            return False
        T["trig"] = dict(sym=leg["sym"], strike=leg["strike"], side=leg["side"], set=leg.get("set"), spot=round(spot, 1),
                         t=now.isoformat(), q=floor_c(set_qty(tonight, leg) * float(cfg["size_mult"])))
        self.notify("%s touch strangle armed" % self.lab, "%s touched at BTC %.0f; each side is sold when its far option is on offer (until 2 h before expiry), %.3f BTC each" % (
            leg["sym"], spot, T["trig"]["q"]))
        changed = True
    tr = T["trig"]
    q = float(tr["q"])

    def tell(st, key, msg):
        if key not in st["told"]:
            st["told"].append(key)
            self.notify("%s touch strangle waiting" % self.lab, msg)
            return True
        return False

    hv = float(ind.get("hv14") or 0)
    if q < C - 1e-9 or hv <= 0:
        for sd in ("CE", "PE"):
            T[sd]["done"] = True
        self.notify("%s touch strangle skipped" % self.lab, "size %.3f / HV14 %.2f" % (q, hv))
        self.save()
        return True
    sig = hv * math.sqrt(max(left, 3600) / 86400.0 / 365.0)
    d = max(float(cfg["min_d"]), float(cfg["k"]) * sig)
    chx = [o for o in ch if o.get("exp") == S["exp"]]
    full = S.get("full", [])
    for sd in ("CE", "PE"):
        st = T[sd]
        if st["done"] or _t.time() < st.get("next", 0):
            continue
        o = pick(chx, sd, spot * (1 + d) if sd == "CE" else spot * (1 - d), full, is_full, min_bid)
        nm = "call" if sd == "CE" else "put"
        if o is None:
            changed |= tell(st, "strike", "%s: no sellable strike %.1f %% away (bid >= %.0f) yet - still watching" % (nm, d * 100, min_bid))
            continue
        saved_w = self.cfg.get("wing")
        self.cfg["wing"] = float(cfg["wing"])
        try:
            ok = self.hedge_ok(o, spot)
        finally:
            self.cfg["wing"] = saved_w
        if not ok:
            changed |= tell(st, "hedge", "%s %d: no far option on offer within the hedge limit yet - still watching until 2 h before expiry" % (nm, o["strike"]))
            continue
        if guard is not None:
            try:
                pos = self.cl.positions()
                guard.check_order(o["sym"], "sell", q, False, pos)
                lim = guard.limits()
                if guard.open_btc(pos) + 2 * q > lim["max_open_btc"] + 1e-9:     # sold + its far option
                    raise guard.LimitBreach("open %.3f + %.3f BTC is above the %.3f BTC total limit" % (guard.open_btc(pos), 2 * q, lim["max_open_btc"]))
                n = int(round(q / C))
                self._night_cap("sell", n)
                self._night_cap("buy", n)
            except Exception as e:
                changed |= tell(st, "limit", "%s: size limit (%s) - still watching" % (nm, e))
                continue
        note = "touch strangle %s: %s touched at %.0f; now BTC %.0f, %.1f %% = %.1f x expected move (HV14 %.2f, %.1f h left)" % (
            nm, tr["sym"], tr["spot"], spot, d * 100, float(cfg["k"]), hv, left / 3600.0)
        self.cfg["wing"] = float(cfg["wing"])
        try:
            l = self._open(now, spot, "touch", "touch", sd, o, q, "S", note)
        finally:
            self.cfg["wing"] = saved_w
        changed = True
        if l:
            st["done"] = True
            st["sym"] = o["sym"]
            self.notify("%s touch strangle %s sold" % (self.lab, nm), "%s %.3f BTC; %s" % (o["sym"], q, note))
        else:
            st["tries"] += 1
            st["next"] = _t.time() + 300
            if st["tries"] >= 3:
                st["done"] = True
                self.notify("%s touch strangle %s given up" % (self.lab, nm), "not sold after 3 tries (%s)" % o["sym"])
    if changed:
        self.save()
    return changed
