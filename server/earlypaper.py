#!/usr/bin/env python3
"""earlypaper - PAPER ONLY (24-Dec-2026, Sudip 15:48 "Deploy the paper copy").
Idea under watch: the EARLY TREND LEG.  When BTC touches a strike the night sell sold tonight (trend or opposite leg) and then STAYS
within 0.5 % of that strike for 30 minutes, one more option is "sold" on the SAME side: 1.5 x the expected move away from BTC,
first strike with a bid of 10 USD or more, with its own protection 3 % beyond (cost at most half the sale price), HALF the open
sold quantity of that side, at least 2 hours before expiry.  Paper buy-back when the asking price falls to 10 % of the sale price,
otherwise closed at 17:20 IST (or settled at expiry).  Once a night.
Backtest 24-Dec: wins about 4 nights in 5 but doubles the worst open loss on the long histories -> NOT for live; watched on paper.
READ-ONLY: only GET requests for prices. It never places an order, never moves money, never changes a setting of the night bot.
Log: logs/earlypaper.csv.  Own memory: state/earlypaper.json.  Settings (optional): state/earlypaper_cfg.json.
  venv/bin/python earlypaper.py          run once (cron every 5 minutes)
  venv/bin/python earlypaper.py --show   print what it sees, change nothing
26-Dec-2026 (Sudip 16:00 "Built it on paper"): second rule, chosen with "rule": "f4" in state/earlypaper_cfg.json -
THE FIRST-4-HOURS TREND LEG. When the live bot's own tail trigger fires on a side while 14 hours or more are left (up to about
03:30 IST), one more option is "sold" on that side: 1.0 x the expected move away from BTC, first strike with a bid of 10 USD or more,
own protection 2.5 % beyond (cost at most half the sale price), the FULL open sold quantity of that side. Same paper buy-back and exit.
Backtest 26-Dec: wins 9-10 nights in 10 on the long histories, total losses 3-5 % lower, but a bigger running loss in the night;
no such night in 2.8 years of real Delta data -> paper only, to collect real nights.
No order code exists in this file."""
import os, sys, csv, json, math, time, datetime as dt

H = os.path.expanduser(os.environ.get("BOT_HOME", "~/deltabot"))
sys.path.insert(0, H)
STATE = os.path.join(H, "state"); LOGS = os.path.join(H, "logs")
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
C = 0.001
CFG = dict(on=True, stay_min=30, band=0.005, k=1.5, min_d=0.003, wing=0.03, wing_max=0.5, min_bid=10.0, size=0.5,
           min_left_s=7200, bb=0.10, exit_before_s=600, fee_frac=0.0003, fee_cap=0.035, gst=1.18, fx=85.0, tell=True,
           rule="stay", f4_k=1.0, f4_wing=0.025, f4_size=1.0, f4_min_left_s=50400, f4_late_s=1800)


def jl(p):
    try:
        return json.load(open(p))
    except Exception:
        return {}


def cfg():
    c = dict(CFG); c.update(jl(os.path.join(STATE, "earlypaper_cfg.json"))); return c


def floor_c(q):
    return int(max(0.0, q) / C + 1e-9) * C


def fee(c, spot, p, q):
    return min(c["fee_frac"] * spot * q, c["fee_cap"] * p * q) * c["gst"]


def leg_ts(l):
    try:
        t = dt.datetime.fromisoformat(str(l.get("t")))
        if t.tzinfo is None:
            t = t.replace(tzinfo=IST)
        return t.timestamp()
    except Exception:
        return 0.0


def v7_sold(legs, night):
    """open options sold tonight by the night sell itself (trend and opposite legs)"""
    out = [l for l in legs if l.get("dir") == "S" and not l.get("closed") and l.get("kind") in ("main", "extra")]
    tn = [l for l in out if str(l.get("t", ""))[:10] >= str(night)[:10]]
    return tn or out


def step(c, P, now, exp, night, legs, candles, chain, spot, hv, tail=None):
    """one 5-minute look. P = own memory (changed in place). Returns list of events (dicts with 'ev' and 'txt')."""
    ev = []
    if P.get("night") != night:
        keep = P.get("sold") if (P.get("sold") and not P["sold"].get("closed")) else None
        P.clear(); P.update(night=night, exp=exp)
        if keep:                      # should not happen (closed at 17:20); never lose an open paper leg
            P["sold"] = keep
    P["exp"] = exp
    left = exp - now
    S = P.get("sold")
    # ---- an open paper leg: mark it, 10 % buy-back, 17:20 exit, expiry
    if S and not S.get("closed"):
        by = {o["sym"]: o for o in chain}
        o, w = by.get(S["sym"]), by.get(S["wsym"])
        if left <= 0:
            a = max(0.0, (spot - S["strike"]) if S["side"] == "CE" else (S["strike"] - spot))
            b = max(0.0, (spot - S["wstrike"]) if S["side"] == "CE" else (S["wstrike"] - spot))
            why = "settled at expiry"
        else:
            a = float(o["ask"]) if o and float(o.get("ask") or 0) > 0 else None
            b = float(w["bid"]) if w else 0.0
            why = None
            if a is not None:
                m = ((S["entry"] - a) - (S["wentry"] - b)) * S["qty"]
                S["worst"] = min(float(S.get("worst", 0.0)), m); S["mark"] = round(m, 3); S["mark_t"] = now
                if a <= c["bb"] * S["entry"]:
                    why = "paper buy-back at 10 %"
                elif left <= c["exit_before_s"]:
                    why = "closed before expiry"
        if why and a is not None:
            f = S.get("fee_in", 0.0) + (fee(c, spot, a, S["qty"]) + fee(c, spot, b, S["qty"]) if left > 0 else 0.0)
            pnl = ((S["entry"] - a) - (S["wentry"] - b)) * S["qty"] - f
            S.update(closed=True, out=a, wout=b, pnl=round(pnl, 3), why=why, t_out=now)
            ev.append(dict(ev="CLOSED", txt="PAPER early trend leg %s: %s %s x %.3f sold %.1f -> %.1f, protection %s %.1f -> %.1f; result %+.2f USD (Rs %+.0f), worst on the way %+.2f USD. Nothing was traded." % (
                why, S["sym"], S["side"], S["qty"], S["entry"], a, S["wsym"], S["wentry"], b, pnl, pnl * c["fx"], S.get("worst", 0.0))))
        return ev
    if P.get("done") or left <= 0:
        return ev
    sold = v7_sold(legs, night)
    if c.get("rule") == "f4":
        return step_f4(c, P, now, exp, night, sold, chain, spot, hv, tail, ev)
    # ---- arm: BTC touches a sold strike (5-minute highs / lows after that sale)
    A = P.get("armed")
    if not A:
        for l in sold:
            k = float(l["strike"]); t0 = leg_ts(l); ce = l["side"] == "CE"
            hit = [x for x in candles if x["time"] + 300 > t0 and ((x["high"] >= k) if ce else (x["low"] <= k))]
            if hit or ((spot >= k) if ce else (spot <= k)):
                A = P["armed"] = dict(side=l["side"], K=k, t=min([x["time"] for x in hit] + [now]))
                ev.append(dict(ev="ARMED", txt="PAPER early trend leg armed: BTC %.0f touched the sold %s %.0f" % (spot, l["side"], k)))
                break
    if not A:
        return ev
    side = A["side"]
    mine = [l for l in sold if l["side"] == side]
    if not mine:
        P["done"] = True
        ev.append(dict(ev="END", txt="PAPER early trend leg: the sold %s options are closed, nothing to add" % side))
        return ev
    if left < c["min_left_s"]:
        P["done"] = True
        ev.append(dict(ev="END", txt="PAPER early trend leg: less than 2 hours left, no sale"))
        return ev
    # ---- trigger: stayed within the band of the touched strike for stay_min minutes
    if not P.get("trig"):
        sm = c["stay_min"] * 60
        rc = [x for x in candles if x["time"] + 300 > now - sm]
        if now - A["t"] >= sm and len(rc) >= max(1, int(sm / 300) - 1) and all(abs(x["high"] / A["K"] - 1) <= c["band"] and abs(x["low"] / A["K"] - 1) <= c["band"] for x in rc) \
                and abs(spot / A["K"] - 1) <= c["band"]:
            P["trig"] = now
        else:
            return ev
    # ---- the paper sale
    if not hv or hv <= 0:
        return ev
    ce = side == "CE"
    d = max(c["min_d"], c["k"] * hv * math.sqrt(max(left, 3600) / 86400.0 / 365.0))
    same = sorted([o for o in chain if o["typ"] == side], key=lambda o: o["strike"] if ce else -o["strike"])
    cand = [o for o in same if ((o["strike"] >= spot * (1 + d) - 1e-9) if ce else (o["strike"] <= spot * (1 - d) + 1e-9))][:3]
    o = next((x for x in cand if float(x.get("bid") or 0) >= c["min_bid"]), None)
    why = None
    if o is None:
        why = "no %s within 3 strikes beyond %.0f bids %.0f USD" % (side, spot * (1 + d if ce else 1 - d), c["min_bid"])
    else:
        ws = [x for x in same if ((x["strike"] >= o["strike"] + c["wing"] * spot - 1e-9) if ce else (x["strike"] <= o["strike"] - c["wing"] * spot + 1e-9)) and float(x.get("ask") or 0) > 0]
        w = ws[0] if ws else None
        if w is None:
            why = "no protection on offer 3 %% beyond %s %.0f" % (side, o["strike"])
        elif float(w["ask"]) > c["wing_max"] * float(o["bid"]):
            why = "protection %.0f asks %.1f, more than half of the sale price %.1f" % (w["strike"], float(w["ask"]), float(o["bid"]))
    if why:
        if P.get("skip") != why[:40]:
            P["skip"] = why[:40]
            ev.append(dict(ev="WAIT", txt="PAPER early trend leg due but not sold yet: " + why))
        return ev
    q = floor_c(c["size"] * sum(float(l["qty"]) for l in mine))
    if q < C - 1e-9:
        P["done"] = True
        ev.append(dict(ev="END", txt="PAPER early trend leg: half size is below 0.001 BTC, no sale"))
        return ev
    e, a = float(o["bid"]), float(w["ask"])
    P["sold"] = dict(side=side, sym=o["sym"], strike=float(o["strike"]), qty=q, entry=e, wsym=w["sym"], wstrike=float(w["strike"]), wentry=a,
                     t=now, spot=spot, dist=abs(o["strike"] / spot - 1), fee_in=fee(c, spot, e, q) + fee(c, spot, a, q), worst=0.0)
    P["done"] = True
    ev.append(dict(ev="SOLD", txt="PAPER early trend leg SOLD (paper only, nothing traded): BTC %.0f stayed 30 min at the sold %s %.0f. %s x %.3f @ %.1f (%.1f %% away), protection %s @ %.1f. Net %.2f USD." % (
        spot, side, A["K"], o["sym"], q, e, abs(o["strike"] / spot - 1) * 100, w["sym"], a, (e - a) * q)))
    return ev


def step_f4(c, P, now, exp, night, sold, chain, spot, hv, tail, ev):
    """rule f4 (26-Dec-2026): the live tail trigger with 14 hours or more left -> paper sale of one more hedged option on that side"""
    left = exp - now
    T = tail or {}
    if not (T.get("done") and T.get("side") in ("CE", "PE") and str(T.get("night")) == str(night)):
        if left < c["f4_min_left_s"]:
            P["done"] = True
            ev.append(dict(ev="END", txt="PAPER first-4-hours leg: no tail trigger in the first 4 hours, nothing tonight"))
        return ev
    try:
        t = dt.datetime.fromisoformat(str(T.get("t")))
        tt = (t if t.tzinfo else t.replace(tzinfo=IST)).timestamp()
    except Exception:
        tt = now
    side = T["side"]
    if exp - tt < c["f4_min_left_s"] or left < c["f4_min_left_s"] - c["f4_late_s"]:
        P["done"] = True
        ev.append(dict(ev="END", txt="PAPER first-4-hours leg: the tail trigger (%s) came with %.1f hours left, under 14 - no sale" % (side, (exp - tt) / 3600.0)))
        return ev
    mine = [l for l in sold if l["side"] == side]
    if not mine:
        P["done"] = True
        ev.append(dict(ev="END", txt="PAPER first-4-hours leg: the sold %s options are closed, nothing to add" % side))
        return ev
    if not hv or hv <= 0:
        return ev
    ce = side == "CE"
    d = max(c["min_d"], c["f4_k"] * hv * math.sqrt(max(left, 3600) / 86400.0 / 365.0))
    same = sorted([o for o in chain if o["typ"] == side], key=lambda o: o["strike"] if ce else -o["strike"])
    cand = [o for o in same if ((o["strike"] >= spot * (1 + d) - 1e-9) if ce else (o["strike"] <= spot * (1 - d) + 1e-9))][:3]
    o = next((x for x in cand if float(x.get("bid") or 0) >= c["min_bid"]), None)
    why = None
    if o is None:
        why = "no %s within 3 strikes beyond %.0f bids %.0f USD" % (side, spot * (1 + d if ce else 1 - d), c["min_bid"])
    else:
        ws = [x for x in same if ((x["strike"] >= o["strike"] + c["f4_wing"] * spot - 1e-9) if ce else (x["strike"] <= o["strike"] - c["f4_wing"] * spot + 1e-9)) and float(x.get("ask") or 0) > 0]
        w = ws[0] if ws else None
        if w is None:
            why = "no protection on offer 2.5 %% beyond %s %.0f" % (side, o["strike"])
        elif float(w["ask"]) > c["wing_max"] * float(o["bid"]):
            why = "protection %.0f asks %.1f, more than half of the sale price %.1f" % (w["strike"], float(w["ask"]), float(o["bid"]))
    if why:
        if P.get("skip") != why[:40]:
            P["skip"] = why[:40]
            ev.append(dict(ev="WAIT", txt="PAPER first-4-hours leg due but not sold yet: " + why))
        return ev
    q = floor_c(c["f4_size"] * sum(float(l["qty"]) for l in mine))
    if q < C - 1e-9:
        P["done"] = True
        ev.append(dict(ev="END", txt="PAPER first-4-hours leg: size is below 0.001 BTC, no sale"))
        return ev
    e, a = float(o["bid"]), float(w["ask"])
    P["sold"] = dict(side=side, sym=o["sym"], strike=float(o["strike"]), qty=q, entry=e, wsym=w["sym"], wstrike=float(w["strike"]), wentry=a,
                     t=now, spot=spot, dist=abs(o["strike"] / spot - 1), fee_in=fee(c, spot, e, q) + fee(c, spot, a, q), worst=0.0, rule="f4")
    P["done"] = True
    ev.append(dict(ev="SOLD", txt="PAPER first-4-hours trend leg SOLD (paper only, nothing traded): the live tail trigger fired on the %s side with %.1f hours left, BTC %.0f. %s x %.3f @ %.1f (%.1f %% away), protection %s @ %.1f. Net %.2f USD." % (
        side, left / 3600.0, spot, o["sym"], q, e, abs(o["strike"] / spot - 1) * 100, w["sym"], a, (e - a) * q)))
    return ev


def log(night, spot, events, P):
    os.makedirs(LOGS, exist_ok=True)
    p = os.path.join(LOGS, "earlypaper.csv"); new = not os.path.exists(p)
    with open(p, "a", newline="") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["time_ist", "night", "event", "spot", "side", "symbol", "qty", "sold_at", "protection", "protection_at", "out", "protection_out", "pnl_usd", "worst_usd", "text"])
        S = P.get("sold") or {}
        for e in events:
            w.writerow([dt.datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S"), night, e["ev"], round(spot, 1), S.get("side", (P.get("armed") or {}).get("side", "")), S.get("sym", ""), S.get("qty", ""),
                        S.get("entry", ""), S.get("wsym", ""), S.get("wentry", ""), S.get("out", ""), S.get("wout", ""), S.get("pnl", ""), S.get("worst", ""), e["txt"]])


def tg(txt):
    try:
        import nightwatch as NW
        NW.tg_send(txt)
    except Exception as e:
        print("telegram failed:", type(e).__name__)


def main():
    show = "--show" in sys.argv
    c = cfg()
    if not c.get("on"):
        print("earlypaper is off"); return
    pf = os.path.join(STATE, "earlypaper.json")
    P = jl(pf)
    st = jl(os.path.join(STATE, "night_nlive.json"))
    night, exp = st.get("night"), st.get("exp")
    S = P.get("sold")
    open_paper = bool(S and not S.get("closed"))
    if open_paper:                       # an open paper leg is followed to its own end even if the bot has moved on
        night, exp = P.get("night"), P.get("exp")
        legs = []
    else:
        legs = st.get("legs") or []
        if not night or not exp or not v7_sold(legs, night) and not P.get("armed"):
            print("no night position open: nothing to watch"); return
    if not exp:
        return
    now = time.time()
    if not open_paper and now > exp:
        print("night is over"); return
    import delta_api as d
    from liveorders import Pub
    pub = Pub()
    tk = pub._http("GET", "/v2/tickers/BTCUSD")["result"]
    spot = float(tk.get("spot_price") or tk.get("mark_price"))
    r = d.public("/v2/history/candles", {"resolution": "5m", "symbol": "BTCUSD", "start": int(now - 3 * 3600), "end": int(now)})["result"]
    candles = sorted([dict(time=int(x["time"]), high=float(x["high"]), low=float(x["low"])) for x in r if int(x["time"]) <= now], key=lambda x: x["time"])
    chain = pub.chain(exp) if now < exp else []
    if now < exp and not chain:
        print("no option prices: try again next time"); return
    hv = P.get("hv") if P.get("hv_n") == night else None
    if not hv:
        try:
            import sizecalc as SC
            hv = float(SC.tonight_ind()["hv14"]); P["hv"] = hv; P["hv_n"] = night
        except Exception as e:
            print("HV14 not readable:", type(e).__name__)
    import copy
    Q = copy.deepcopy(P)
    events = step(c, Q, now, exp, night, legs, candles, chain, spot, hv, st.get("tail"))
    for e in events:
        print(e["ev"], e["txt"])
    if show:
        print("BTC %.0f, armed %s, trigger %s, paper leg %s" % (spot, Q.get("armed"), Q.get("trig"), Q.get("sold"))); return
    json.dump(Q, open(pf + ".tmp", "w")); os.replace(pf + ".tmp", pf)
    if events:
        log(night, spot, events, Q)
        if c.get("tell"):
            for e in events:
                if e["ev"] in ("SOLD", "CLOSED"):
                    tg(e["txt"])


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(dt.datetime.now(IST).strftime("%Y-%m-%d %H:%M"), "earlypaper error:", type(e).__name__, str(e)[:200])
