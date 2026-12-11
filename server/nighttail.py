"""STAGE 43 (11-Dec-2026, Sudip 17:49-18:17): TAIL BUY - one bought option in the run direction, the last layer of the night.

Once per night, while at least 1 h is left to expiry, the bot BUYS one option nearest BTC (same expiry) in the direction BTC is
running (CALL when rising, PUT when falling) when EITHER
  A) BTC passes the farthest protection strike still open on that side (the last protection of whatever layers fired:
     v7, smart touch strangle 1, smart touch strangle 2), or
  B) a smart touch strangle is due but the free money cannot pay for even 0.001 BTC of it (Sudip: "keep my money short logic").
Quantity (mathematical): the loss already locked on that side = for every open sold option of that side
  (gap to its own protection - (its price - the protection's price)) x qty  (no protection: what it is losing now);
  quantity = locked loss / (one expected move for the time left - the option's price, at least 1/4 of the expected move),
  expected move = HV14 x sqrt(time left) x BTC;  COST CAP: price x quantity <= cap (0.5) x tonight's net premium (sold - protections).
  Also capped by the free money (x 0.9), the size limits and the night cap. Held to expiry (the normal 17:20 exit closes it).
Backtest (agreed engine, stage 42 base, Rs/0.01): history 6,241 -> 6,200/yr (13 buys in 6.8 yrs), open loss -2,208 -> -2,311;
synthetic: real-like worst path -340 -> +1,943/yr, crash 5,639 -> 8,159 and drawdown 10,022 -> 6,484, bull -77 -> +304.
Switch: state/night_tail.json {"on": true, "cap": 0.5, "min_left_s": 3600, "trig_a": true, "trig_b": true}. "on": false = off at once.
"""
import os, json, math, time as _t

HOME = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
CFG_F = os.path.join(HOME, "state", "night_tail.json")
C = 0.001
DEF = dict(on=False, cap=0.5, min_left_s=3600, trig_a=True, trig_b=True, money_safety=0.9)


def tcfg():
    v = dict(DEF)
    try:
        v.update(json.load(open(CFG_F)))
    except Exception:
        pass
    return v


def floor_c(q):
    return int(max(0.0, q) / C + 1e-9) * C


def farthest_protection(legs, side):
    """farthest OPEN protection strike on a side, only while a sold option of that side is still open"""
    if not any(l.get("dir") == "S" and l["side"] == side and not l.get("closed") and l.get("kind") != "wing" for l in legs):
        return None
    ws = [float(l["strike"]) for l in legs if l.get("kind") == "wing" and l["side"] == side and not l.get("closed")]
    if not ws:
        return None
    return max(ws) if side == "CE" else min(ws)


def locked_loss(legs, side, ask_of):
    """USD per the legs' quantities: sum over open sold options of that side of (gap to own protection - net premium) x qty"""
    L = 0.0
    for l in legs:
        if l.get("dir") != "S" or l["side"] != side or l.get("closed") or l.get("kind") == "wing":
            continue
        cov = [w for w in legs if w.get("kind") == "wing" and w.get("cover") == l.get("id") and not w.get("closed")]
        if cov:
            w = cov[0]
            L += (abs(float(w["strike"]) - float(l["strike"])) - (float(l["entry"]) - float(w["entry"]))) * float(l["qty"])
        else:
            a = ask_of(l)
            L += max(0.0, (a or 0.0) - float(l["entry"])) * float(l["qty"])
    return L


def net_premium(legs):
    return sum(float(l["entry"]) * float(l["qty"]) for l in legs if l.get("dir") == "S") - \
        sum(float(l["entry"]) * float(l["qty"]) for l in legs if l.get("kind") == "wing")


def want_b(self, side):
    """called by nightsmart when a smart touch strangle is due but money cannot pay for it (trigger B)"""
    try:
        S = self.S
        T = S.get("tail")
        if not T or T.get("night") != S.get("night"):
            T = S["tail"] = dict(night=S.get("night"), done=False, told=[])
        if not T.get("done") and T.get("want") is None:
            T["want"] = side
            self.save()
    except Exception:
        pass


def tick(self, now, spot, ch, ind, guard=None, is_full=None):
    cfg = tcfg()
    if not cfg.get("on"):
        return False
    S = self.S
    nt = S.get("night")
    if not nt or not S.get("exp") or not ind or S.get("halt") or not self.cfg.get("armed"):
        return False
    T = S.get("tail")
    if not T or T.get("night") != nt:
        T = S["tail"] = dict(night=nt, done=False, told=[])
    if T.get("done"):
        return False
    left = S["exp"] - now.timestamp()
    if left < float(cfg["min_left_s"]):
        return False
    legs = S.get("legs", [])
    tonight = [l for l in legs if str(l.get("t", ""))[:10] >= str(nt)[:10]] or legs
    side, why = None, None
    if cfg.get("trig_b") and T.get("want") in ("CE", "PE"):
        side, why = T["want"], "the next smart touch strangle could not be paid for"
    if side is None and cfg.get("trig_a"):
        for sd in ("CE", "PE"):
            kf = farthest_protection(tonight, sd)
            if kf is not None and ((spot >= kf) if sd == "CE" else (spot <= kf)):
                side, why = sd, "BTC %.0f passed the last protection %.0f" % (spot, kf)
                break
    if side is None:
        return False
    T["done"] = True; T["side"] = side; T["why"] = why; T["t"] = now.isoformat()
    chx = [o for o in ch if o.get("exp") == S["exp"] and o["typ"] == side and float(o.get("ask") or 0) > 0]
    if is_full:
        chx = [o for o in chx if not is_full(o, S.get("full", []))]
    if not chx:
        self.notify("%s tail buy skipped" % self.lab, "%s; no %s on offer" % (why, side)); self.save(); return True
    o = min(chx, key=lambda x: abs(float(x["strike"]) - spot))
    ask = float(o["ask"])
    asks = {x["sym"]: float(x.get("ask") or 0) for x in ch}
    L = locked_loss(tonight, side, lambda l: asks.get(l.get("sym")))
    hv = float(ind.get("hv14") or 0)
    em = hv * math.sqrt(max(left, 3600) / 86400.0 / 365.0) * spot
    if L <= 0 or em <= 0:
        T["note"] = "nothing locked (%.2f USD) or no volatility" % L
        self.notify("%s tail buy skipped" % self.lab, "%s; %s" % (why, T["note"])); self.save(); return True
    q = L / max(em - ask, 0.25 * em)
    prem = net_premium(tonight)
    qcap = float(cfg["cap"]) * max(prem, 0.0) / ask
    q = min(q, qcap)
    try:
        av = self._avail()
    except Exception:
        av = None
    if av is not None:
        q = min(q, float(cfg["money_safety"]) * max(av, 0.0) / (ask * 1.2))
    q = floor_c(q)
    T.update(locked=round(L, 2), em=round(em, 1), prem=round(prem, 2), qty=q, sym=o["sym"], ask=ask)
    if q < C - 1e-9:
        self.notify("%s tail buy skipped" % self.lab, "%s; size below 0.001 BTC (locked %.2f USD, cap %.2f x premium %.2f USD, free money %s)" % (
            why, L, float(cfg["cap"]), prem, "?" if av is None else "%.2f" % av)); self.save(); return True
    if guard is not None:
        try:
            n = int(round(q / C))
            self._night_cap("buy", n)
        except Exception as e:
            self.notify("%s tail buy skipped" % self.lab, "%s; size limit: %s" % (why, e)); self.save(); return True
    note = "tail buy %s: %s; locked loss %.2f USD, expected move %.0f, cost cap %.1f x premium %.2f USD" % (o["sym"], why, L, em, float(cfg["cap"]), prem)
    l = self._open(now, spot, "tail", "tail", side, o, q, "B", note)
    self.notify("%s TAIL BUY %s" % (self.lab, "done" if l else "not filled"), "%s %.3f BTC @ about %.1f; %s" % (o["sym"], q, ask, note))
    self.save()
    return True
