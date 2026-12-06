"""estop_live.py (6-Dec-2026, Sudip: "4 and 5") - EXCHANGE STOP while a sold option is not protected (live v7, serverbot).
Third safety layer. The bot's crash guard stays the first line; this is the backup for when the bot or the server is down.

 - For every sold option (one Delta position per option symbol) the part that has no far-option protection yet gets a
   reduce-only STOP-LIMIT buy-back resting ON DELTA (tag nstop-...). Delta keeps it even if our server is off.
 - Trigger (BTC spot): the crash-guard level for an unprotected side (the sold strike) pushed BEYOND_PCT further
   (default 0.5 %), so a running bot acts first (its crash guard buys protection and this stop is then cancelled).
 - Price limit: LIMX x (intrinsic value at the trigger + 0.4 x BTC x IV x sqrt(time left)), at least 3 x the sale price.
   A buy fills at the best ask; the limit is only the most it may pay in a thin book.
 - Size follows the unprotected part (cancel + re-place when it changes); cancelled when fully protected, when the side's
   crash-guard protection is bought, when the sold option is closed, and 15 min before expiry.
 - If it fills, the bot books the buy-back on that option (event EXIT-EXCHANGE-STOP), its 10 % resting buy-back is
   re-sized, and you get Telegram + email. Fills that happened while the bot was down are booked before the position check.
 - Stray nstop orders (no longer in the bot's records) are cancelled. Paper client: nothing is done.
Settings: state/night_estop.json {"on": true, "beyond_pct": 0.5, "limx": 1.5, "min_x": 3.0, "every_s": 60}
"""
import os, json, time, math

HOME = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
CFG_F = os.path.join(HOME, "state", "night_estop.json")
C = 0.001
TAG = "nstop-"
DEF = dict(on=True, beyond_pct=0.5, limx=1.5, min_x=3.0, every_s=60)


def ecfg():
    v = dict(DEF)
    try:
        v.update(json.load(open(CFG_F)))
    except Exception:
        pass
    return v


def _live(self):
    return hasattr(self.cl, "_p")


def _st(self):
    e = self.S.get("estop")
    if not e or e.get("night") != self.S.get("night"):
        old = (e or {}).get("stops", {})
        e = self.S["estop"] = dict(night=self.S.get("night"), stops=old, t=0, err={})
    return e


def _sold(self, side=None):
    return [l for l in self.open_legs() if l["dir"] == "S" and l.get("kind") not in ("ins", "wing") and (side is None or l["side"] == side)]


def _cover(self, l):
    return sum(w["qty"] for w in self.S["legs"] if w.get("kind") == "wing" and w.get("cover") == l["id"] and not w["closed"])


def want(self, spot, now_ts, cf):
    """{symbol: dict(n contracts, trig, limit, side)} that should rest on Delta now"""
    out = {}
    if not self.S.get("exp") or now_ts >= self.S["exp"] - 900:
        return out
    for side in ("PE", "CE"):
        sold = _sold(self, side)
        if not sold:
            continue
        if any(l.get("kind") == "ins" and l["side"] == side and l["dir"] == "B" and not l["closed"] for l in self.S["legs"]):
            continue                                        # crash guard already bought protection for this side
        k = max(l["strike"] for l in sold) if side == "PE" else min(l["strike"] for l in sold)
        g = (self.S.get("cg") or {}).get(side) or {}
        lvl = k
        if g.get("ref") and g.get("atr"):
            m = getattr(self, "cg_mult", 2.0)
            a = g["ref"] - m * g["atr"] if side == "PE" else g["ref"] + m * g["atr"]
            lvl = max(a, k) if side == "PE" else min(a, k)
        b = float(cf["beyond_pct"]) / 100.0
        trig = lvl * (1 - b) if side == "PE" else lvl * (1 + b)
        hrs = max(0.25, (self.S["exp"] - now_ts) / 3600.0)
        for l in sold:
            unc = round(l["qty"] - _cover(self, l), 3)
            if unc < C - 1e-9:
                continue
            o = next((x for x in (self.ch or []) if x.get("sym") == l["sym"]), None) or {}
            iv = float(o.get("iv") or 0) or 0.6
            intr = max(0.0, trig - l["strike"]) if side == "CE" else max(0.0, l["strike"] - trig)
            tv = 0.4 * trig * iv * math.sqrt(hrs / 8760.0)
            lim = max(float(cf["limx"]) * (intr + tv), float(cf["min_x"]) * l["entry"])
            d = out.setdefault(l["sym"], dict(n=0, trig=trig, limit=0.0, side=side))
            d["n"] += int(round(unc / C))
            d["limit"] = max(d["limit"], lim)
    return out


def _round(p, tick, up=True):
    tick = tick or 0.5
    return round((math.ceil if up else math.floor)(p / tick - 1e-9) * tick, 8)


def _place(self, sym, w, now):
    tick = 0.5
    try:
        tick = float(self.cl.ticker(sym).get("tick") or 0.5)
    except Exception:
        pass
    cid = "%s%d%s" % (TAG, int(time.time() * 10) % 10 ** 9, sym.split("-")[2][-4:])
    body = {"product_symbol": sym, "size": int(w["n"]), "side": "buy", "order_type": "limit_order",
            "limit_price": "%.1f" % _round(w["limit"], tick, True), "stop_order_type": "stop_loss_order",
            "stop_price": "%.1f" % round(w["trig"], 1), "stop_trigger_method": "spot_price", "reduce_only": "true", "client_order_id": cid}
    r = self.cl._p("POST", "/v2/orders", body=body)["result"]
    return dict(oid=r["id"], cid=cid, n=int(w["n"]), trig=round(w["trig"], 1), limit=float(body["limit_price"]), seen=0, t=now.isoformat(), side=w["side"])


def _cancel(self, s, sym):
    try:
        self.cl.cancel(s["oid"], sym)
    except Exception as x:
        self.log("estop cancel %s failed: %s" % (sym, x))


def _order(self, oid):
    return self.cl.order(oid)


def _book(self, now, sym, s, new, avg, fee):
    """book `new` contracts bought back by the exchange stop on the sold legs of this symbol (unprotected parts first)"""
    legs = sorted([l for l in _sold(self) if l["sym"] == sym], key=lambda l: (l["qty"] - _cover(self, l) < C, l["id"]))
    left = new
    for l in legs:
        if left <= 0:
            break
        if l.get("tp_oid"):
            self._tp_cancel(now, l)                         # its 10 % resting buy-back is re-sized after the booking
            if l["closed"]:
                continue
        f = min(left, int(round(l["qty"] / C)))
        if f <= 0:
            continue
        pnl = self._cut_book(now, l, f, avg, fee * f / max(1, new), "EXIT-EXCHANGE-STOP",
                             "Delta stop-limit fired (BTC trigger %.1f) on the unprotected part" % s["trig"])
        left -= f
        self.notify("%s EXCHANGE STOP filled %s %d contracts @ %.1f" % (self.lab, sym, f, avg),
                    "BTC reached %.1f while this sold option was not protected. pnl %.2f USD (sold @ %.1f). "
                    "The bot booked it; the rest of the night goes on." % (s["trig"], pnl, l["entry"]))
        if not l["closed"]:
            l["tp_oid"], l["tp_seen"], l["tp_try"] = None, 0, 0
    return new - left


def sync(self, now=None):
    """book fills of resting exchange stops (also the ones that happened while the bot was down). returns True if booked"""
    if not _live(self) or not ecfg().get("on", True):
        return False
    now = now or self.now_fn()
    e, ch = _st(self), False
    for sym, s in list(e["stops"].items()):
        try:
            r = _order(self, s["oid"])
        except Exception as x:
            self.log("estop read %s failed: %s" % (sym, x))
            continue
        new = r["filled"] - s.get("seen", 0)
        if new > 0:
            s["seen"] = r["filled"]
            _book(self, now, sym, s, new, r["avg"] or s["limit"], r["fee"] * new / max(1, r["filled"]))
            ch = True
        if r["state"] in ("cancelled", "rejected", "closed"):
            e["stops"].pop(sym, None)
            ch = True
    if ch:
        self.save()
    return ch


def tick(self, now, spot):
    """keep exactly the wanted stops resting on Delta (checked every `every_s` seconds)"""
    if not _live(self):
        return False
    cf = ecfg()
    e = _st(self)
    if not cf.get("on", True):
        if e["stops"]:
            for sym, s in list(e["stops"].items()):
                _cancel(self, s, sym)
            e["stops"] = {}
            self.save()
            self.log("%s exchange stops switched off: all cancelled" % self.lab)
            return True
        return False
    ts = now.timestamp()
    if ts - float(e.get("t") or 0) < float(cf["every_s"]):
        return False
    e["t"] = ts
    changed = sync(self, now)
    W = want(self, spot, ts, cf)
    for sym, s in list(e["stops"].items()):
        w = W.get(sym)
        if w and w["n"] == s["n"] and abs(w["trig"] - s["trig"]) < 1.0 and w["limit"] <= s["limit"] * 1.25 and w["limit"] >= s["limit"] * 0.6:
            continue
        _cancel(self, s, sym)
        try:
            r = _order(self, s["oid"])
            if r["filled"] > s.get("seen", 0):
                _book(self, now, sym, s, r["filled"] - s.get("seen", 0), r["avg"] or s["limit"], r["fee"])
                W = want(self, spot, ts, cf)
        except Exception:
            pass
        e["stops"].pop(sym)
        changed = True
        if not w:
            self.log("%s exchange stop cancelled on %s (protected, closed or near expiry)" % (self.lab, sym))
    for sym, w in W.items():
        if sym in e["stops"]:
            continue
        try:
            e["stops"][sym] = _place(self, sym, w, now)
            e["err"].pop(sym, None)
            changed = True
            self.log("%s exchange stop placed on Delta: %s buy-back x%d if BTC %s %.1f, limit %.1f" % (
                self.lab, sym, w["n"], "<=" if w["side"] == "PE" else ">=", w["trig"], e["stops"][sym]["limit"]))
        except Exception as x:
            if sym not in e["err"]:
                self.notify("%s exchange stop NOT placed" % self.lab,
                            "%s x%d: %s\nThe bot's own crash guard still protects it; retried every minute." % (sym, w["n"], str(x)[:160]))
            e["err"][sym] = str(x)[:160]
    # stray tagged stops on Delta that the bot no longer knows (e.g. after a restore) -> cancel
    if ts - float(e.get("stray_t") or 0) > 600:
        e["stray_t"] = ts
        try:
            mine = set(str(s["oid"]) for s in e["stops"].values())
            for o in self.cl._p("GET", "/v2/orders", {"states": "open,pending"}).get("result") or []:
                if str(o.get("client_order_id") or "").startswith(TAG) and str(o.get("id")) not in mine:
                    _cancel(self, dict(oid=o["id"]), o.get("product_symbol"))
                    self.log("%s stray exchange stop %s cancelled" % (self.lab, o.get("id")))
        except Exception as x:
            self.log("estop stray check failed: %s" % x)
    if changed:
        self.save()
    return changed
