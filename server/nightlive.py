"""LIVE night option sell on the server (31-Oct-2026). Rules = v4A-CG-SL (nightlogic, slope-half). Real orders on ONE Delta
sub-account, only when ARMED (state/night_live_cfg.json armed=true, written by `nightlive.py --arm ACCT BASE` after Sudip's yes).

"Smart seller" (Sudip's fish-market rules, claude/night-smart-seller-execution-design-2026-10-31.md):
 SELL : walk-away price = 80% of the bid at the start (never below $10). 1) polite offer at the mid for 60 s;
        2) sell into the bids down to the walk-away price; 3) wait 3 min and retry, 3 retries;
        4) up to 4 strikes further out (bid >= $10, same 80% rule); 5) stop, keep what is sold, skip the rest.
 90% BUY-BACK: a reduce-only limit buy at 10% of the sale price rests on Delta from the moment of the sale (3-Nov-2026).
INSURANCE BUY (crash guard): pay up to 2x the ask at the start, 5 tries; then up to 4 strikes further out; never gives up
        (tried again next tick).
 BUY-BACK 90%: buy up to 1.5x the ask (reduce-only); if not filled the leg stays open for the next try / 17:20 exit.
 17:20 EXIT: buy up to 3x the ask (reduce-only), retried every tick until expiry; Delta settles anything left at 17:30.
Safety: guard size limits (state/limits.json) on every opening order; after every order and every minute the real
positions on the account are compared with the bot's own record - any mismatch HALTS new sales and emails.
Control: page card "nlive" (Pause = no new sales, Exit = buy back everything), STOP file, `--disarm`.
"""
import os, sys, json, time, math, logging, datetime as dt
from logging.handlers import RotatingFileHandler

HOME = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
sys.path.insert(0, HOME)
import nightlogic as NL
import nightv7 as NV7   # v7: split + shift entry (2-Dec-2026)
import nighttouch as NT  # 5-Dec-2026: touch strangle

from nightlogic import Night, find, fee, is_full, next_expiry_ts, indicators, IST, MIN_BID


def _mix_note(leg, strike, spot):          # 11-Dec-2026: stage 39 MIX aim in the HEDGE BOUGHT message
    try:
        import wingmix
        return wingmix.explain(leg, strike, spot)
    except Exception:
        return ""

SID = "nlive"
CFG_F = os.path.join(HOME, "state", "night_live_cfg.json")
STOPF = os.path.join(HOME, "STOP")
KILLF = os.path.join(HOME, "state", "kill_now")      # 7-Dec-2026 /killv7 (written by tgfast.py)
C = 0.001 # BTC per contract
OPT = ("C-BTC", "P-BTC")
DEF = dict(armed=False, acct="serverbot", base=0.02, client="live", rule="v4asl", walk=0.8, polite_s=60, retries=3, retry_wait_s=180,
           further=4, wing=0.0, wing_cap=1.3, wing_max=0.5, wing_max_put=0.3, wing_tries=3, wing_polite_s=30, wing_sell_every_s=300, wing_retry_s=300, retry_lim=1, retry_tab="11:0.30,8:0.40,5:0.50,2:0.60,0:0.75", retry_bb=0.25, retry_capmax=0.0, juice=0.0, cut_req=None, cut_cap=2.0, cut_hedge_min=0.5, size_mult=1.0, size_night="", caution=0, caution_z1=2.0, caution_z2=3.0, caution_a=0.25, caution_b=0.40, caution_floor=1.0, caution_every_s=60, juice_once=0, juice_keep=0.0, juice_every_s=60, ins_cap=2.0, ins_tries=5, bb_cap=1.5, ue_cap=3.0, fill_wait_s=6)
log = logging.getLogger("nlive")

def cfg():
    v = dict(DEF)
    try:
        v.update(json.load(open(CFG_F)))
    except Exception:
        pass
    return v

def put_cfg(**kw):
    v = cfg()
    v.update(kw)
    os.makedirs(os.path.dirname(CFG_F), exist_ok=True)
    json.dump(v, open(CFG_F + ".tmp", "w"))
    os.replace(CFG_F + ".tmp", CFG_F)
    return v

def tick_round(p, tick, up):
    n = p / tick
    return round((math.ceil(n - 1e-9) if up else math.floor(n + 1e-9)) * tick, 8)

def _nosale_note(self, why):
    """10-Dec-2026: keep the latest 'why not sold' per leg in the state; save only when it changes (the check runs every 5 s)"""
    try:
        old = self.S.get("nosale") or {}
        if why != old:
            self.S["nosale"] = dict(why)
            self.save()
            if why:
                self.log("no sale: %s" % "; ".join("%s" % v for v in why.values()))
    except Exception:
        pass


class LiveNight(Night):
    """Night rules of v4A-CG-SL; fills come from real orders."""

    def __init__(self, client, base, notify, logf, sleep=time.sleep, now_fn=None):
        rule = cfg().get("rule", "v4asl")
        if rule not in ("v4asl", "v5asl"):
            rule = "v4asl"
        Night.__init__(self, rule, base, HOME, notify=notify, log=logf)
        self.jump = False                      # strike jump is paper-only for now (15-Nov-2026)
        self.rich = False
        self.flags = False
        self.noflag_mult = 1.0
        self.gk_unhedged = True               # 19-Nov-2026: guard at the sold strike while a side is not fully hedged
        self.lab = "NLIVE " + rule.upper()
        self.state_path = os.path.join(HOME, "state", "night_%s.json" % SID)
        self.csv_path = os.path.join(HOME, "logs", "trades_night_%s.csv" % SID)
        self.S = dict(night=None, exp=0, legs=[], fired=[], picks={}, cg={"PE": {}, "CE": {}}, next_id=1,
                      total_pnl=0.0, nights=0, window_closed=None, halt=None)
        self.load()
        self.S.setdefault("halt", None)
        self.cl, self.sleep, self.now_fn = client, sleep, now_fn or (lambda: dt.datetime.now(IST))
        self.ch = []
        self.cfg = cfg()

    # ------------------------------------------------ exchange helpers
    def book(self, sym):
        try:
            r = self.cl._http("GET", "/v2/l2orderbook/%s" % sym, {"depth": 20})["result"]
            bids = [(float(x["price"]), int(x["size"])) for x in (r.get("buy") or [])]
            asks = [(float(x["price"]), int(x["size"])) for x in (r.get("sell") or [])]
        except Exception:
            t = self.cl.ticker(sym)
            bids = [(t["bid"], 10 ** 6)] if t["bid"] > 0 else []
            asks = [(t["ask"], 10 ** 6)] if t["ask"] > 0 else []
        return sorted(bids, key=lambda x: -x[0]), sorted(asks, key=lambda x: x[0])

    def real_positions(self):
        return {k: v for k, v in self.cl.positions().items() if str(k).startswith(OPT)}

    def check_books(self, where):
        import guard
        try:
            self.tp_poll()
        except Exception as e:
            self.log("resting buy-back poll failed: %s" % e)
        try:
            import estop_live as ES                # book exchange-stop fills (also from while the bot was down) before the check
            ES.sync(self)
        except Exception as e:
            self.log("estop sync failed: %s" % e)
        if self.S.get("exp") and self.open_legs() and self.now_fn().timestamp() >= self.S["exp"]:
            return True                        # after 17:30 Delta has settled the options; the record follows a few minutes later
        try:
            diffs = guard.reconcile(self.real_positions(), guard.expected_positions([self]))
        except Exception as e:
            self.log("position read failed (%s): %s" % (where, e))
            return True
        if diffs and not self.S.get("halt"):
            self.S["halt"] = "%s: %s" % (where, "; ".join("%s Delta %s vs bot %s" % d for d in diffs))
            self.save()
            self.notify("LIVE HALTED - position mismatch", self.S["halt"] + "\nNo new sales until fixed. Closing orders still run.")
        return not diffs

    def _night_cap(self, side, n_contracts, add=False):
        """running per-night totals of risk-adding orders (sell / non-reduce buy). add=False: check, add=True: record the fill"""
        import guard
        nt = self.S.get("night")
        q = self.S.get("qcap")
        if not q or q.get("night") != nt:
            q = self.S["qcap"] = dict(night=nt, sold=0.0, bought=0.0)
        key = "sold" if side == "sell" else "bought"
        if add:
            q[key] = round(q[key] + n_contracts * C, 6)
            self.save()
            return
        try:
            lim = json.load(open(os.path.join(HOME, "state", "limits.json")))
        except Exception:
            lim = {}
        dflt = round(max(0.15, 7 * max(float(self.cfg.get("base", 0.02)), float(self.cfg.get("base_big") or 0))), 3)
        cap = float(lim.get("max_sold_night_btc" if side == "sell" else "max_bought_night_btc", dflt))
        if q[key] + n_contracts * C > cap + 1e-9:
            raise guard.LimitBreach("night total %s %.3f + this order %.3f BTC is above the %.3f BTC per-night limit (state/limits.json)"
                                    % (key, q[key], n_contracts * C, cap))

    def _order(self, sym, side, n, price, reduce_only, wait_s):
        """one limit order, wait, cancel the rest. returns (filled contracts, avg price, fee)"""
        import guard
        if not reduce_only:
            guard.check_order(sym, side, n * C, False, self.cl.positions())
            self._night_cap(side, n)
        cid = "nl%d%s" % (int(time.time() * 10) % 10 ** 10, side[0])
        try:
            o = self.cl.place(sym, side, int(n), price, reduce_only, cid)
        except Exception as _e:                      # refusefix 24-Nov: a refused NEW order is a failed try, not a stop
            if reduce_only or "HTTP 400" not in str(_e):
                raise
            self._refused_note(sym, side, n, price, str(_e))
            return 0, 0.0, 0.0
        t_end = time.time() + wait_s
        while o["filled"] < n and o["state"] not in ("cancelled", "rejected", "closed") and time.time() < t_end:
            self.sleep(1)
            o = self.cl.order(o["id"])
        if o["filled"] < n and o["state"] not in ("cancelled", "rejected", "closed"):
            try:
                self.cl.cancel(o["id"], sym)
            except Exception:
                pass
            o = self.cl.order(o["id"])
        if not reduce_only and o["filled"]:
            self._night_cap(side, o["filled"], True)
        return o["filled"], o["avg"], o["fee"]

    def _sweep(self, sym, side, n, limit_px, reduce_only, wait_s):
        """take what the book offers up to limit_px (sell: bids >= limit, buy: asks <= limit)"""
        bids, asks = self.book(sym)
        lv = [x for x in (bids if side == "sell" else asks) if (x[0] >= limit_px - 1e-9 if side == "sell" else x[0] <= limit_px + 1e-9)]
        if not lv:
            return 0, 0.0, 0.0
        avail = sum(s for _, s in lv)
        q = min(n, avail)
        px = lv[-1][0] # worst acceptable visible level; the exchange fills better levels first
        return self._order(sym, side, q, px, reduce_only, self.cfg["fill_wait_s"])

    # ------------------------------------------------ smart sell / buy
    def sell_smart(self, o0, want, side_typ):
        P, fills, left = self.cfg, [], want
        cands = [o0] + self.further(o0, side_typ, P["further"])
        for i, o in enumerate(cands):
            if left <= 0:
                break
            t = self.cl.ticker(o["sym"])
            ref = t["bid"]
            if ref < MIN_BID:
                continue
            walk = max(MIN_BID, tick_round(ref * P["walk"], t["tick"] or 0.5, True))
            if i == 0 and t["ask"] > ref:
                mid = tick_round((ref + t["ask"]) / 2, t["tick"] or 0.5, True)
                if mid > ref:
                    f, a, fe = self._order(o["sym"], "sell", left, mid, False, P["polite_s"])
                    if f:
                        fills.append((o, f, a, fe))
                        left -= f
            rounds = (P["retries"] + 1) if i == 0 else 1
            for r in range(rounds):
                if left <= 0:
                    break
                f, a, fe = self._sweep(o["sym"], "sell", left, walk, False, P["fill_wait_s"])
                if f:
                    fills.append((o, f, a, fe))
                    left -= f
                if left > 0 and r < rounds - 1:
                    if self.now_fn().hour * 100 + self.now_fn().minute >= 2355:
                        break
                    self.sleep(P["retry_wait_s"])
        if left > 0:
            self.notify("%s sold %d of %d contracts - rest skipped" % (self.lab, want - left, want),
                        "walk-away price / thin book; tried %d strike(s)" % len(cands))
        return fills

    def further(self, o0, typ, k):
        if not self.ch:
            return []
        same = [o for o in self.ch if o["typ"] == typ and not is_full(o, self.S.get("full", []))]
        if typ == "CE":
            out = sorted([o for o in same if o["strike"] > o0["strike"]], key=lambda o: o["strike"])
        else:
            out = sorted([o for o in same if o["strike"] < o0["strike"]], key=lambda o: -o["strike"])
        return out[:k]

    def buy_insurance(self, o0, want, typ):
        P = self.cfg
        for o in [o0] + self.further(o0, typ, P["further"]):
            t = self.cl.ticker(o["sym"])
            if t["ask"] <= 0:
                continue
            cap = tick_round(t["ask"] * P["ins_cap"], t["tick"] or 0.5, False)
            fills, left = [], want
            for _ in range(P["ins_tries"]):
                f, a, fe = self._sweep(o["sym"], "buy", left, cap, False, P["fill_wait_s"])
                if f:
                    fills.append((o, f, a, fe))
                    left -= f
                if left <= 0:
                    return fills
                self.sleep(5)
            if fills:
                return fills
        return []

    # ------------------------------------------------ 90% buy-back as a RESTING LIMIT ORDER (3-Nov-2026)
    def _tp_place(self, leg):
        """reduce-only buy limit at 10% of the sale price, resting from the moment of the sale"""
        if leg["dir"] != "S" or leg["closed"] or leg.get("tp_oid"):
            return
        leg["tp_try"] = time.time()
        try:
            t = self.cl.ticker(leg["sym"])
            tick = t["tick"] or 0.1
            px = max(tick, round(math.floor(leg["entry"] * 0.1 / tick + 1e-9) * tick, 8))
            n = int(round(leg["qty"] / C))
            r = self.cl.place(leg["sym"], "buy", n, px, True, "tp%d" % (int(time.time() * 10) % 10 ** 9))
            leg.update(tp_oid=r["id"], tp_px=px, tp_seen=0)
            self.log("%s resting 90%% buy-back placed: %s x%d @ %s" % (self.lab, leg["sym"], n, px))
            if r["filled"]:
                self.tp_poll()
        except Exception as e:
            self.notify("%s 90%% buy-back order not placed" % self.lab, "%s: %s (retried every minute)" % (leg["sym"], e))

    def _tp_book(self, now, leg, f, avg, fe):
        n = int(round(leg["qty"] / C))
        f = min(f, n)
        part = f * C
        share = part / leg["qty"]
        pnl = (leg["entry"] - avg) * part - leg["fee"] * share - fe
        self.S["total_pnl"] += pnl
        if f >= n:
            leg["closed"], leg["exit"], leg["pnl"] = True, avg, pnl + leg.get("pnl_part", 0.0)
        else:
            leg["qty"] = round(leg["qty"] - part, 3)
            leg["fee"] -= leg["fee"] * share
            leg["pnl_part"] = leg.get("pnl_part", 0.0) + pnl
        self.row(now, "EXIT-90PCT", dict(leg, qty=round(part, 3)), avg, fe, pnl, "live resting limit buy-back")
        if not any(x["sym"] == leg["sym"] for x in self.S.setdefault("postfill", [])):
            self.S["postfill"] = [x for x in self.S["postfill"] if x.get("night") == self.S.get("night")] + [dict(night=self.S.get("night"), sym=leg["sym"], entry=leg["entry"], bb=avg)]
        self.notify("%s 90%% buy-back filled %s %d contracts @ %.1f" % (self.lab, leg["sym"], f, avg), "pnl %.2f USD (sold @ %.1f)" % (pnl, leg["entry"]))

    def tp_poll(self, now=None):
        """read the resting buy-back orders; book fills; re-place one that Delta cancelled. returns True if anything changed"""
        now = now or self.now_fn()
        changed = False
        for leg in list(self.open_legs()):
            if leg["dir"] != "S":
                continue
            if not leg.get("tp_oid"):
                if time.time() - leg.get("tp_try", 0) > 60:
                    self._tp_place(leg)
                    changed = True
                continue
            r = self.cl.order(leg["tp_oid"])
            new = r["filled"] - leg.get("tp_seen", 0)
            if new > 0:
                self._tp_book(now, leg, new, r["avg"] or leg["tp_px"], r["fee"] * new / max(1, r["filled"]))
                leg["tp_seen"] = r["filled"]
                changed = True
            if r["state"] in ("cancelled", "rejected", "closed") and not leg["closed"]:
                leg["tp_oid"], leg["tp_seen"] = None, 0
                changed = True
        if changed:
            self.save()
        return changed

    def _tp_cancel(self, now, leg):
        try:
            self.cl.cancel(leg["tp_oid"], leg["sym"])
        except Exception:
            pass
        try:
            r = self.cl.order(leg["tp_oid"])
            new = r["filled"] - leg.get("tp_seen", 0)
            if new > 0:
                self._tp_book(now, leg, new, r["avg"] or leg["tp_px"], r["fee"] * new / max(1, r["filled"]))
        except Exception:
            pass
        leg["tp_oid"], leg["tp_seen"], leg["tp_try"] = None, 0, time.time() + 10 ** 6  # no re-place after a deliberate cancel
        self.save()

    # ------------------------------------------------ always-on hedge: far option bought at the sale (16-Nov-2026)
    def _wing_cands(self, leg, spot, w):
        try:                                   # 10-Dec-2026 stage 39: MIX protection distance (wingmix.py)
            import wingmix
            w = wingmix.pick_w(self, leg, spot, w)
        except Exception as e:
            self.log("stage 39 MIX failed, normal distance used: %s" % e)
        return self._wing_cands_raw(leg, spot, w)

    def _wing_cands_raw(self, leg, spot, w):
        exp = self.S.get("exp")
        same = [o for o in (self.ch or []) if o["typ"] == leg["side"] and (not exp or o["exp"] == exp) and not is_full(o, self.S.get("full", []))]
        k, n = leg["strike"], int(self.cfg.get("further", 4))
        if leg["side"] == "CE":
            far = sorted([o for o in same if o["strike"] >= k + w * spot - 1e-9], key=lambda o: o["strike"])
            near = sorted([o for o in same if k < o["strike"] < k + w * spot - 1e-9], key=lambda o: -o["strike"])
        else:
            far = sorted([o for o in same if o["strike"] <= k - w * spot + 1e-9], key=lambda o: -o["strike"])
            near = sorted([o for o in same if k > o["strike"] > k - w * spot + 1e-9], key=lambda o: o["strike"])
        # 25-Nov-2026 c10 hedge rule: target first, then 1 in, 1 out, 2 in, 2 out ... (in before out)
        far, near = far[:n + 1], near[:n + 1]
        order = far[:1]
        for i in range(max(len(near), len(far) - 1)):
            if i < len(near):
                order.append(near[i])
            if i + 1 < len(far):
                order.append(far[i + 1])
        return order

    def _buy_wings(self, now, spot, sold):
        P = self.cfg
        w = float(P.get("wing") or 0)
        if w <= 0 or not sold:
            return
        import guard
        for s in sold:
            want = int(round(s["qty"] / C))
            left, cost, why, first_done = want, 0.0, "", False
            try:
                try:
                    _ex = self.S.get("exp"); _full = self.S.get("full", []); _rows = []
                    _beyond = (lambda k: k > s["strike"]) if s["side"] == "CE" else (lambda k: k < s["strike"])
                    for _o in sorted((x for x in (self.ch or []) if x["typ"] == s["side"] and (not _ex or x["exp"] == _ex) and _beyond(x["strike"]) and abs(x["strike"] / spot - 1) <= 0.075),
                                     key=lambda x: x["strike"], reverse=(s["side"] == "PE")):
                        _rows.append("%d ask %.1f %s" % (_o["strike"], _o.get("ask") or 0.0, "FULL(oi/ro)" if NL.is_full(_o, _full) else "ok"))
                    log.info("hedge book for %s (%s, sold %d): %s", s["sym"], s["side"], s["strike"], " | ".join(_rows[:12]))
                except Exception as _e:
                    log.info("hedge book trace failed: %s", _e)
                for o in self._wing_cands(s, spot, w):
                    if left <= 0:
                        break
                    t = self.cl.ticker(o["sym"])
                    if t["ask"] <= 0:
                        continue
                    top = (P.get("wing_max_put", 0.3) if s["side"] == "PE" else P["wing_max"]) * s["entry"]   # 19-Nov: puts 30 %
                    if getattr(self, "_wing_quiet", False):
                        top = self._retry_top(now, s, top)
                    if t["ask"] > top:
                        why = "too costly (ask %.1f against a ceiling of %.1f)" % (t["ask"], top)
                        if getattr(self, "_wing_quiet", False):
                            self._rt_note(s, o, t["ask"], top)
                        continue
                    tk = t["tick"] or 0.5
                    steps = []
                    if not first_done and P.get("wing_polite_s", 0) > 0:      # smart buy (a): polite bid in the middle
                        mid = tick_round((t["bid"] + t["ask"]) / 2 if t["bid"] > 0 else t["ask"] * 0.6, tk, True)
                        if mid < t["ask"] - 1e-9:
                            steps.append(("polite", mid))
                    first_done = True
                    nt = max(1, int(P["wing_tries"]))
                    for j in range(nt):                                        # (b)-(d): asking price, then step by step up to the cap
                        m = 1.0 + (P["wing_cap"] - 1.0) * (j / float(nt - 1) if nt > 1 else 1.0)
                        steps.append(("take", tick_round(min(t["ask"] * m, top), tk, False)))
                    for i, (how, cap) in enumerate(steps):
                        if how == "polite":
                            f, a, fe = self._order(o["sym"], "buy", left, cap, False, P["wing_polite_s"])
                        else:
                            f, a, fe = self._sweep(o["sym"], "buy", left, cap, False, P["fill_wait_s"])
                        if f:
                            leg = dict(id=self.S["next_id"], set="wing", kind="wing", side=s["side"], sym=o["sym"], strike=o["strike"],
                                       qty=round(f * C, 3), dir="B", entry=a, t=now.isoformat(), closed=False, exit=None, fee=fe, cover=s["id"])
                            self.S["next_id"] += 1
                            self.S["legs"].append(leg)
                            self.save()
                            left -= f
                            cost += a * f * C + fe
                            self.row(now, "BUY", leg, a, fe, 0.0, "hedge: far option for %s" % s["sym"])
                            self.notify("%s HEDGE BOUGHT %s %d contracts @ %.1f" % (self.lab, o["sym"], f, a),
                                        "far option for %s (sold @ %.1f); strike %.0f is %.1f %% of BTC beyond the sold strike%s" % (
                                            s["sym"], s["entry"], o["strike"], abs(o["strike"] - s["strike"]) / spot * 100, _mix_note(s, o["strike"], spot)))
                        if left <= 0:
                            break
                        if how == "take" and i < len(steps) - 1:
                            self.sleep(5)
            except guard.LimitBreach as e:
                why = "size limit: %s" % e
            except Exception as e:
                why = "order error: %s" % e
            prem = s["entry"] * s["qty"]
            if left > 0 and not getattr(self, "_wing_quiet", False):
                self.notify("%s HEDGE NOT COMPLETE for %s: bought %d of %d contracts" % (self.lab, s["sym"], want - left, want),
                            "%s\nThe crash guard (2 x ATR) still covers the uncovered part." % (why or "no offers at the far strikes"))
            elif left > 0:
                self.log("%s hedge retry for %s: still no far option on offer, %d of %d contracts missing" % (self.lab, s["sym"], left, want))
            elif prem > 0:
                self.log("%s hedge for %s cost %.2f USD = %.1f %% of the premium %.2f" % (self.lab, s["sym"], cost, cost / prem * 100, prem))
        self.save()

    def _retry_lim(self, tl_h):
        """25-Nov-2026: share of the sold option's price NOW that a retry hedge may cost, by hours left (retry_tab 'hours:share,...')"""
        tab = []
        for part in str(self.cfg.get("retry_tab") or "").split(","):
            try:
                h, f = part.split(":")
                tab.append((float(h), float(f)))
            except Exception:
                pass
        tab.sort(reverse=True)
        for h, f in tab:
            if tl_h >= h:
                return f
        return tab[-1][1] if tab else 0.0

    def _retry_top(self, now, s, top):
        """25-Nov-2026: ceiling for a RETRY hedge = limit share x what the sold option costs to buy back now (else the old ceiling)"""
        try:
            if not float(self.cfg.get("retry_lim", 0) or 0) or not self.S.get("exp"):
                return top
            c0 = getattr(self, "_rt_px", None)
            if c0 and c0[0] == s["sym"] and time.time() - c0[1] < 20:
                cur = c0[2]
            else:
                cur = float(self.cl.ticker(s["sym"]).get("ask") or 0)
                self._rt_px = (s["sym"], time.time(), cur)
            if cur <= 0:
                return top
            tl = (self.S["exp"] - now.timestamp()) / 3600.0
            lim = self._retry_lim(tl)
            if lim <= 0:
                return top
            new = lim * cur
            cm = float(self.cfg.get("retry_capmax", 0) or 0)
            if cm > 0:
                new = min(new, cm * float(s["entry"]))
            self._rt_ctx = dict(sym=s["sym"], cur=cur, lim=lim, tl=tl)
            return new
        except Exception as e:
            self.log("retry limit failed, old ceiling used: %s" % e)
            return top

    def _rt_note(self, s, o, ask, top):
        """tell a refused retry hedge once per limit step"""
        c = getattr(self, "_rt_ctx", None)
        if not c or c.get("sym") != s["sym"]:
            return
        key = "%s|%.2f" % (s["sym"], c["lim"])
        told = self.S.setdefault("rt_told", [])
        if key in told:
            return
        told.append(key)
        del told[:-60]
        self.notify("%s RETRY HEDGE REFUSED for %s" % (self.lab, s["sym"]),
                    "far option %s asks %.1f; the limit is %.1f (%.0f %% of the %.1f it costs to buy the sold option back now, %.1f h left)" % (
                        o["sym"], ask, top, c["lim"] * 100, c["cur"], c["tl"]))

    def _retry_buyback(self, now, spot, todo):
        """25-Nov-2026: no hedge for a sold option and its buy-back price is down to retry_bb x its sale price -> buy it back"""
        f = float(self.cfg.get("retry_bb", 0) or 0)
        if f <= 0 or not float(self.cfg.get("retry_lim", 0) or 0):
            return False
        done = False
        for s0 in todo:
            leg = next((l for l in self.S["legs"] if l["id"] == s0["id"]), None)
            if not leg or leg["closed"] or leg["dir"] != "S" or leg.get("kind") == "ins":
                continue
            if sum(l["qty"] for l in self.S["legs"] if l.get("kind") == "wing" and l.get("cover") == leg["id"]) > 1e-9:
                continue
            if any(l.get("kind") == "ins" and l["side"] == leg["side"] for l in self.open_legs()):
                continue
            try:
                cur = float(self.cl.ticker(leg["sym"]).get("ask") or 0)
            except Exception:
                continue
            if not (0 < cur <= f * float(leg["entry"])):
                continue
            pnl = self._close(now, spot, leg, None, "BB25")
            if pnl is not None:
                done = True
                self.notify("%s RETRY BUY-BACK %s" % (self.lab, leg["sym"]),
                            "no hedge passed the limit and the sold option is down to %.1f (%.0f %% of its sale price %.1f): bought back, no risk left on this side" % (
                                cur, cur / float(leg["entry"]) * 100, float(leg["entry"])))
        return done

    def _wing_retry(self, now, spot):
        """sold option short of its far options -> try the smart buy again for the missing part (every wing_retry_s)"""
        if float(self.cfg.get("wing") or 0) <= 0 or now.timestamp() > self.S["exp"] - 3600:
            return False
        if time.time() - getattr(self, "_wing_retry_t", 0) < float(self.cfg.get("wing_retry_s", 300)):
            return False
        self._wing_retry_t = time.time()
        todo = []
        for s in self.open_legs():
            if s["dir"] != "S" or s.get("kind") == "ins":
                continue
            if any(l.get("kind") == "ins" and l["side"] == s["side"] for l in self.open_legs()):
                continue
            have = sum(l["qty"] for l in self.S["legs"] if l.get("kind") == "wing" and l.get("cover") == s["id"])
            miss = round(s["qty"] - have, 3)
            if miss >= C - 1e-9:
                todo.append(dict(s, qty=miss))
        if not todo:
            return False
        ce = False
        try:                                   # 9-Dec-2026 stage 32: exit instead of protect when buying back is not dearer
            import exitcheap
            todo, ce = exitcheap.check(self, now, spot, todo)
        except Exception as e:
            self.log("exit-instead-of-protect check failed: %s" % e)
        if not todo:
            return ce
        n0 = len(self.S["legs"])
        self._wing_quiet = True
        try:
            self._buy_wings(now, spot, todo)
        finally:
            self._wing_quiet = False
        ch0 = len(self.S["legs"]) != n0
        bb0 = self._retry_buyback(now, spot, todo)
        return ch0 or bb0 or ce

    def hedge_ok(self, o, spot):
        """19-Nov-2026: size-up only when a far option beyond this strike (same expiry) is on offer at the sale"""
        w = float(self.cfg.get("wing") or 0)
        bid = float(o.get("bid") or 0)
        if w <= 0 or bid <= 0:
            return False
        top = float(self.cfg.get("wing_max_put", 0.3) if o["typ"] == "PE" else self.cfg.get("wing_max", 0.5)) * bid
        for c in (self.ch or []):
            if c["typ"] != o["typ"] or c.get("exp") != o.get("exp"):
                continue
            if (c["strike"] > o["strike"]) if o["typ"] == "CE" else (c["strike"] < o["strike"]):
                a = float(c.get("ask") or 0)
                if 0 < a <= top:
                    return True
        return False

    def _wing_release(self, now, spot):
        """the sold option of a side is closed -> sell its far option if anybody bids (every 5 min); no bidder -> it expires"""
        done = False
        for l in list(self.open_legs()):
            if l.get("kind") != "wing" or l.get("keep") or any(x["dir"] == "S" and x["side"] == l["side"] for x in self.open_legs()):
                continue
            if time.time() - l.get("rel_try", 0) < self.cfg.get("wing_sell_every_s", 300):
                continue
            l["rel_try"] = time.time()
            try:
                if self._close(now, spot, l, None, "HEDGE") is not None:
                    done = True
            except Exception as e:
                self.log("far option sale failed: %s" % e)
        return done

    def _settle(self, now, spot):
        if not all(l.get("kind") == "wing" for l in self.open_legs()):
            return Night._settle(self, now, spot)
        for l in self.open_legs():                         # only far options left: they expired at 17:30
            intr = max(0.0, l["strike"] - spot) if l["side"] == "PE" else max(0.0, spot - l["strike"])
            pnl = (intr - l["entry"]) * l["qty"] - l["fee"]
            l["closed"], l["exit"], l["pnl"] = True, intr, pnl
            self.S["total_pnl"] += pnl
            self.row(now, "SETTLE-WING", l, intr, 0.0, pnl, "far option expired at 17:30")
        self._finish(now, "far option expired at 17:30")

    # ------------------------------------------------ little premium left -> close the night (17-Nov-2026)
    def _caution_exit(self, now, spot, ind):
        """25-Nov-2026 /caution: flexible exit for a news night (see caution_patch.py)"""
        c = self.cfg
        hm = now.hour * 100 + now.minute
        if not c.get("caution") or 2330 <= hm <= 2359 or time.time() - getattr(self, "_cau_t", 0) < float(c.get("caution_every_s", 60)):
            return False
        self._cau_t = time.time()
        if not ind or any(l.get("kind") == "ins" for l in self.open_legs()) or not self.S.get("exp"):
            return False
        hours = (self.S["exp"] - now.timestamp()) / 3600.0
        if hours <= 0.25:
            return False
        sig = max(float(ind.get("hv7") or 0), float(c.get("caution_floor", 1.0)) * float(ind.get("hv365") or 0))
        if sig <= 0 or spot <= 0:
            return False
        move = sig / (8760.0 ** 0.5) * (hours ** 0.5)
        z1, z2, a, b = float(c.get("caution_z1", 2)), float(c.get("caution_z2", 3)), float(c.get("caution_a", 0.25)), float(c.get("caution_b", 0.40))
        done = False
        for l in [x for x in self.open_legs() if x["dir"] == "S" and x.get("kind") != "ins"]:
            thru = (spot <= l["strike"]) if l["side"] == "PE" else (spot >= l["strike"])
            z = 0.0 if thru else abs(l["strike"] - spot) / spot / move
            if z >= z2:
                continue
            lim = (a if z >= z1 else b) * float(l["entry"])
            try:
                ask = float(self.cl.ticker(l["sym"]).get("ask") or 0)
            except Exception:
                continue
            if not (0 < ask <= lim):
                continue
            self.notify("%s CAUTION exit %s" % (self.lab, l["sym"]),
                        "BTC is %.1f normal moves from the strike (%.1f hours left); the option asks %.1f = %.0f %% of its sale price %.1f (limit %.0f %%). Buying it back." % (
                            z, hours, ask, ask / float(l["entry"]) * 100, float(l["entry"]), lim / float(l["entry"]) * 100))
            if self._close(now, spot, l, None, "CAUTION") is not None:
                done = True
        return done

    def _avail(self):
        """USD available in the wallet now (read only); None if it cannot be read"""
        try:
            if hasattr(self.cl, "_p"):
                for b in (self.cl._p("GET", "/v2/wallet/balances").get("result") or []):
                    if b.get("asset_symbol") in ("USD", "USDT"):
                        return float(b.get("available_balance") or 0)
        except Exception:
            pass
        return None

    def _cut_book(self, now, leg, f, avg, fe, event, note):
        """book f contracts closed at avg on a leg (sold option: bought back; far option: sold) - same bookkeeping as _close"""
        part = f * C
        share = part / leg["qty"]
        pnl = ((leg["entry"] - avg) if leg["dir"] == "S" else (avg - leg["entry"])) * part - leg["fee"] * share - fe
        self.S["total_pnl"] += pnl
        if round(part, 6) >= round(leg["qty"], 6) - 1e-9:
            leg["closed"], leg["exit"], leg["pnl"] = True, avg, pnl + leg.get("pnl_part", 0.0)
        else:
            leg["qty"] = round(leg["qty"] - part, 3)
            leg["fee"] -= leg["fee"] * share
            leg["pnl_part"] = leg.get("pnl_part", 0.0) + pnl
        self.row(now, event, dict(leg, qty=round(part, 3)), avg, fe, pnl, note)
        self.save()
        return pnl

    def _cut_leg(self, now, spot, leg, n):
        """buy back n contracts of a sold option now (limit cut_cap x the ask); returns (contracts filled, pnl)"""
        n = min(int(n), int(round(leg["qty"] / C)))
        if n <= 0:
            return 0, 0.0
        if leg.get("tp_oid"):
            self._tp_cancel(now, leg)
            if leg["closed"]:
                return 0, 0.0
            n = min(n, int(round(leg["qty"] / C)))
        f, pnl = 0, 0.0
        try:
            t = self.cl.ticker(leg["sym"])
            if t["ask"] > 0:
                f, avg, fe = self._sweep(leg["sym"], "buy", n, tick_round(t["ask"] * float(self.cfg.get("cut_cap", 2.0)), t["tick"] or 0.5, False), True, self.cfg["fill_wait_s"])
                if f:
                    pnl = self._cut_book(now, leg, f, avg, fe, "EXIT-CUT", "manual /cut")
                    self.notify("%s CUT %s %d contracts @ %.1f" % (self.lab, leg["sym"], f, avg), "pnl %.2f USD (sold @ %.1f)" % (pnl, leg["entry"]))
        finally:
            if not leg["closed"]:
                leg["tp_oid"], leg["tp_seen"], leg["tp_try"] = None, 0, 0
                self._tp_place(leg)
        return f, pnl

    def _cut_wing(self, now, spot, w, n):
        """sell n contracts of a far option if it is worth it (bid x quantity at least cut_hedge_min USD); returns (contracts filled, pnl)"""
        n = min(int(n), int(round(w["qty"] / C)))
        if n <= 0 or w["closed"]:
            return 0, 0.0
        t = self.cl.ticker(w["sym"])
        if t["bid"] <= 0 or t["bid"] * n * C < float(self.cfg.get("cut_hedge_min", 0.5)):
            return 0, 0.0
        floor = t["tick"] or 0.5
        intr = max(0.0, w["strike"] - spot) if w["side"] == "PE" else max(0.0, spot - w["strike"])
        floor = max(floor, tick_round(0.8 * intr, floor, True))
        f, avg, fe = self._sweep(w["sym"], "sell", n, floor, True, self.cfg["fill_wait_s"])
        if not f:
            return 0, 0.0
        pnl = self._cut_book(now, w, f, avg, fe, "EXIT-CUTHEDGE", "far option sold with /cut hedge")
        self.notify("%s CUT hedge %s %d contracts @ %.1f" % (self.lab, w["sym"], f, avg), "pnl %.2f USD (bought @ %.1f)" % (pnl, w["entry"]))
        return f, pnl

    def _cut_exec(self, now, spot):
        """26-Nov-2026 c17: do a /cut request from Telegram (see cut_patch.py)"""
        req = self.cfg.get("cut_req")
        if not req:
            return False
        hm = now.hour * 100 + now.minute
        if 2330 <= hm <= 2359:
            return False                                   # waits until 00:00 (sale and top-up window)
        try:
            put_cfg(cut_req=None)                          # cleared first: a request can never run twice
        except Exception as e:
            self.log("cut request not cleared, not run: %s" % e)
            return False
        nm = "put" if req.get("side") == "PE" else "call"
        if time.time() - float(req.get("t", 0)) > 3000:
            self.notify("%s CUT request lapsed" % self.lab, "the %s cut was asked more than 50 minutes ago and was not done. Send it again if you still want it." % nm)
            return False
        if self.S.get("halt") or not self.S.get("exp") or now.timestamp() > self.S["exp"] - 300:
            self.notify("%s CUT not done" % self.lab, "no cut while the bot is halted or in the last 5 minutes before expiry.")
            return False
        sold = [l for l in self.open_legs() if l["dir"] == "S" and l.get("kind") != "ins" and l["side"] == req.get("side")]
        if req.get("strike"):                      # 6-Dec-2026 named /cut: only that strike
            sold = [l for l in sold if abs(float(l["strike"]) - float(req["strike"])) < 0.5]
            nm = "%s %d" % (nm, int(req["strike"]))
        if not sold:
            self.notify("%s CUT not done" % self.lab, "no sold %s is open." % nm)
            return False
        tot = sum(int(round(l["qty"] / C)) for l in sold)
        want = tot if float(req.get("qty") or -1) <= 0 else min(tot, int(round(float(req["qty"]) / C)))

        def loss(l):
            try:
                return float(self.cl.ticker(l["sym"]).get("ask") or 0) - l["entry"]
            except Exception:
                return 0.0
        order = sorted(sold, key=lambda l: (-loss(l), -l["id"]))
        before = self._avail()
        left, got, pnl_all, notes, hnotes = want, 0, 0.0, [], []
        for l in order:
            if left <= 0:
                break
            take = min(left, int(round(l["qty"] / C)))
            q0 = l["qty"]
            try:
                f, pnl = self._cut_leg(now, spot, l, take)
            except Exception as e:
                notes.append("%s: error %s" % (l["sym"], str(e)[:80]))
                break
            if f:
                got += f
                left -= f
                pnl_all += pnl
                notes.append("%s %d of %d contracts, pnl %.2f" % (l["sym"], f, take, pnl))
                ws = [w for w in self.S["legs"] if w.get("kind") == "wing" and w.get("cover") == l["id"] and not w["closed"]]
                if req.get("hedge"):
                    for w in ws:
                        keep = 0 if l["closed"] else int(math.ceil(round(l["qty"] * (w["qty"] / q0) / C, 6)))
                        fw, pw = self._cut_wing(now, spot, w, int(round(w["qty"] / C)) - keep)
                        pnl_all += pw
                        hnotes.append("%s: sold %d, kept %.3f BTC" % (w["sym"], fw, w["qty"]) if not w["closed"] else "%s: all sold" % w["sym"])
                elif l["closed"]:
                    for w in ws:
                        w["keep"] = True                   # the far option stays after its sold option is cut (Sudip 26-Nov)
                        hnotes.append("%s kept %.3f BTC (insurance)" % (w["sym"], w["qty"]))
            if f < take:
                notes.append("%s: only %d of %d filled - stopped" % (l["sym"], f, take))
                break
        if got and not req.get("strike"):          # a named /cut does not stop later parts tonight
            self.S["cut_night"] = self.S.get("night")
        self.save()
        after = self._avail()
        self.notify("%s CUT %s: %d of %d contracts bought back" % (self.lab, nm, got, want),
                    "%s\nCut pnl incl. far options sold: %.2f USD\nFar options: %s\nAvailable money on Delta: %s\n%s The resting 10 %% buy-back stands on what is left." % (
                        "; ".join(notes) or "nothing filled",
                        pnl_all, "; ".join(hnotes) or "none touched (they stay)",
                        "%.2f -> %.2f USD" % (before, after) if before is not None and after is not None else "not read",
                        "Named cut: later parts tonight continue." if req.get("strike") else "No top-up for the rest of this night."))
        return True

    def _juice_exit(self, now, spot):
        j = float(self.cfg.get("juice") or 0)
        hm = now.hour * 100 + now.minute
        if j <= 0 or 2330 <= hm <= 2359 or time.time() - getattr(self, "_juice_t", 0) < float(self.cfg.get("juice_every_s", 60)):
            return False
        self._juice_t = time.time()
        sold = [l for l in self.S["legs"] if l["dir"] == "S"]
        opn = [l for l in sold if not l["closed"]]
        if not opn or any(l.get("kind") == "ins" for l in self.open_legs()):
            return False
        wings = [l for l in self.S["legs"] if l["dir"] == "B" and l.get("kind") == "wing"]
        total = sum(l["entry"] * l["qty"] for l in sold) - sum(l["entry"] * l["qty"] for l in wings)   # net credit
        left = 0.0
        for l in opn:
            a = self.cl.ticker(l["sym"])["ask"]
            if a <= 0:
                return False
            left += a * l["qty"]
        for l in wings:
            if not l["closed"]:
                left -= max(0.0, self.cl.ticker(l["sym"])["bid"]) * l["qty"]   # resale value lost if held
        left = max(0.0, left)
        if total <= 0 or left > j * total:
            return False
        self.S["juice_night"] = self.S.get("night")
        self.notify("%s little premium left - closing the night" % self.lab,
                    "still to gain by holding %.2f USD (sold options' asking price minus far options' resale) = %.1f %% of the night's net credit %.2f USD (rule: %.0f %%). Buying back %s." % (
                        left, left / total * 100, total, j * 100, ", ".join(l["sym"] for l in opn)))
        for l in opn:
            try:
                self._close(now, spot, l, None, "JUICE")
            except Exception as e:
                self.notify("%s close error" % self.lab, "%s: %s" % (l["sym"], e))
        self.save()
        return True

    # ------------------------------------------------ Night hooks
    def _open(self, now, spot, key, kind, side, o, qty, direction, ex_note=""):
        want = int(round(qty / C))
        if want <= 0:
            return None
        if direction == "S" and (self.S.get("halt") or not self.cfg.get("armed")):
            return None
        try:
            fills = self.sell_smart(o, want, side) if direction == "S" else self.buy_insurance(o, want, side)
        except Exception as e:
            self.notify("%s order error" % self.lab, "%s %s %s: %s" % ("sell" if direction == "S" else "buy", o["sym"], want, e))
            self.check_books("after error")
            return None
        first, new_legs = None, []
        for oo, f, avg, fe in fills:
            leg = dict(id=self.S["next_id"], set=key, kind=kind, side=side, sym=oo["sym"], strike=oo["strike"],
                       qty=round(f * C, 3), dir=direction, entry=avg, t=now.isoformat(), closed=False, exit=None, fee=fe)
            self.S["next_id"] += 1
            self.S["legs"].append(leg)
            self.row(now, "SELL" if direction == "S" else "BUY", leg, avg, fe, 0.0, ex_note or "live")
            self.notify("%s %s %s %d contracts @ %.1f" % (self.lab, "SOLD" if direction == "S" else "BOUGHT", oo["sym"], f, avg),
                        "set=%s kind=%s spot=%.1f fee=%.4f" % (key, kind, spot, fe))
            first = first or leg
            new_legs.append(leg)
        if direction == "S" and new_legs and self.S.get("sale_spot_n") != self.S.get("night"):
            self.S["sale_spot"], self.S["sale_spot_n"] = spot, self.S.get("night")
        if direction == "S":
            for leg in new_legs:
                self._tp_place(leg)
            if kind != "ins":
                self._buy_wings(now, spot, new_legs)
        self.save()
        self.check_books("after %s" % ("sale" if direction == "S" else "insurance"))
        return first

    def _close(self, now, spot, leg, o, why):
        """real closing order; returns pnl of the part closed, or None if nothing filled (leg stays open)"""
        if leg.get("kind") == "wing" and any(l["dir"] == "S" and l["side"] == leg["side"] for l in self.open_legs()):
            return None                        # the far option is kept while the sold option of that side is open
        if leg.get("tp_oid"):
            self._tp_cancel(now, leg)
            if leg["closed"]:
                return leg.get("pnl")
        n = int(round(leg["qty"] / C))
        cap_mult = self.cfg["ue_cap"] if why in ("UE", "STOP") else (1.1 if why in ("JUICE", "CAUTION") else self.cfg["bb_cap"])
        t = self.cl.ticker(leg["sym"])
        if leg["dir"] == "S":
            if t["ask"] <= 0:
                return None
            f, avg, fe = self._sweep(leg["sym"], "buy", n, tick_round(t["ask"] * cap_mult, t["tick"] or 0.5, False), True, self.cfg["fill_wait_s"])
        else:
            if t["bid"] <= 0:
                return None
            floor = t["tick"] or 0.5
            if leg.get("kind") == "wing":      # never below 80 % of its worth at this BTC price; otherwise Delta settles it at 17:30
                intr = max(0.0, leg["strike"] - spot) if leg["side"] == "PE" else max(0.0, spot - leg["strike"])
                floor = max(floor, tick_round(0.8 * intr, floor, True))
            f, avg, fe = self._sweep(leg["sym"], "sell", n, floor, True, self.cfg["fill_wait_s"])
        if not f:
            return None
        part = f * C
        share = part / leg["qty"]
        pnl = ((leg["entry"] - avg) if leg["dir"] == "S" else (avg - leg["entry"])) * part - leg["fee"] * share - fe
        self.S["total_pnl"] += pnl
        if f >= n:
            leg["closed"], leg["exit"], leg["pnl"] = True, avg, pnl + leg.get("pnl_part", 0.0)
        else:
            leg["qty"] = round(leg["qty"] - part, 3)
            leg["fee"] -= leg["fee"] * share
            leg["pnl_part"] = leg.get("pnl_part", 0.0) + pnl
        self.row(now, "EXIT-" + why, dict(leg, qty=round(part, 3)), avg, fe, pnl, "live %s" % ("buy back" if leg["dir"] == "S" else "sell insurance"))
        self.notify("%s closed %s %d contracts @ %.1f (%s)" % (self.lab, leg["sym"], f, avg, why), "pnl %.2f USD" % pnl)
        self.save()
        self.check_books("after close")
        return pnl

    def _close_all(self, now, spot, ch, why, done_note):
        for l in sorted(self.open_legs(), key=lambda x: 0 if x["dir"] == "S" else 1):
            try:
                self._close(now, spot, l, None, why)
            except Exception as e:
                self.notify("%s close error" % self.lab, "%s: %s" % (l["sym"], e))
        if not self.open_legs():
            self._finish(now, done_note)
            return True
        return False

    def _universal_exit(self, now, spot, ch):
        return self._close_all(now, spot, ch, "UE", "17:20 exit")

    def squareoff(self, now, spot, ch):
        return self._close_all(now, spot, ch, "STOP", "stopped by you")

    def _record(self, now, spot, ch):
        """19-Nov-2026 recorders: option price after a 90 % buy-back fill; far-option availability once per night"""
        import csv
        try:
            if time.time() - getattr(self, "_pf_t", 0) >= 300 and self.S.get("postfill"):
                self._pf_t = time.time()
                p = os.path.join(self.home, "logs", "postfill_prices.csv"); new = not os.path.exists(p)
                with open(p, "a", newline="") as f:
                    w = csv.writer(f)
                    if new: w.writerow(["time_ist", "night", "sym", "sold_at", "bought_back_at", "bid", "ask", "spot"])
                    for x in self.S["postfill"]:
                        if x.get("night") != self.S.get("night"): continue
                        t = self.cl.ticker(x["sym"])
                        w.writerow([now.strftime("%Y-%m-%d %H:%M"), x["night"], x["sym"], x["entry"], x["bb"], t.get("bid"), t.get("ask"), round(spot, 1)])
            if self.S.get("night") and self.S.get("hx_logged") != self.S.get("night") and any(l["dir"] == "S" for l in self.open_legs()):
                self.S["hx_logged"] = self.S["night"]
                p = os.path.join(self.home, "logs", "hedge_exists.csv"); new = not os.path.exists(p)
                with open(p, "a", newline="") as f:
                    w = csv.writer(f)
                    if new: w.writerow(["time_ist", "night", "side", "sold_strike", "spot", "far_listed", "far_on_offer", "cheapest_ask", "ask_near_4pc_strike", "ask_near_4pc", "sold_bid"])
                    for side in ("PE", "CE"):
                        sold = [l for l in self.open_legs() if l["dir"] == "S" and l["side"] == side and l.get("kind") != "ins"]
                        if not sold: continue
                        K = max(l["strike"] for l in sold) if side == "PE" else min(l["strike"] for l in sold)
                        far = [c for c in ch if c["typ"] == side and ((c["strike"] < K) if side == "PE" else (c["strike"] > K))]
                        off = [c for c in far if float(c.get("ask") or 0) > 0]
                        tgt = K - 0.04 * spot if side == "PE" else K + 0.04 * spot
                        n4 = min(far, key=lambda c: abs(c["strike"] - tgt)) if far else None
                        sb = next((float(c.get("bid") or 0) for c in ch if c["typ"] == side and c["strike"] == K), "")
                        w.writerow([now.strftime("%Y-%m-%d %H:%M"), self.S["night"], side, K, round(spot, 1), len(far), len(off),
                                    min((float(c["ask"]) for c in off), default=""), n4["strike"] if n4 else "", (n4.get("ask") if n4 else ""), sb])
        except Exception as e:
            self.log("recorder failed: %s" % e)

    def _size_mult(self):
        """25-Nov-2026 /size: the multiplier that counts tonight (1 = normal; an old, unused-by-tonight setting counts as 1)"""
        try:
            m = float(self.cfg.get("size_mult", 1) or 1)
        except Exception:
            return 1.0
        if not (0.0 < m < 1.0):
            return 1.0
        sn = self.cfg.get("size_night")
        if sn and sn != self.S.get("night"):
            return 1.0
        return m

    def plan(self, ind):
        """Stage 37 (10-Dec-2026): today's rule first; if it says no sale, the last 24 h may still allow a
        QUIET (1x) sale. The 24-hour window never raises the size."""
        out = Night.plan(self, ind)
        self._q24note = ""
        if out or not ind:
            return out
        try:
            import nightq24 as Q
            ok, self._q24note = Q.check(ind)
        except Exception as e:
            self._q24note = "24-hour window error: %s" % e
            return out
        if not ok:
            return out
        j = dict(ind)
        j["c2"] = j["c1"]                      # not a 'main' night -> quiet size (1x)
        j["h1"], j["l1"] = j["c1"] * 2.0, j["c1"]   # passes the quiet test inside the base rule
        out = Night.plan(self, j)
        for p in out:
            p["via24"] = True
        try:
            if out and self.S.get("q24_night") != self.S.get("night"):
                self.S["q24_night"] = self.S.get("night")
                self.log("23:30 sale allowed by the 24-hour window (%s); size as a quiet night" % self._q24note)
        except Exception:
            pass
        return out

    def size_base(self, ind):
        b = Night.size_base(self, ind)
        night = self.S.get("night")
        try:
            raw = float(self.cfg.get("size_mult", 1) or 1)
            sn = self.cfg.get("size_night")
            if 0.0 < raw < 1.0 and sn and sn != night:
                put_cfg(size_mult=1.0, size_night="")          # it was for an earlier night: used up
                self.cfg = cfg()
                return b
            m = self._size_mult()
            if m < 1.0:
                if not sn:
                    put_cfg(size_night=night)                 # tonight is the night that uses it
                    self.cfg = cfg()
                b = max(C, round(round(b * m / C) * C, 3))
        except Exception as e:
            self.log("size multiplier failed, normal size used: %s" % e)
        return b

    def _topup(self, now, spot, ch, today):
        """24-Nov-2026 side by side: each side gets its extra once ITS far options are bought within 1 hour (see topupside_patch)"""
        if NV7.v7cfg().get("on"):                 # v7: the split replaces the top-up
            return NV7.v7_tick(self, now, spot, ch)
        S = self.S
        night = S.get("night")
        if not night or S.get("topup_night") == night or S.get("cut_night") == night:
            return False
        big, base = float(self.cfg.get("base_big") or 0), float(self.base)
        if big <= base + 1e-9:
            return False
        sold = [l for l in self.open_legs() if l["dir"] == "S" and l.get("kind") != "ins"]
        if not sold:
            return False
        if any(l.get("kind") == "ins" for l in self.open_legs()):
            S["topup_night"] = night
            self.log("%s no top-up tonight: crash guard insurance bought" % self.lab)
            return True
        td = S.get("topup_sides")
        if not isinstance(td, dict) or td.get("night") != night:
            td = S["topup_sides"] = {"night": night, "sides": []}
        f = big / base - 1.0
        s0 = float(S.get("sale_spot") or spot)
        changed, t_first = False, None
        for side in sorted(set(l["side"] for l in sold)):
            ss = [l for l in sold if l["side"] == side]
            t0 = min(dt.datetime.fromisoformat(l["t"]) for l in S["legs"] if l["dir"] == "S" and l.get("kind") != "ins" and l["side"] == side)
            t_first = t0 if t_first is None else min(t_first, t0)
            if side in td["sides"]:
                continue
            late = now > self._topup_deadline(t0)
            covered = all(sum(w["qty"] for w in S["legs"] if w.get("kind") == "wing" and w.get("cover") == l["id"] and not w["closed"]) >= l["qty"] - 1e-9 for l in ss)
            if late:
                td["sides"].append(side); changed = True
                if not covered:
                    self.log("%s no top-up on the %s side tonight: far options not all bought before the top-up window closed" % (self.lab, side))
                continue
            if not covered:
                continue
            td["sides"].append(side); changed = True
            groups = {}
            for l in ss:
                groups.setdefault((l["set"], l["sym"]), []).append(l)
            notes = []
            for (key, sym), ls in groups.items():
                l = ls[0]
                q = sum(x["qty"] for x in ls)
                entry = sum(x["entry"] * x["qty"] for x in ls) / q
                extra = int(q * f / C + 1e-9) * C
                if extra < C - 1e-9:
                    continue
                o = next((c for c in ch if c["sym"] == sym), None)
                if not o:
                    notes.append("%s: not in the chain" % sym); continue
                past = (spot <= l["strike"]) if l["side"] == "PE" else (spot >= l["strike"])
                d0, d1 = abs(l["strike"] - s0), abs(l["strike"] - spot)
                if past or d1 < 0.5 * d0:
                    notes.append("%s: BTC too close to the strike (%.0f now, %.0f at the sale)" % (sym, d1, d0)); continue
                if float(o.get("bid") or 0) < max(0.8 * entry, MIN_BID):
                    notes.append("%s: bid %.1f below 80 %% of %.1f or the floor" % (sym, float(o.get("bid") or 0), entry)); continue
                leg = self._open(now, spot, key, l["kind"], l["side"], o, round(extra, 3), "S", "top-up to big base %.2f" % big)
                notes.append("%s: %s %.3f" % (sym, "sold extra" if leg else "extra not filled", extra))
            self.notify("%s TOP-UP to big base %.2f (%s side)" % (self.lab, big, "put" if side == "PE" else "call"), "; ".join(notes) or "nothing to add")
        if t_first is not None and now > self._topup_deadline(t_first) and all(l["side"] in td["sides"] for l in sold):
            S["topup_night"] = night; changed = True
        return changed

    def _topup_deadline(self, t0):
        """27-Nov-2026: the top-up window ends at cfg topup_until (default 02:30 IST) after the first sale (see topup0230_patch)"""
        hh, mm = str(self.cfg.get("topup_until") or "02:30").split(":")
        d = t0.replace(hour=int(hh), minute=int(mm), second=0, microsecond=0)
        if d <= t0:
            d += dt.timedelta(days=1)
        return d

    def step(self, now, spot, ch, ind, stopped=False):
        self.cfg = cfg()
        self.ch = ch
        self._v7_ind = ind
        hm = now.hour * 100 + now.minute
        today = now.strftime("%Y-%m-%d")
        try:
            brake_open(self, now, hm, today)
        except Exception as e:
            self.log("brake open failed: %s" % e)
        if self.open_legs() and now.timestamp() > self.S["exp"] + 600:
            self._settle(now, spot) # Delta has cash-settled whatever was left at 17:30
            return True
        if self.open_legs() and self.S["night"] and today > self.S["night"] and hm >= 1720:
            return self._universal_exit(now, spot, ch)
        if self.open_legs() and self.S["exp"]:
            ch = [o for o in ch if o["exp"] == self.S["exp"]]
        if not ch:
            return False
        changed = False
        changed |= self.tp_poll(now)
        changed |= self._cut_exec(now, spot)
        if now.timestamp() < self.S["exp"] - 900:
            changed |= self._juice_exit(now, spot)
            changed |= self._caution_exit(now, spot, ind)
            changed |= self._wing_retry(now, spot)
            changed |= self._wing_release(now, spot)
        if self.S["night"] and not self.open_legs() and self.S["legs"] and not self.S.get("finished"):
            self._finish(now, "closed early (%s%s)" % ("little premium left" if self.S.get("juice_night") == self.S.get("night") else "resting buy-back at 10 pc", ", far options sold" if any(l.get("kind") == "wing" for l in self.S["legs"]) else ""))
            return True
        if 2330 <= hm <= 2358 and ind and not stopped and not self.S.get("halt") and not now.timestamp() < self.S.get("brake_block_until", 0):
            changed |= self._entries(now, spot, ch, ind, today)
        if (hm >= 2330 or hm < 600) and self.open_legs() and not stopped and not self.S.get("halt") and not now.timestamp() < self.S.get("brake_block_until", 0):
            changed |= self._topup(now, spot, ch, today)
        if (hm >= 2330 or hm < 1715) and self.open_legs() and ind:
            changed |= self._crash_guard(now, spot, ch, ind)
        if (hm >= 2330 or hm < 1530) and self.S.get("night") and ind and not stopped:
            try:
                import guard as _g
                changed |= NT.tick(self, now, spot, ch, ind, guard=_g, is_full=is_full, min_bid=MIN_BID)
            except Exception as e:
                self.log("touch strangle failed: %s" % e)
        if (hm >= 2330 or hm < 300) and self.S.get("oppf"):
            try:
                import oppfirst as OF
                changed |= OF.tick(self, now, spot, ch, ind, stopped=stopped)
            except Exception as e:
                self.log("oppfirst failed: %s" % e)
        if self.S.get("night") and any(not l["closed"] for l in self.S.get("legs", [])):
            try:
                import npair as NP                 # 6-Dec-2026: no-profit pair rule
                changed |= NP.tick(self, now, spot, stopped=stopped)
            except Exception as e:
                self.log("npair failed: %s" % e)
        if self.S.get("night"):
            try:
                import estop_live as ES            # 6-Dec-2026: exchange stop on Delta while a sold option is unprotected
                changed |= ES.tick(self, now, spot)
            except Exception as e:
                self.log("estop failed: %s" % e)
        if self.S.get("night") and (hm >= 2330 or hm < 1730):
            self._record(now, spot, ch)
        if changed:
            self.save()
        return changed

    def log_margin(self, now, spot):
        """Every minute while a sale is open: real margin blocked + unrealised loss from the Delta account (read only).
        -> logs/nightlive_margin.csv ; the night's peak goes into the night-end email."""
        import csv
        if not hasattr(self.cl, "_p"):
            return
        wb = {}
        for b in (self.cl._p("GET", "/v2/wallet/balances").get("result") or []):
            if b.get("asset_symbol") in ("USD", "USDT"):
                wb = b
        pos = [p for p in (self.cl._p("GET", "/v2/positions/margined").get("result") or [])
               if str(p.get("product_symbol", "")).startswith(OPT) and float(p.get("size") or 0)]
        f = lambda d, k: float(d.get(k) or 0)
        pm = sum(f(p, "margin") for p in pos)
        up = sum(f(p, "unrealized_pnl") for p in pos)
        bal, avail = f(wb, "balance"), f(wb, "available_balance")
        tied = bal - avail
        path = os.path.join(HOME, "logs", "nightlive_margin.csv")
        new = not os.path.exists(path)
        with open(path, "a", newline="") as fh:
            w = csv.writer(fh)
            if new:
                w.writerow(["time_ist", "spot", "positions", "position_margin_usd", "unrealised_pnl_usd", "wallet_balance", "available", "tied_up_usd", "wallet_margin_fields"])
            w.writerow([now.strftime("%Y-%m-%d %H:%M:%S"), round(spot, 1),
                        " ".join("%s:%s@%s mark %s liq %s" % (p.get("product_symbol"), p.get("size"), p.get("entry_price"), p.get("mark_price"), p.get("liquidation_price")) for p in pos),
                        round(pm, 4), round(up, 4), round(bal, 4), round(avail, 4), round(tied, 4),
                        json.dumps({k: v for k, v in wb.items() if "margin" in k or "pnl" in k})[:400]])
        try:
            brake_tick(self, now, spot, bal, up)
        except Exception as e:
            self.log("brake tick failed: %s" % e)
        pk = self.S.setdefault("peak", {})
        if tied > pk.get("tied", 0):
            pk.update(tied=round(tied, 2), margin=round(pm, 2), upnl=round(up, 2), spot=round(spot, 1), t=now.strftime("%d-%b %H:%M"))
            self.save()

    def _finish(self, now, why):
        pk = self.S.get("peak") or {}
        if pk:
            self.notify("%s margin report %s" % (self.lab, self.S.get("night")),
                        "peak money tied up %.2f USD at %s (margin %.2f, unrealised P&L %.2f, spot %.1f). Full minute log: logs/nightlive_margin.csv"
                        % (pk.get("tied", 0), pk.get("t"), pk.get("margin", 0), pk.get("upnl", 0), pk.get("spot", 0)))
        try:                                        # 25-Nov-2026: a one-night /takeprofit clears when the night ends
            if cfg().get("juice_once"):
                put_cfg(juice=float(cfg().get("juice_keep") or 0), juice_once=0)
                self.notify("%s take-profit cleared" % self.lab, "the one-night /takeprofit setting ended with the night")
        except Exception as e:
            self.log("take-profit clear failed: %s" % e)
        try:                                        # 25-Nov-2026: /caution is for one night only
            if cfg().get("caution"):
                put_cfg(caution=0)
                self.notify("%s caution switched off" % self.lab, "the night ended - /caution is OFF again")
        except Exception as e:
            self.log("caution clear failed: %s" % e)
        try:
            brake_finish(self, now)
        except Exception as e_:
            self.log("brake finish failed: %s" % e_)
        Night._finish(self, now, why)
        self.S["finished"] = self.S.get("night")
        self.S["peak"] = {}
        self.save()

    def _entries(self, now, spot, ch, ind, today):
        """same as Night._entries; the boost check counts every piece of a split sale (several strikes)"""
        S = self.S
        if S["night"] != today:
            if self.open_legs():
                return False
            S.update(night=today, fired=[], picks={}, cg={"PE": {}, "CE": {}}, full=[], jump_told=[], finished=None, plan={}, nosale={})
            S["exp"] = min([o["exp"] for o in ch if o["exp"] > now.timestamp()], default=0)
            self.save()                     # 10-Dec-2026: save the new night at once (the supervisor reads the file)
            self.log("23:30 sale check started for night %s" % today)
        if S["exp"]:
            ch = [o for o in ch if o["exp"] == S["exp"]]
        why = {}                            # 10-Dec-2026: why nothing (or a leg) was sold - shown in the decision report
        if ind["hv14"] is None or ind["hv7"] is None:
            why["all"] = "volatility (HV14/HV7) not available"
            _nosale_note(self, why)
            return False
        pk = NL.make_picks(spot, ind["hv14"], ch, S.get("full", []), far=True)
        S["picks"] = pk
        S["hv14_night"] = ind["hv14"]            # 10-Dec-2026 stage 39: moved-night cap of the MIX protection rule
        try:
            if pk.get("far"):
                self.log("far-strike picks: %s" % json.dumps(pk["far"]))
        except Exception:
            pass
        changed = False
        plan = self.plan(ind)
        if not plan:
            try:
                mv = abs(ind["c1"] / ind["c2"] - 1) * 100
                rg = (ind["h1"] - ind["l1"]) / ind["c2"] * 100
                why["all"] = ("no sale by rule: yesterday's move %.2f %% (needs 0.5 %%) and its range %.2f %% (needs %.2f %% = HV14 x 0.063)"
                              % (mv, rg, ind["hv14"] * NL.DAILY * 100))
            except Exception:
                why["all"] = "no sale by rule (quiet day)"
            if getattr(self, "_q24note", ""):
                why["all"] += "; " + self._q24note
        for p in plan:
            tag = p["key"]
            if tag in S["fired"]:
                continue
            strike = pk["%s_%s" % (p["side"].lower(), p["pk"])]
            if strike in (0, 9999999):
                why[tag] = "%s: no %s strike listed far enough" % (tag, "call" if p["side"] == "CE" else "put")
                continue
            o = find(ch, p["side"], strike)
            if not o or o["bid"] < MIN_BID or self.net_short(p["side"]) > 1e-9:
                why[tag] = "%s: %s %s bid %s below %s" % (tag, p["side"], int(strike), (o or {}).get("bid"), MIN_BID) if (not o or o["bid"] < MIN_BID) \
                    else "%s: already short that side" % tag
                continue
            S["fired"].append(tag) # one attempt per night per set, filled or not
            fm = str(cfg().get("flagmode", "off")).lower()
            self.flags = fm in ("f", "h")
            self.noflag_mult = NL.NOFLAG_MULT if fm == "h" else 1.0
            oref = None                                   # flagref: measure the flags on the old live-distance strike
            try:
                fi = (pk.get("far") or {}).get("%s_%s" % (p["side"].lower(), p["pk"]))
                if tag == "trend" and fi and fi.get("live") not in (None, 0, 9999999) and abs(fi["live"] - o["strike"]) > 1e-6:
                    oref = find(ch, p["side"], fi["live"])
            except Exception:
                oref = None
            try:
                rq, rnote = self._rich_qty(now, spot, tag, o, p["qty"], ind, ref=oref)
            except Exception as e:
                rq, rnote = p["qty"], ""
                self.log("size flags failed, normal size used: %s" % e)
            try:                                          # 7-Dec-2026 edge gauge size-up (Deribit + Delta); off unless state/night_edge.json on
                import edgehook as EH
                rq, rnote = EH.apply(self, now, tag, o, spot, rq, rnote)
            except Exception as e:
                self.log("edge gauge hook failed, size unchanged: %s" % e)
            S.setdefault("plan", {})[tag] = round(rq, 3)
            changed = True
            NV7.first_sale(self, now, spot, ch, ind, p, o, rq, rnote)
        _nosale_note(self, why)
        bq = self.boost_qty(ind)
        if bq and self.flags and S.get("rich_night") == today:
            bq = bq * S.get("rich_mult", 1.0)
        if bq and "boost" not in S["fired"]:
            t = [l for l in self.open_legs() if l["set"] == "trend" and l["kind"] == "main" and l["dir"] == "S"]
            if t:
                m = t[0]
                o = find(ch, m["side"], m["strike"])
                planned = (S.get("plan") or {}).get("trend", m["qty"])
                if o and o["iv"] * 100 >= 140 * ind["hv7"] and abs(self.net_short(m["side"])) < 1.2 * planned:
                    S["fired"].append("boost")
                    changed = True
                    self._open(now, spot, "boost", "boost", m["side"], o, round(bq, 3), "S")
        return changed

# ---------------------------------------------------------------- service
def _brake_cfg():
    d = dict(on=True, alert1=0.02, alert2=0.03, block=0.05, closeall=0.25, pause_loss=0.03, pause_from="2026-12-01", alert_every_s=1800, fx=85.0)
    try:
        d.update(json.load(open(os.path.join(HOME, "state", "night_brake.json"))))
    except Exception:
        pass
    return d


def _brake_bal(self):
    wb = {}
    for b in (self.cl._p("GET", "/v2/wallet/balances").get("result") or []):
        if b.get("asset_symbol") in ("USD", "USDT"):
            wb = b
    return float(wb.get("balance") or 0)


def brake_open(self, now, hm, today):
    """22:00-23:29: remember the wallet balance before tonight's sale (reference for the closed-loss brake)."""
    if not _brake_cfg().get("on") or not hasattr(self.cl, "_p"):
        return
    if not (2200 <= hm <= 2329) or (self.S.get("bal0") or {}).get("date") == today:
        return
    b = _brake_bal(self)
    if b > 0:
        self.S["bal0"] = {"date": today, "bal": b}
        self.save()


def brake_tick(self, now, spot, bal, up):
    """every minute while a sale is open: open-loss watch, alerts, block of new sales, 25% close-all."""
    c = _brake_cfg()
    if not c.get("on") or bal <= 0:
        return
    loss = max(0.0, -up) / bal
    B = self.S.setdefault("brake", {})
    night = self.S.get("night")
    if B.get("night") != night:
        B.clear(); B["night"] = night
    ts = now.timestamp()
    rs = lambda u: "Rs %s" % format(int(round(u * c["fx"], -2)), ",")
    def msg(tag):
        self.notify("%s BRAKE %s" % (self.lab, tag), "open loss %.1f%% of balance (%s, balance %.0f USD) | spot %.0f | /cut to reduce, /exit to close all" % (
            loss * 100, rs(-up), bal, spot))
    if loss >= c["alert1"] and not B.get("a1"):
        B["a1"] = 1; msg("watch %.0f%%" % (c["alert1"] * 100))
    if loss >= c["alert2"] and ts - B.get("last_a2", 0) >= c["alert_every_s"]:
        B["last_a2"] = ts; msg("ALERT %.0f%%" % (c["alert2"] * 100))
    if loss >= c["block"] and not B.get("blk"):
        B["blk"] = 1
        self.S["brake_block_until"] = float(self.S.get("exp") or 0)
        self.notify("%s BRAKE new sales BLOCKED" % self.lab, "open loss %.1f%% >= %.0f%%: no new sales or top-ups tonight. Closing, hedge, take-profit and /cut still work." % (loss * 100, c["block"] * 100))
    if loss >= c["closeall"] and not B.get("ca"):
        B["ca"] = 1
        self.notify("%s BRAKE CLOSING ALL" % self.lab, "open loss %.1f%% >= %.0f%%: closing every leg now" % (loss * 100, c["closeall"] * 100))
        self._close_all(now, spot, self.ch, "STOP", "stopped by the %.0f%% loss brake" % (c["closeall"] * 100))
    self.save()


def brake_finish(self, now):
    """night over: if the closed loss is at or above pause_loss, pause the next night's sale (/resume to restart)."""
    c = _brake_cfg()
    night = self.S.get("night")
    if not c.get("on") or not night or self.S.get("brake_fin") == night or not hasattr(self.cl, "_p"):
        return
    self.S["brake_fin"] = night
    b0 = self.S.get("bal0") or {}
    if b0.get("date") != night or not b0.get("bal"):
        return
    loss = (float(b0["bal"]) - _brake_bal(self)) / float(b0["bal"])
    self.log("brake: night %s closed loss %.2f%% of balance %.0f" % (night, loss * 100, b0["bal"]))
    if str(night) >= str(c["pause_from"]) and loss >= c["pause_loss"]:
        import control as _ctl
        _ctl.set_state(SID, "paused")
        self.notify("%s BRAKE next night PAUSED" % self.lab, "night %s closed loss %.1f%% >= %.0f%% of balance. The next 23:30 sale is paused. Send /resume in Telegram to sell again." % (night, loss * 100, c["pause_loss"] * 100))


def stopped_reminder(now, state, stopf_exists, armed, reminded):
    """24-Nov-2026 c08: text of a 'sales are stopped' reminder due now (22:30 and 23:10 IST), else None. Each slot once per day."""
    hm = now.hour * 100 + now.minute
    if not (2230 <= hm <= 2328):
        return None
    why = []
    if state != "running":
        why.append("state is %s (after /exit or /pause)" % state)
    if stopf_exists:
        why.append("the STOP file exists")
    if not armed:
        why.append("the bot is not armed")
    if not why:
        return None
    slot = "%s-%d" % (now.strftime("%Y%m%d"), 0 if hm < 2310 else 1)
    if slot in reminded:
        return None
    reminded.add(slot)
    return "Tonight's 23:30 sale will NOT happen: " + "; ".join(why) + ". Send /resume in Telegram (then /status) before 23:30."

def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", nargs=2, metavar=("ACCT", "BASE"))
    ap.add_argument("--disarm", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--clear-halt", action="store_true")
    ap.add_argument("--client", choices=("live", "paper"))
    ap.add_argument("--rule", choices=("v4asl", "v5asl"))
    ap.add_argument("--wing", type=float, metavar="PCT", help="always-on hedge: far option PCT %% beyond every sold strike; 0 = off")
    ap.add_argument("--juice", type=float, metavar="PCT", help="close the night when at most PCT %% of the night's premium is left to earn; 0 = off")
    a = ap.parse_args()
    if a.rule:
        try:
            d_ = json.load(open(os.path.join(HOME, "state", "night_%s.json" % SID)))
            busy = any(not l.get("closed") for l in d_.get("legs", []))
        except Exception:
            busy = False
        if busy:
            print("REFUSED: a night position is open - change the rule after it is closed"); return
        print("rule:", put_cfg(rule=a.rule), "(now restart: sudo systemctl restart nightlive)"); return
    if a.juice is not None:
        if not (a.juice == 0 or 2 <= a.juice <= 40):
            print("REFUSED: give 0 (off) or a percent between 2 and 40"); return
        print("little-premium-left exit:", put_cfg(juice=round(a.juice / 100.0, 4)), "(used at once; no restart needed)"); return
    if a.wing is not None:
        if not (a.wing == 0 or 1 <= a.wing <= 15):
            print("REFUSED: give 0 (off) or a percent between 1 and 15"); return
        print("hedge:", put_cfg(wing=round(a.wing / 100.0, 4)), "(used from the next sale; no restart needed)"); return
    if a.arm:
        v = put_cfg(armed=True, acct=a.arm[0].lower(), base=float(a.arm[1]), client=a.client or cfg()["client"])
        print("ARMED:", v); return
    if a.disarm:
        print("DISARMED:", put_cfg(armed=False)); return
    if a.client:
        print("client:", put_cfg(client=a.client)); return
    if a.clear_halt:
        p = os.path.join(HOME, "state", "night_%s.json" % SID)
        d = json.load(open(p)); d["halt"] = None
        json.dump(d, open(p + ".tmp", "w")); os.replace(p + ".tmp", p)
        print("halt cleared (restart the service: sudo systemctl restart nightlive)"); return
    if a.status:
        v = cfg(); print("cfg:", v)
        try:
            print("state:", json.load(open(os.path.join(HOME, "state", "night_%s.json" % SID))))
        except Exception:
            print("state: none yet")
        return
    os.makedirs(os.path.join(HOME, "logs"), exist_ok=True)
    log.setLevel(logging.INFO)
    h = RotatingFileHandler(os.path.join(HOME, "logs", "nightlive.log"), maxBytes=2_000_000, backupCount=5)
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(h)
    from dotenv import load_dotenv
    load_dotenv(os.path.join(HOME, ".env"))
    import bot as B, control, liveorders as LO, nightbot as NB
    B.MODE = "LIVE"
    nf = B.Notifier()

    def notify(s, b=""):
        log.info("%s | %s", s, b.replace("\n", " | "))
        nf.send("NIGHT " + s, b)
    c0 = cfg()
    client = LO.Paper() if c0["client"] == "paper" else LO.Live(c0["acct"])
    n = LiveNight(client, c0["base"], notify, log.info)
    feed = NB.Feed()
    notify("%s service started" % n.lab, "account %s, base %.3f BTC, client %s, armed %s, rules %s, hedge %s" % (c0["acct"], c0["base"], c0["client"], c0["armed"], c0.get("rule", "v4asl"),
                                                       ("far option %.1f %% beyond every sale" % (c0["wing"] * 100)) if c0.get("wing") else "off"))
    n.check_books("start")
    ind, ind_t, last_chk, fails = None, 0, 0, 0
    reminded = set()
    while True:
        try:
            now_ts = time.time()
            now = dt.datetime.fromtimestamp(now_ts, IST)
            hm = now.hour * 100 + now.minute
            in_window = 2315 <= hm <= 2358
            ctl = control.get(SID)
            try:
                _r = stopped_reminder(now, ctl["state"], os.path.exists(STOPF), cfg()["armed"], reminded)
                if _r:
                    notify("%s SALES STOPPED" % n.lab, _r)
            except Exception as e:
                log.warning("reminder failed: %s", e)
            if os.path.exists(KILLF):                 # 7-Dec-2026 /killv7: buy back everything now, sales already stopped
                try:
                    os.remove(KILLF)
                except Exception:
                    pass
                if n.open_legs():
                    n.cfg = cfg()
                    n.squareoff(now, feed.spot(), feed.chain(n.S["exp"] or next_expiry_ts(now_ts)))
                left = n.open_legs()
                notify("%s KILLV7 done" % n.lab, ("everything is closed" if not left else "%d leg(s) still open - the bot keeps buying back every few seconds" % len(left))
                       + ". Sales stay OFF until /resume.")
            if not (in_window or n.open_legs()):
                wait = 30
            else:
                spot = feed.spot()
                if not ind or now_ts - ind_t >= (60 if in_window else 900):
                    ind, ind_t = indicators(feed.candles(now_ts), now_ts), now_ts
                    if ind is not None and in_window:   # stage 37: last-24-hour window
                        try:
                            import nightq24 as _q24
                            ind["w24"] = _q24.window(feed, now_ts)
                        except Exception as e:
                            ind["w24"] = None
                            log.warning("24-hour window not available: %s", e)
                    if ind is not None and str(cfg().get("flagmode", "off")).lower() in ("f", "h"):
                        try:
                            ind["rsi4h"] = feed.rsi4h(now_ts)
                        except Exception as e:
                            ind["rsi4h"] = None
                            log.warning("4h RSI not available: %s", e)
                exp_ts = (n.S["exp"] if n.open_legs() and n.S["exp"] else 0) or next_expiry_ts(now_ts)
                ch = feed.chain(exp_ts)
                n.cfg = cfg()
                if ctl["state"] == "stopped" and n.open_legs():
                    n.squareoff(now, spot, ch)
                else:
                    n.step(now, spot, ch, ind, os.path.exists(STOPF) or ctl["state"] != "running" or not cfg()["armed"])
                wait = 5 if in_window else 20
            if n.open_legs() and time.time() - last_chk > 60:
                last_chk = time.time()
                n.check_books("minute check")
                try:
                    n.log_margin(dt.datetime.now(IST), feed.spot())
                except Exception as e:
                    log.warning("margin log failed: %s", e)
            fails = 0
        except Exception as e:
            fails += 1
            log.exception("tick failed (%d): %s", fails, e)
            if fails == 5:
                notify("%s ERROR" % n.lab, "5 failures in a row: %s" % e)
            wait = min(60, 5 * fails)
        _t_end = time.time() + wait                  # 7-Dec-2026: wake at once for /killv7
        while time.time() < _t_end and not os.path.exists(KILLF):
            time.sleep(0.5)

# ---- refusefix (24-Nov-2026): a strike the exchange refuses counts as a failed try; one message lists them -------------
def _refused_note(self, sym, side, n, price, why):
    if not hasattr(self, "_refused"):
        self._refused = []
    self._refused.append((sym, side, int(n), price, why[:200]))
    self.log("strike refused by Delta: %s %s %s @ %s: %s" % (side, sym, n, price, why[:200]))


def _flush_refused(self):
    items, self._refused = getattr(self, "_refused", []), []
    if not items:
        return
    seen = getattr(self, "_refused_seen", None)
    if seen is None:
        seen = self._refused_seen = set()
    night = self.S.get("exp")
    new, done = [], set()
    for sym, side, n, price, why in items:
        k = (night, sym, why[:60])
        if k in seen or k in done:
            continue
        done.add(k); new.append((sym, side, n, price, why))
    seen |= done
    if new:
        self.notify("%s STRIKE REFUSED by Delta" % self.lab,
                    "Delta refused new orders on %d strike(s); the bot moved on to the next strikes as set.\n%s" % (
                        len(new), "\n".join("%s %s %d contracts @ %s: %s" % (s, sd, n, p, w) for s, sd, n, p, w in new)))


def _wrap_flush(name):
    orig = getattr(LiveNight, name, None)
    if orig is None or getattr(orig, "_rf", False):
        return

    def wrapped(self, *a, **k):
        self._refused = []
        try:
            return orig(self, *a, **k)
        finally:
            self._flush_refused()
    wrapped._rf = True
    wrapped.__name__ = name
    setattr(LiveNight, name, wrapped)


LiveNight._refused_note = _refused_note
LiveNight._flush_refused = _flush_refused
for _n in ("_buy_wings", "sell_smart", "buy_insurance"):
    _wrap_flush(_n)


if __name__ == "__main__":
    main()
