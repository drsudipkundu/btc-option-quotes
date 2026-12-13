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
Switch: state/night_tail.json {"on": true, "cap": 0.5, "min_left_s": 3600, "trig_a": true, "trig_b": true, "spd_h": 6}.
  S) STAGE 49/49b (13-Dec-2026): SPEED trigger. 49b DYNAMIC (Sudip 15:17 "Go for dynamic"): "spd_z": 1.5 = buy when BTC reaches a sold
     23:30 strike having moved >= 1.5 x its normal move for the time since the sale (normal = HV14/sqrt(252)/sqrt(24) x sqrt(hours));
     "spd_h": fixed-hours version (stage 49). Either can be on; 0 = off.
  S0) STAGE 49 (13-Dec-2026): SPEED trigger - a sold 23:30 strike (main or opposite) is reached within spd_h hours of the sale
     (0 = off). Catches a fast run early, while the option is cheaper (backtest: return 216 -> 228 %, synthetic better in all regimes). "on": false = off at once.
STAGE 44 (11-Dec-2026, Sudip 19:12 "Built"): PROFIT LOCK + TRAIL on the bought option - once its bid reaches lock (2) x its price,
  the bot keeps the higher of its price and (best bid x (1 - trail 0.3)) and sells it when the bid falls to that floor.
  Optional NIGHT EXIT ("exit_all": "lock" or "trail", default "off"): when the option has locked (or its trail sold) and the whole
  night's running P&L (all legs at market) is above 0, everything is closed. Backtest: history 6,200 -> 6,236/yr with lock+trail;
  night exit at lock 6,444 (3 nights) but slightly worse in most synthetic markets -> installed OFF.
"""
import os, json, math, time as _t, datetime as _dt

HOME = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
CFG_F = os.path.join(HOME, "state", "night_tail.json")
C = 0.001
DEF = dict(on=False, cap=0.5, min_left_s=3600, trig_a=True, trig_b=True, spd_h=0, spd_z=0, money_safety=0.9, lock=2.0, trail=0.3, exit_all="off")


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
        return manage(self, now, spot, ch, cfg, T)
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
    spd_h, spd_z = float(cfg.get("spd_h") or 0), float(cfg.get("spd_z") or 0)
    if side is None and (spd_h > 0 or spd_z > 0):      # 13-Dec-2026 stage 49/49b: SPEED trigger (fixed hours or DYNAMIC)
        main = [l for l in tonight if l.get("dir") == "S" and not l.get("closed") and l.get("kind") in ("main", "extra")]
        if main:
            try:
                t0 = min(_dt.datetime.fromisoformat(str(l["t"])) for l in main)
                hrs = (now - t0).total_seconds() / 3600.0
            except Exception:
                hrs = 1e9
            s0 = float(S.get("sale_spot") or 0) if S.get("sale_spot_n") == nt else 0.0
            hv = float(ind.get("hv14") or 0)
            for sd in ("CE", "PE"):
                ks = [float(l["strike"]) for l in main if l["side"] == sd]
                if not ks:
                    continue
                k = min(ks) if sd == "CE" else max(ks)
                if not ((spot >= k) if sd == "CE" else (spot <= k)):
                    continue
                if spd_h > 0 and hrs <= spd_h:
                    side, why = sd, "fast run: BTC %.0f reached the sold strike %.0f %.1f h after the sale" % (spot, k, hrs)
                    break
                if spd_z > 0 and s0 > 0 and hv > 0 and hrs < 1e8:
                    normal = hv / math.sqrt(252.0) / math.sqrt(24.0) * math.sqrt(max(hrs, 0.25))
                    z = abs(k / s0 - 1.0) / normal
                    if z >= spd_z:
                        side, why = sd, "fast run: BTC %.0f reached the sold strike %.0f in %.1f h = %.1f x its normal move (rule %.1f x)" % (spot, k, hrs, z, spd_z)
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


def night_running(legs, bids, asks):
    """running P&L of tonight's legs in USD: closed legs' booked P&L + open legs at market (sold at ask, bought at bid)"""
    v = 0.0
    for l in legs:
        if l.get("closed"):
            v += float(l.get("pnl") or 0.0)
        else:
            q = float(l["qty"]); e = float(l["entry"])
            if l.get("dir") == "S":
                a = asks.get(l.get("sym"))
                if a is None: return None
                v += (e - a) * q - float(l.get("fee") or 0.0)
            else:
                b = bids.get(l.get("sym"), 0.0)
                v += (b - e) * q - float(l.get("fee") or 0.0)
    return v


def manage(self, now, spot, ch, cfg, T):
    """stage 44: profit lock + trail on the bought option; optional night exit in profit"""
    S = self.S
    legs = S.get("legs", [])
    tl = [l for l in legs if l.get("set") == "tail" and l.get("dir") == "B" and not l.get("closed")]
    if not tl and not T.get("exit_due"):
        return False
    bids = {x["sym"]: float(x.get("bid") or 0) for x in ch}
    asks = {x["sym"]: float(x.get("ask") or 0) for x in ch if float(x.get("ask") or 0) > 0}
    changed = False
    for l in tl:
        b = bids.get(l.get("sym"), 0.0)
        e = float(l["entry"])
        pk = max(float(l.get("pk") or 0.0), b)
        if pk != l.get("pk"):
            l["pk"] = pk; changed = True
        if pk >= float(cfg["lock"]) * e and e > 0:
            if not l.get("locked"):
                l["locked"] = True; changed = True
                self.notify("%s tail option profit LOCKED" % self.lab, "%s worth %.1f (bought %.1f): it will be sold if it falls to %.1f" % (
                    l["sym"], b, e, max(e, pk * (1 - float(cfg["trail"])))))
                if cfg.get("exit_all") == "lock":
                    T["exit_due"] = True
            floor = max(e, pk * (1 - float(cfg["trail"])))
            if b <= floor and b > 0:
                pnl = self._close(now, spot, l, None, "TRAIL")
                changed = True
                if pnl is not None:
                    self.notify("%s tail option sold by the trail" % self.lab, "%s at about %.1f (best %.1f, bought %.1f), P&L %.2f USD" % (l["sym"], b, pk, e, pnl))
                    if cfg.get("exit_all") == "trail":
                        T["exit_due"] = True
    if T.get("exit_due") and not T.get("exited"):
        nt = S.get("night")
        tonight = [l for l in legs if str(l.get("t", ""))[:10] >= str(nt)[:10]] or legs
        run = night_running(tonight, bids, asks)
        if run is not None and run > 0:
            T["exited"] = True; changed = True
            self.notify("%s NIGHT EXIT in profit" % self.lab, "the tail option locked its profit and the whole night is up %.2f USD at market - closing everything" % run)
            try:
                self._close_all(now, spot, ch, "TAILEXIT", "closed in profit after the tail option locked")
            except Exception as e:
                self.log("night exit failed: %s" % e)
    if changed:
        self.save()
    return changed
