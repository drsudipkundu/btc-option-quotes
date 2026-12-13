"""Ladder CE leg (1-Nov-2026): the v9 CALL v3 call rules (Tradetron template 999071810) for the server ladders,
every call SALE done by Smart Sell (ssjob.py). Paper by default; the same class runs live (ladderlive.py).

Rules (as live v9 CALL v3 after 21-Oct-2026):
 COVERED CALL  from 17:35 IST (till midnight) when no call is open: strike = next-day CE with delta nearest 0.03,
               only if strike > BTC x 1.05; qty = contracts of held lots whose sell target >= strike (min 1).
 EXTRA CALL    17:35-17:50, only if yesterday's daily close <= SMA100: qty = min(2 x covered sold, 0.3 BTC), same strike.
 EXTRA STOPS   BTC >= strike x 1.05 -> buy back the extra (stop 1). (The x1.06 hard stop of Tradetron exists for missed
               ticks; here stop 1 is checked every tick and retried until done, so it covers that case.)
 NO-NAKED      every tick: covered calls open above the lots still covered -> buy back the excess (lot by lot).
 17:20-17:30   on expiry day: buy back everything still open.
 EXPIRY        anything still open after 17:30 (bot was down) settles at intrinsic value (paper) / is left to Delta (live).
Sale retries: if a sale could not start or sold nothing, it is tried again every 30 min until midnight (max 3 tries)."""
import os, json, csv, time, math, datetime as dt
import ssjob
from nightlogic import fee as opt_fee, next_expiry_ts, OI_CAP_USD, OI_FULL_FRAC

HOME = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
UTC = dt.timezone.utc
C = 0.001
CP = dict(delta=0.03, min_otm=1.05, xmul=2.0, xmax_btc=0.3, stop1=1.05, sale_from=1735, x_until=1750,
          bb_from=1720, floor=1.0, retry_s=1800, max_tries=3, bb_cap=1.5, stop_cap=3.0, ue_cap=3.0,
          mcheck=True, fall=0.40, gap_ref=0.0075, opt_im=1.0, fut_im=1.0)  # margin check (6-Nov-2026)
CP.update(split_n=0, otm2=1.06, x2_until=1755)   # split_n 0 = no split (v9..v13 unchanged)
# per-ladder overrides: v15 = extra 5x of covered (cap 0.3 BTC), first 2x at the normal strike, the rest >= 6 % out
CP.update(dx_level=0.0, dx_arm=0.02, dx_live=0)   # decay buy-back: dx_level 0 = off (v9..v13 unchanged)
DX_TICK = 0.1
PARAMS_BY_KEY = {"lv15": dict(split_n=2, otm2=1.06, xmul=5.0, xmax_btc=0.3, x2_until=1755, dx_level=0.97, dx_arm=0.02)}
COLS = ["time_ist", "mode", "event", "kind", "symbol", "strike", "contracts", "price", "fee_usd", "pnl_usd", "note"]

def chain_with_delta(exp_ts, public=None):
    """next-expiry BTC calls with bid/ask/mark/delta. public(path, params) -> json (delta_api.public by default)."""
    if public is None:
        import delta_api
        public = delta_api.public
    date = dt.datetime.fromtimestamp(exp_ts, UTC).strftime("%d-%m-%Y")
    res = public("/v2/tickers", {"contract_types": "call_options", "underlying_asset_symbols": "BTC", "expiry_date": date})["result"]
    out = []
    f = lambda x: float(x) if x not in (None, "") else 0.0
    for t in res:
        p = str(t.get("symbol", "")).split("-")
        if len(p) != 4 or p[0] != "C":
            continue
        q, g = t.get("quotes") or {}, t.get("greeks") or {}
        out.append(dict(sym=t["symbol"], typ="CE", strike=float(p[2]), exp=exp_ts, bid=f(q.get("best_bid")),
                        ask=f(q.get("best_ask")), mark=f(t.get("mark_price")), delta=f(g.get("delta")),
                        ro=bool(t.get("oi_reduce_only_mode")) or f(t.get("oi_value_usd")) >= OI_CAP_USD * OI_FULL_FRAC))
    return out

class CallLeg:
    def __init__(self, key, notify=None, log=None, mode="paper", ex=None, home=HOME, public=None, params=None):
        self.key, self.mode, self.home = key, mode, home
        self.notify = notify or (lambda s, b="": None)
        self.log = log or (lambda *a: None)
        self.ex = ex or ssjob.PaperExec()
        self.public = public
        self.P = dict(CP, **(params if params is not None else PARAMS_BY_KEY.get(key, {})))
        tag = key if mode == "paper" else "live_" + key
        self.state_f = os.path.join(home, "state", "calls_%s.json" % tag)
        self.csv_f = os.path.join(home, "logs", "calls_%s.csv" % tag)
        self.S = dict(pos=[], job=None, tries={}, last_try=0, total_pnl=0.0, day_close=None, day_close_t=0,
                      x_done_day=None, sold_day=None)
        try:
            self.S.update(json.load(open(self.state_f)))
        except Exception:
            pass
        self._ch, self._ch_t = [], 0

    def _settings(self):
        """edit ~/deltabot/call_settings.json (e.g. {"lv15": {"xmul": 5, "xmax_btc": 0.3}}) - read again when the file changes, no restart"""
        f = os.path.join(self.home, "call_settings.json")
        try:
            mt = os.path.getmtime(f)
            if mt == getattr(self, "_set_mt", None):
                return
            self._set_mt = mt
            ov = json.load(open(f)).get(self.key) or {}
            self.P.update({k: float(v) for k, v in ov.items() if k in ("xmul", "xmax_btc", "split_n", "otm2", "x2_until", "dx_arm", "dx_level", "dx_live")})
        except FileNotFoundError:
            pass
        except Exception as e:
            self.log("%s call_settings.json problem: %s" % (self.key, e))

    # ---------------------------------------------------------------- bookkeeping
    def save(self):
        os.makedirs(os.path.dirname(self.state_f), exist_ok=True)
        json.dump(self.S, open(self.state_f + ".tmp", "w"))
        os.replace(self.state_f + ".tmp", self.state_f)

    def row(self, now, event, kind, sym, k, c, price, f, pnl, note=""):
        os.makedirs(os.path.dirname(self.csv_f), exist_ok=True)
        new = not os.path.exists(self.csv_f)
        with open(self.csv_f, "a", newline="") as fh:
            w = csv.writer(fh)
            if new:
                w.writerow(COLS)
            w.writerow([now.strftime("%Y-%m-%d %H:%M:%S"), self.mode.upper(), event, kind, sym, k, c, round(price, 2),
                        round(f or 0, 4), round(pnl, 4), note])

    def open_c(self, kind=None):
        return sum(p["c"] for p in self.S["pos"] if kind is None or p["kind"] == kind)

    def pending(self):
        return bool(self.S["job"]) or bool(self.S["pos"])

    def expected_positions(self):
        out = {}
        for p in self.S["pos"]:
            out[p["sym"]] = out.get(p["sym"], 0) - p["c"]
        return {k: v for k, v in out.items() if v}

    # ---------------------------------------------------------------- market data
    def chain(self, exp_ts, ts, every=20):
        if not self._ch or ts - self._ch_t >= every or (self._ch and self._ch[0]["exp"] != exp_ts):
            self._ch, self._ch_t = chain_with_delta(exp_ts, self.public), ts
        return self._ch

    def prev_close(self, feed, ts):
        if self.S.get("day_close") is None or ts - self.S.get("day_close_t", 0) > 3600:
            day0 = int(ts // 86400) * 86400
            cd = [x for x in feed.candles("1d", day0 - 5 * 86400, ts) if x["time"] < day0]
            if cd:
                self.S["day_close"], self.S["day_close_t"] = float(cd[-1]["close"]), ts
        return self.S.get("day_close")

    @staticmethod
    def covered(ladder, k):
        if not ladder.active:
            return 0
        return sum(l["c"] for l in ladder.lots if ladder.sell_price(l) >= k - 1e-9)

    # ---------------------------------------------------------------- buys (closing)
    def _buy_back(self, now, spot, p, n, why, cap):
        self._dx_cancel(now, spot, p)
        n = min(int(n), p["c"])
        if n <= 0:
            self.S["pos"] = [x for x in self.S["pos"] if x["c"] > 0]
            return 0
        o = next((x for x in self._ch if x["sym"] == p["sym"]), None) or dict(sym=p["sym"], ask=0, mark=0, strike=p["k"])
        fills = self.ex.buy(o, int(n), cap)
        got = 0
        for q, px, fe in fills:
            if q <= 0:
                continue
            q = min(q, p["c"])
            f_out = fe if fe is not None else opt_fee(spot, px, q * C)
            share = q / p["c"]
            f_in = p["fee"] * share
            pnl = (p["entry"] - px) * q * C - f_in - f_out
            p["fee"] -= f_in
            p["c"] -= q
            got += q
            self.S["total_pnl"] += pnl
            self.row(now, "BUYBACK-" + why, p["kind"], p["sym"], p["k"], q, px, f_out, pnl,
                     "sold @ %.1f" % p["entry"])
            self.notify("%s call %s: bought back %d %s @ %.1f" % (self.key, why, q, p["sym"], px), "P&L %.2f USD" % pnl)
        self.S["pos"] = [x for x in self.S["pos"] if x["c"] > 0]
        return got

    def _settle(self, now, spot):
        for p in self.S["pos"]:
            intr = max(0.0, spot - p["k"])
            pnl = (p["entry"] - intr) * p["c"] * C - p["fee"]
            self.S["total_pnl"] += pnl
            self.row(now, "SETTLE", p["kind"], p["sym"], p["k"], p["c"], intr, 0, pnl, "expired while open (settled at intrinsic)")
        self.S["pos"] = []

    # ---------------------------------------------------------------- decay buy-back (11-Nov-2026)
    def _dx_limit(self, p):
        return max(DX_TICK, round(math.floor(p["entry"] * (1 - self.P["dx_level"]) / DX_TICK + 1e-9) * DX_TICK, 2))

    def _dx_apply(self, now, spot, p, q, px, fe):
        q = min(int(q), p["c"])
        if q <= 0:
            return 0
        f_out = fe if fe is not None else opt_fee(spot, px, q * C)
        f_in = p["fee"] * q / p["c"]
        pnl = (p["entry"] - px) * q * C - f_in - f_out
        p["fee"] -= f_in
        p["c"] -= q
        self.S["total_pnl"] += pnl
        self.row(now, "BUYBACK-DECAY", p["kind"], p["sym"], p["k"], q, px, f_out, pnl,
                 "sold @ %.1f; resting buy-back at %.0f %% decay" % (p["entry"], self.P["dx_level"] * 100))
        self.notify("%s call DECAY: bought back %d %s @ %.1f" % (self.key, q, p["sym"], px), "P&L %.2f USD" % pnl)
        return q

    def _dx_cancel(self, now, spot, p):
        """live: take the resting buy-back order away before any other buy on this position (books what it filled)."""
        oid = p.pop("dx_oid", None)
        done = p.pop("dx_of", 0)
        if not oid:
            return
        try:
            self.ex.cl.cancel(oid, p["sym"])
        except Exception:
            pass
        try:
            r = self.ex.cl.order(oid)
            if r["filled"] > done:
                self._dx_apply(now, spot, p, r["filled"] - done, r["avg"] or self._dx_limit(p), r["fee"] if not done else None)
        except Exception as e:
            self.log("%s decay order %s could not be read after cancel: %s" % (self.key, oid, e))

    def _dx_live(self, now, spot, p, lim):
        cl = self.ex.cl
        oid = p.get("dx_oid")
        if oid:
            try:
                r = cl.order(oid)
            except Exception as e:
                self.log("%s decay order %s could not be read: %s" % (self.key, oid, e))
                return False
            done, ch = p.get("dx_of", 0), False
            if r["filled"] > done:
                self._dx_apply(now, spot, p, r["filled"] - done, r["avg"] or lim, r["fee"] if not done else None)
                p["dx_of"], ch = r["filled"], True
            if r["state"] in ("cancelled", "rejected", "closed"):
                p.pop("dx_oid", None)
                p.pop("dx_of", None)
                ch = True
            return ch
        if p["c"] < 1 or time.time() - p.get("dx_try", 0) < 300:
            return False
        try:
            self.ex.check(p["sym"], "buy", int(p["c"]), True)
            r = cl.place(p["sym"], "buy", int(p["c"]), lim, True, "dx%d" % (int(time.time() * 10) % 10 ** 9))
            p["dx_oid"], p["dx_of"] = r["id"], 0
            self.row(now, "DECAY-ORDER", p["kind"], p["sym"], p["k"], p["c"], lim, 0, 0, "resting reduce-only buy placed")
        except Exception as e:
            p["dx_try"] = time.time()
            self.log("%s decay order not placed (%s) - tried again in 5 min" % (self.key, e))
        return True

    def _dx(self, now, now_ts, mark, ch):
        """arm when BTC is dx_arm above the price at the sale; then a resting buy-back at (1 - dx_level) x sale price."""
        P, changed = self.P, False
        used = self.__dict__.setdefault("_dx_used", {})
        for p in list(self.S["pos"]):
            s0 = p.get("s0")
            if not s0 or p["c"] <= 0:
                continue
            lim = self._dx_limit(p)
            if not p.get("dx_arm"):
                if mark < s0 * (1 + P["dx_arm"]):
                    continue
                p["dx_arm"], changed = now_ts, True
                self.row(now, "DECAY-ARMED", p["kind"], p["sym"], p["k"], p["c"], lim, 0, 0,
                         "BTC %.0f is %.1f %% above %.0f at the sale; resting buy-back at %.1f (sold @ %.1f)" % (
                             mark, (mark / s0 - 1) * 100, s0, lim, p["entry"]))
                self.log("%s call: decay buy-back armed %s x%d at %.1f" % (self.key, p["sym"], p["c"], lim))
            if self.mode != "paper":
                if P.get("dx_live") and hasattr(self.ex, "cl"):
                    changed = self._dx_live(now, mark, p, lim) or changed
                continue
            o = next((x for x in ch if x["sym"] == p["sym"]), None)
            if o and 0 < o["ask"] <= lim + 1e-9:
                q = p["c"]
                if hasattr(self.ex, "book"):
                    try:
                        _, asks = self.ex.book(p["sym"])
                        u = used.get(p["sym"], [0, 0])
                        took = u[0] if now_ts - u[1] < 180 else 0      # size already taken from this ask in the last 3 min
                        q = min(q, sum(int(z) for a, z in asks if a <= lim + 1e-9) - took)
                    except Exception:
                        q = 0
                if q > 0:
                    u = used.get(p["sym"], [0, 0])
                    used[p["sym"]] = [(u[0] if now_ts - u[1] < 180 else 0) + q, now_ts]
                    self._dx_apply(now, mark, p, q, lim, None)
                    changed = True
        self.S["pos"] = [x for x in self.S["pos"] if x["c"] > 0]
        return changed

    # ---------------------------------------------------------------- one tick
    def tick(self, ladder, feed, sma, now_ts, bid, ask, mark):
        now = dt.datetime.fromtimestamp(now_ts, IST)
        hm = now.hour * 100 + now.minute
        self._settings()
        P, S = self.P, self.S
        changed = False
        # 1) positions: expiry / 17:20 buy-back / stops / no-naked
        if S["pos"]:
            exp = S["pos"][0]["exp"]
            ch = self.chain(exp, now_ts)
            if now_ts >= exp:
                if self.mode == "paper":
                    self._settle(now, mark)
                else:
                    self.notify("%s LIVE call expired while open" % self.key, "check the account - Delta settles it")
                    self.row(now, "EXPIRED", "-", "-", 0, self.open_c(), 0, 0, 0, "live: left to exchange settlement")
                    S["pos"] = []
                changed = True
            elif now_ts >= exp - 600 and hm >= P["bb_from"]:
                for p in list(S["pos"]):
                    self._buy_back(now, mark, p, p["c"], "1720", P["ue_cap"])
                changed = True
            else:
                for p in [x for x in S["pos"] if x["kind"] == "x"]:
                    if mark >= p["k"] * P["stop1"]:
                        self._buy_back(now, mark, p, p["c"], "STOP1", P["stop_cap"])
                        changed = True
                cov = sorted([x for x in S["pos"] if x["kind"] == "cov"], key=lambda x: x["k"])
                if cov:
                    still = self.covered(ladder, cov[0]["k"])
                    excess = self.open_c("cov") - still
                    for p in cov:
                        if excess <= 0:
                            break
                        n = min(excess, p["c"])
                        excess -= self._buy_back(now, mark, p, n, "LOT", P["bb_cap"]) or 0
                        changed = True
                if P.get("dx_level"):
                    changed = self._dx(now, now_ts, mark, ch) or changed
        # 1b) a pending second part of the extra (after a restart between the two jobs)
        if not S["job"] and S.get("x2"):
            self._start_x2(now, mark, ladder, now_ts, hm)
            changed = True
        # 2) a running Smart Sell job
        if S["job"]:
            J = S["job"]
            ch = self.chain(J["exp"], now_ts, every=5)
            if ssjob.run_job(J, ch, now_ts, self.ex):
                self._job_done(now, mark, J, ladder, feed, sma, now_ts, hm)
            changed = True
        # 3) start a new covered sale
        elif not S["pos"] and hm >= P["sale_from"] and ladder.active and ladder.lots:
            day = now.strftime("%Y-%m-%d")
            tries = S["tries"].get(day, 0)
            if S.get("sold_day") != day and tries < P["max_tries"] and now_ts - S.get("last_try", 0) >= P["retry_s"]:
                S["last_try"] = now_ts
                exp = next_expiry_ts(now_ts)
                ch = self.chain(exp, now_ts)
                cands = [o for o in ch if o["delta"] > 0 and not o["ro"]]
                if cands:
                    o = min(cands, key=lambda x: abs(x["delta"] - P["delta"]))
                    c = self.covered(ladder, o["strike"])
                    c = self._mcap(c, ladder, mark, "covered")
                    if o["strike"] > mark * P["min_otm"] and c >= 1:
                        S["tries"] = {day: tries + 1}
                        S["job"] = ssjob.new_job("cov", "CE", o, c, ch, now_ts, P["floor"], "covered; delta %.3f" % o["delta"])
                        self.log("%s call: covered sale started %s x%d" % (self.key, o["sym"], c))
                        if ssjob.run_job(S["job"], ch, now_ts, self.ex):
                            self._job_done(now, mark, S["job"], ladder, feed, sma, now_ts, hm)
                changed = True
        if changed:
            self.save()
        return changed

    def _mcap(self, want, ladder, mark, what):
        """Live only: cap a call sale so the ladder keeps money for its buys on a P['fall'] drop."""
        P = self.P
        if want < 1 or not P.get("mcheck") or self.mode == "paper" or not hasattr(self.ex, "cl"):
            return want
        try:
            bal = {b["asset"]: b for b in self.ex.cl.balance()}
            avail = float(bal.get("USD", {}).get("avail", 0))
            held = int(ladder.held())
            try:
                cap_c = int(ladder.brake + ladder.entry_c)
            except Exception:
                cap_c = 280
            n_lots = int(P["fall"] / P["gap_ref"])
            fall_c = max(0, min(n_lots * 4, cap_c - held))          # contracts the ladder may still buy
            reserve = fall_c * C * mark * (1 - P["fall"] / 2) * P["fut_im"]
            per = mark * C * P["opt_im"]
            room = int(max(0.0, avail - reserve) / per) if per > 0 else 0
        except Exception as e:
            self.log("%s call margin check failed (%s) - no %s sale" % (self.key, e, what))
            return 0
        if room < want:
            self.notify("%s call %s reduced %d -> %d (margin)" % (self.key, what, want, max(room, 0)),
                        "available %.0f USD, ladder reserve %.0f USD for a %d %% fall, %.1f USD margin per contract" % (
                            avail, reserve, int(P["fall"] * 100), per))
            self.log("%s call %s reduced %d -> %d (avail %.0f, reserve %.0f)" % (self.key, what, want, room, avail, reserve))
        return max(0, min(want, room))

    def _job_done(self, now, spot, J, ladder, feed, sma, now_ts, hm):
        S, P = self.S, self.P
        S["job"] = None
        kind = "cov" if J["key"] == "cov" else "x"
        sold, main_k = 0, None
        by = {}
        for f in J["fills"]:
            a = by.setdefault(f["sym"], dict(sym=f["sym"], k=f["strike"], c=0, val=0.0, fee=0.0, ref=f["ref"], walk=f["walk"]))
            a["c"] += f["c"]
            a["val"] += f["c"] * f["price"]
            a["fee"] += f["fee"] if f["fee"] is not None else opt_fee(spot, f["price"], f["c"] * C)
        for a in by.values():
            avg = a["val"] / a["c"]
            S["pos"].append(dict(sym=a["sym"], k=a["k"], kind=kind, c=a["c"], entry=avg, fee=a["fee"], exp=J["exp"], s0=spot))
            self.row(now, "SELL", kind, a["sym"], a["k"], a["c"], avg, a["fee"], 0.0,
                     "smart sell; start bid %.1f walk-away %.1f; %s" % (a["ref"], a["walk"], J["note"]))
            self.notify("%s call SOLD %d %s @ %.1f (%s, smart sell)" % (self.key, a["c"], a["sym"], avg, kind), J["note"])
            sold += a["c"]
            if main_k is None or a["c"] > by.get(main_k, {}).get("c", 0):
                main_k = a["sym"]
        if J["left"] > 0:
            self.row(now, "SKIP", kind, "", 0, J["left"], 0, 0, 0, "sold %d of %d (walk-away price / thin book)" % (J["want"] - J["left"], J["want"]))
        if kind == "cov" and sold:
            S["sold_day"] = now.strftime("%Y-%m-%d")
            pc = self.prev_close(feed, now_ts)
            if hm < P["x_until"] and sma and pc is not None and pc <= sma:
                xn = min(int(P["xmul"] * sold), int(round(P["xmax_btc"] / C)))
                xn = self._mcap(xn, ladder, spot, "extra")
                ch = self.chain(J["exp"], now_ts, every=0)
                o = next((x for x in ch if x["sym"] == main_k), None)
                n2 = 0
                if P.get("split_n") and xn > int(P["split_n"] * sold):
                    n2 = xn - int(P["split_n"] * sold)
                    xn = int(P["split_n"] * sold)
                if o and xn >= 1:
                    if n2 >= 1:
                        S["x2"] = dict(n=n2, exp=J["exp"])
                    S["job"] = ssjob.new_job("x", "CE", o, xn, ch, now_ts, P["floor"],
                                             "extra x%.0f (close %.0f <= SMA100 %.0f)%s" % (P["xmul"], pc, sma, (", first %d" % xn) if n2 else ""))
                    if ssjob.run_job(S["job"], ch, now_ts, self.ex):
                        self._job_done(now, spot, S["job"], ladder, feed, sma, now_ts, hm)
        if J["key"] == "x" and S.get("x2") and not S["job"]:
            self._start_x2(now, spot, ladder, now_ts, hm)

    def _start_x2(self, now, spot, ladder, now_ts, hm):
        """second part of the extra: lowest listed strike above spot x otm2 (6 %); skipped when none / no bid / too late."""
        S, P = self.S, self.P
        x2 = S.pop("x2", None)
        if not x2:
            return
        if now_ts >= x2["exp"] or hm >= P["x2_until"]:
            self.row(now, "SKIP", "x2", "", 0, x2["n"], 0, 0, 0, "second part of the extra not started (too late)")
            return
        ch = self.chain(x2["exp"], now_ts, every=0)
        c = sorted([o for o in ch if o["delta"] > 0 and not o["ro"] and o["strike"] > spot * P["otm2"]], key=lambda o: o["strike"])
        if not c:
            self.row(now, "SKIP", "x2", "", 0, x2["n"], 0, 0, 0, "no listed strike above %.0f (BTC x %.2f)" % (spot * P["otm2"], P["otm2"]))
            self.notify("%s call extra part 2 skipped" % self.key, "no strike above BTC x %.2f" % P["otm2"])
            return
        o = c[0]
        S["job"] = ssjob.new_job("x2", "CE", o, x2["n"], ch, now_ts, P["floor"], "extra part 2 (>= %.0f%% out); delta %.3f" % ((P["otm2"] - 1) * 100, o["delta"]))
        self.log("%s call: extra part 2 started %s x%d" % (self.key, o["sym"], x2["n"]))
        if ssjob.run_job(S["job"], ch, now_ts, self.ex):
            self._job_done(now, spot, S["job"], ladder, feed=None, sma=None, now_ts=now_ts, hm=hm)

    # ---------------------------------------------------------------- stop button
    def close_all(self, now_ts, mark, why="STOP"):
        now = dt.datetime.fromtimestamp(now_ts, IST)
        if self.S["job"]:
            self.S["job"] = None
        if self.S["pos"]:
            self.chain(self.S["pos"][0]["exp"], now_ts, every=0)
            for p in list(self.S["pos"]):
                self._buy_back(now, mark, p, p["c"], why, self.P["ue_cap"])
        self.save()

    def status(self):
        S = self.S
        return dict(open=[(p["sym"], p["kind"], p["c"], round(p["entry"], 1)) for p in S["pos"]],
                    job=(S["job"] or {}).get("key"), total_pnl=round(S["total_pnl"], 2))

# ---------------------------------------------------------------- hook for the paper ladder bots
_LEGS = {}

def tick_for(bot_obj, key, now_ts, bid, ask, mark):
    """called at the end of every paper ladder step (bot.py / variants.py patch)."""
    leg = _LEGS.get(key)
    if leg is None:
        n = getattr(bot_obj, "n", None)
        leg = _LEGS[key] = CallLeg(key, notify=(lambda s, b="": n.send("CALL " + s, b, bulk=True)) if n else None)
    leg.tick(bot_obj.ladder, bot_obj.feed, bot_obj.sma, now_ts, bid, ask, mark)
    return leg

def squareoff_for(key, now_ts, mark):
    leg = _LEGS.get(key)
    if leg:
        leg.close_all(now_ts, mark)
