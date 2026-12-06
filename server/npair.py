"""No-profit pair rule (Sudip, 6-Dec-2026, choice "wait till 02:30").
A PAIR = some contracts of a sold option + the far option (protection) bought for them.
A pair is "no profit" when its protection cost as much as or more than the option was sold for (it can never earn at expiry).
 - Until 02:30 IST the pair is kept, unless BTC touches that sold strike: then the pair is exited at once.
 - At 02:30 (or at once if it becomes no-profit after 02:30):
     * if a sold option of the same side is still not fully protected, only the no-profit sold contracts are bought back and their
       protection is handed to that unprotected option (it already paid for it);
     * otherwise the pair is exited: sold contracts bought back, protection sold (if it has a bid).
 - Only the no-profit pairs are touched; good pairs of the same option stay.
 - Later lots are NOT affected: nothing here sets cut_night; v7 counts what it sold with its own counter; the touch strangle sizes
   on everything sold tonight (closed or not).
Settings: state/night_npair.json {"on": true, "until_hm": 230, "every_s": 60}. on=false -> old behaviour (hold the pair).
"""
import os, sys, json, time


def _tr(self):
    for k in type(self).__mro__:
        m = sys.modules.get(k.__module__)
        if m is not None and hasattr(m, 'tick_round'):
            return m.tick_round
    raise RuntimeError('tick_round not found')

HOME = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
CFG_F = os.path.join(HOME, "state", "night_npair.json")
C = 0.001
DEF = dict(on=True, until_hm=230, every_s=60)


def ncfg():
    v = dict(DEF)
    try:
        v.update(json.load(open(CFG_F)))
    except Exception:
        pass
    return v


def _wings_of(self, leg):
    return [w for w in self.S["legs"] if w.get("kind") == "wing" and w.get("cover") == leg["id"] and not w["closed"]]


def bad_wings(self, leg):
    """protection legs of this sold option that cost >= its sale price"""
    return [w for w in _wings_of(self, leg) if float(w["entry"]) >= float(leg["entry"]) - 1e-9]


def _touched(leg, spot):
    return spot >= leg["strike"] if leg["side"] == "CE" else spot <= leg["strike"]


def _unprotected(self, side, skip_id):
    """open sold options of this side (not the one being cut) with less protection than quantity: [(leg, missing BTC)]"""
    out = []
    for l in self.S["legs"]:
        if l["closed"] or l["dir"] != "S" or l["side"] != side or l.get("kind") in ("ins", "wing") or l["id"] == skip_id:
            continue
        cov = sum(w["qty"] for w in _wings_of(self, l))
        if cov < l["qty"] - 1e-9:
            out.append((l, round(l["qty"] - cov, 3)))
    return out


def _buy_back(self, now, spot, leg, n, why):
    """buy back n contracts of a sold option (limit cut_cap x ask); returns contracts filled"""
    tick_round = _tr(self)
    n = min(int(n), int(round(leg["qty"] / C)))
    if n <= 0:
        return 0
    if leg.get("tp_oid"):
        self._tp_cancel(now, leg)
        if leg["closed"]:
            return 0
        n = min(n, int(round(leg["qty"] / C)))
    f = 0
    try:
        t = self.cl.ticker(leg["sym"])
        if t["ask"] > 0:
            f, avg, fe = self._sweep(leg["sym"], "buy", n, tick_round(t["ask"] * float(self.cfg.get("cut_cap", 2.0)), t["tick"] or 0.5, False), True, self.cfg["fill_wait_s"])
            if f:
                pnl = self._cut_book(now, leg, f, avg, fe, "EXIT-NOPROFIT", why)
                self.notify("%s NO-PROFIT PAIR: bought back %s %d contracts @ %.1f" % (self.lab, leg["sym"], f, avg),
                            "%s | pnl %.2f USD (sold @ %.1f)" % (why, pnl, leg["entry"]))
    finally:
        if not leg["closed"]:
            leg["tp_oid"], leg["tp_seen"], leg["tp_try"] = None, 0, 0
            self._tp_place(leg)
    return f


def _sell_wing(self, now, spot, w, n, why):
    tick_round = _tr(self)
    n = min(int(n), int(round(w["qty"] / C)))
    if n <= 0 or w["closed"]:
        return 0
    t = self.cl.ticker(w["sym"])
    if t["bid"] <= 0:
        return 0
    floor = t["tick"] or 0.5
    intr = max(0.0, w["strike"] - spot) if w["side"] == "PE" else max(0.0, spot - w["strike"])
    floor = max(floor, tick_round(0.8 * intr, floor, True))
    f, avg, fe = self._sweep(w["sym"], "sell", n, floor, True, self.cfg["fill_wait_s"])
    if f:
        pnl = self._cut_book(now, w, f, avg, fe, "EXIT-NOPROFIT-HEDGE", why)
        self.notify("%s NO-PROFIT PAIR: sold protection %s %d contracts @ %.1f" % (self.lab, w["sym"], f, avg),
                    "%s | pnl %.2f USD (bought @ %.1f)" % (why, pnl, w["entry"]))
    return f


def act(self, now, spot, leg, why):
    """deal with the no-profit pairs of one sold option now; returns True if anything was done"""
    bw = bad_wings(self, leg)
    if not bw:
        return False
    n = min(int(round(sum(w["qty"] for w in bw) / C)), int(round(leg["qty"] / C)))
    if n <= 0:
        return False
    got = _buy_back(self, now, spot, leg, n, why)
    if not got:
        return False
    # the protection of the bought-back contracts: at 02:30 hand it to unprotected sold options of the same side, else sell it
    if why.startswith("02:30"):
        for l2, miss in _unprotected(self, leg["side"], leg["id"]):
            before = {w["id"]: w.get("cover") for w in self.S["legs"] if w.get("kind") == "wing"}
            give_to(self, leg, l2)
            moved = [w for w in self.S["legs"] if w.get("kind") == "wing" and w.get("cover") == l2["id"] and before.get(w["id"]) != l2["id"]]
            if moved:
                self.notify("%s NO-PROFIT PAIR: protection %s now covers %s" % (self.lab, ", ".join("%s %d" % (w["sym"], int(round(w["qty"] / C))) for w in moved), l2["sym"]),
                            "it was bought for %s, which is bought back; that sold option had no full protection" % leg["sym"])
    spare = round(sum(w["qty"] for w in _wings_of(self, leg)) - (0.0 if leg["closed"] else leg["qty"]), 3)
    for w in sorted(_wings_of(self, leg), key=lambda x: -x["entry"]):
        if spare < C - 1e-9:
            break
        q = min(int(round(spare / C)), int(round(w["qty"] / C)))
        if float(w["entry"]) < float(leg["entry"]) - 1e-9 and not leg["closed"]:
            break                                       # a good pair's protection stays with its sold contracts
        _sell_wing(self, now, spot, w, q, why)
        spare = round(spare - q * C, 3)
    self.save()
    return True


def tick(self, now, spot, stopped=False):
    """every loop while a night position is open"""
    c = ncfg()
    changed = False
    if self.S.get("night"):
        try:
            changed |= net_same_symbol(self, now)
        except Exception as e:
            self.log("same-option netting failed: %s" % e)
    if not c.get("on") or not self.S.get("night") or self.S.get("halt"):
        return changed
    if not self.S.get("exp") or now.timestamp() > self.S["exp"] - 300:
        return changed
    if time.time() - getattr(self, "_np_t", 0) < float(c.get("every_s", 60)):
        return changed
    self._np_t = time.time()
    hm = now.hour * 100 + now.minute
    before = hm >= 2330 or hm < int(c.get("until_hm", 230))
    for leg in [l for l in self.S["legs"] if not l["closed"] and l["dir"] == "S" and l.get("kind") not in ("ins", "wing")]:
        if not bad_wings(self, leg):
            continue
        if not leg.get("np_told"):
            leg["np_told"] = 1
            self.notify("%s NO-PROFIT PAIR found: %s" % (self.lab, leg["sym"]),
                        "protection cost >= sale price %.1f for %d contracts; kept till %02d:%02d IST unless BTC touches %.0f, then exited"
                        % (leg["entry"], int(round(sum(w["qty"] for w in bad_wings(self, leg)) / C)), int(c["until_hm"]) // 100, int(c["until_hm"]) % 100, leg["strike"]))
            changed = True
        if _touched(leg, spot):
            changed |= act(self, now, spot, leg, "BTC touched the sold strike %.0f" % leg["strike"])
        elif not before:
            changed |= act(self, now, spot, leg, "02:30 decision")
    return changed


def net_same_symbol(self, now):
    """Delta keeps ONE position per option: a sold leg and a bought leg of the same option cancel on the exchange.
    Book them as closed against each other (no order, no fee) so the bot never sends reduce-only orders that Delta would refuse."""
    done = False
    for s_leg in [l for l in self.S["legs"] if not l["closed"] and l["dir"] == "S"]:
        for b_leg in [l for l in self.S["legs"] if not l["closed"] and l["dir"] == "B" and l["sym"] == s_leg["sym"]]:
            n = min(int(round(s_leg["qty"] / C)), int(round(b_leg["qty"] / C)))
            if n <= 0 or s_leg["closed"]:
                continue
            if s_leg.get("tp_oid"):
                self._tp_cancel(now, s_leg)
                if s_leg["closed"]:
                    break
                n = min(n, int(round(s_leg["qty"] / C)))
            pb = float(b_leg["entry"])
            self._cut_book(now, s_leg, n, pb, 0.0, "NET-SAME-OPTION", "cancels a bought leg of the same option (Delta nets them)")
            self._cut_book(now, b_leg, n, pb, 0.0, "NET-SAME-OPTION", "cancels a sold leg of the same option (Delta nets them)")
            # the netted protection belonged to another sold option: hand it the spare protection of the netted sold leg
            tid = b_leg.get("cover")
            tgt = next((l for l in self.S["legs"] if l["id"] == tid and not l["closed"]), None) if tid is not None else None
            if tgt is not None:
                give_to(self, s_leg, tgt)
            self.notify("%s SAME OPTION netted: %s %d contracts" % (self.lab, s_leg["sym"], n),
                        "a sold and a bought leg of the same option cancel on Delta; booked against each other (sold @ %.1f, bought @ %.1f, no order sent)" % (s_leg["entry"], pb))
            if not s_leg["closed"]:
                s_leg["tp_oid"], s_leg["tp_seen"], s_leg["tp_try"] = None, 0, 0
                self._tp_place(s_leg)
            done = True
    if done:
        self.save()
    return done


def _split(self, w, q):
    """split q BTC off a protection leg into a new leg record (same option; nothing changes on the exchange)"""
    q = round(q, 3)
    if q >= w["qty"] - 1e-9:
        return w
    share = q / w["qty"]
    nw = dict(w, id=self.S["next_id"], qty=q, fee=w.get("fee", 0.0) * share)
    self.S["next_id"] += 1
    w["qty"] = round(w["qty"] - q, 3)
    w["fee"] = w.get("fee", 0.0) * (1 - share)
    self.S["legs"].append(nw)
    return nw


def give_to(self, src, tgt):
    """move protection that src (a sold leg) no longer needs to tgt (a sold leg short of protection)"""
    need = round(tgt["qty"] - sum(x["qty"] for x in _wings_of(self, tgt)), 3)
    spare = round(sum(x["qty"] for x in _wings_of(self, src)) - (0.0 if src["closed"] else src["qty"]), 3)
    q = min(need, spare)
    for w in sorted(_wings_of(self, src), key=lambda x: x["entry"]):
        if q < C - 1e-9:
            break
        part = _split(self, w, min(q, w["qty"]))
        part["cover"] = tgt["id"]
        q = round(q - part["qty"], 3)
