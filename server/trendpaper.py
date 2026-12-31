#!/usr/bin/env python3
"""trendpaper - PAPER ONLY + ALERT (31-Dec-2026, Sudip 13:18 "we should get alert", 14:32 "Paper plus half size live").
1. ALERT: the chance that BTC touches a strike sold by tonight's night sale before expiry
      chance = 2 x N(-ln(strike / BTC) / (HV14 x sqrt(time left)))        (100 % once it is touched)
   A Telegram message when it first reaches 25 %, 50 % and at the touch (each once per side per night).
2. PAPER trend legs (nothing is traded), each once per side per night, with their own protection (MIX distance, cost at most half the sale):
      T  = sold at the touch, 1.5 x the expected move away, FULL size   (the live bot sells the same at HALF size, stage 68)
      E  = sold when the chance reaches 10 %, 2.5 x the expected move away, FULL size
   Paper buy-back when the asking price falls to 10 % of the sale price, else closed 10 minutes before expiry, else settled.
READ-ONLY: GET requests for prices only. No order code exists in this file.
Log logs/trendpaper.csv, memory state/trendpaper.json, settings (optional) state/trendpaper_cfg.json {"on": false} = off.
  venv/bin/python trendpaper.py          run once (cron every 5 minutes)
  venv/bin/python trendpaper.py --show   print what it sees, change nothing"""
import os, sys, csv, json, math, time, copy, datetime as dt

H = os.path.expanduser(os.environ.get("BOT_HOME", "~/deltabot"))
sys.path.insert(0, H)
STATE = os.path.join(H, "state"); LOGS = os.path.join(H, "logs")
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
C = 0.001
CFG = dict(on=True, alerts=[0.25, 0.5, 1.0], rules=dict(T=dict(p1=1.0, k=1.5, size=1.0), E=dict(p1=0.10, k=2.5, size=1.0)), min_bid=10.0, wing_max=0.5,
           mix=[0.015, 0.02, 0.025, 0.03, 0.035, 0.04], budget=0.2, moved_hv=0.28347, moved_cap=0.025, min_left_s=1200, bb=0.10, exit_before_s=600,
           fee_frac=0.0003, fee_cap=0.035, gst=1.18, fx=85.0, tell=True)
NAME = dict(T="at the touch", E="early signal")


def jl(p):
    try:
        return json.load(open(p))
    except Exception:
        return {}


def cfg():
    c = copy.deepcopy(CFG); c.update(jl(os.path.join(STATE, "trendpaper_cfg.json"))); return c


def fee(c, spot, p, q):
    return min(c["fee_frac"] * spot * q, c["fee_cap"] * p * q) * c["gst"]


def chance(K, x, hv, left, ce):
    """chance of touching K before expiry, seen from price x"""
    if (x >= K) if ce else (x <= K):
        return 1.0
    z = abs(math.log(K / x)) / max(hv * math.sqrt(max(left, 1.0) / 31536000.0), 1e-9)
    return math.erfc(z / math.sqrt(2))


def night_sold(legs):
    return [l for l in legs if l.get("dir") == "S" and not l.get("closed") and l.get("kind") in ("main", "quiet", "extra")]


def hedge_for(c, same, o, spot, hv, ce):
    """MIX distance as the live bot: closest of the steps whose first strike costs <= budget x the sale; else the last step; moved nights capped"""
    bid = float(o["bid"])
    def first(w):
        z = [x for x in same if ((x["strike"] >= o["strike"] + w * spot - 1e-9) if ce else (x["strike"] <= o["strike"] - w * spot + 1e-9)) and float(x.get("ask") or 0) > 0]
        return z[0] if z else None
    sel = c["mix"][-1]
    for w in c["mix"]:
        x = first(w)
        if x and float(x["ask"]) <= c["budget"] * bid:
            sel = w; break
    if hv > c["moved_hv"]:
        sel = min(sel, c["moved_cap"])
    return first(sel)


def step(c, P, now, exp, night, legs, chain, spot, hi, lo, hv):
    """one look. P = own memory (changed in place). Returns events (dicts ev, txt, key)."""
    ev = []
    if P.get("night") != night:
        keep = {k: v for k, v in (P.get("legs") or {}).items() if not v.get("closed")}
        hvk = (P.get("hv"), P.get("hv_n"))
        P.clear(); P.update(night=night, exp=exp, legs=keep, alerts={}, done={}, hv=hvk[0], hv_n=hvk[1])
    P["exp"] = exp
    left = exp - now
    by = {o["sym"]: o for o in chain}
    for key, S in (P.get("legs") or {}).items():             # open paper legs: mark, buy-back, exit, expiry
        if S.get("closed"):
            continue
        ce = S["side"] == "CE"; o, w = by.get(S["sym"]), by.get(S["wsym"]); why = None
        if left <= 0:
            a = max(0.0, (spot - S["strike"]) if ce else (S["strike"] - spot)); b = max(0.0, (spot - S["wstrike"]) if ce else (S["wstrike"] - spot)); why = "settled at expiry"
        else:
            a = float(o["ask"]) if o and float(o.get("ask") or 0) > 0 else None
            b = float(w.get("bid") or 0) if w else 0.0
            if a is None:
                continue
            m = ((S["entry"] - a) - (S["wentry"] - b)) * S["qty"]
            S["worst"] = min(float(S.get("worst", 0.0)), m); S["mark"] = round(m, 3)
            if ((hi >= S["strike"]) if ce else (lo <= S["strike"])):
                S["again"] = True
            if a <= c["bb"] * S["entry"]:
                why = "paper buy-back at 10 %"
            elif left <= c["exit_before_s"]:
                why = "closed before expiry"
        if why:
            f = S.get("fee_in", 0.0) + (fee(c, spot, a, S["qty"]) + fee(c, spot, b, S["qty"]) if left > 0 else 0.0)
            pnl = ((S["entry"] - a) - (S["wentry"] - b)) * S["qty"] - f
            S.update(closed=True, out=a, wout=b, pnl=round(pnl, 3), why=why)
            ev.append(dict(ev="CLOSED", key=key, txt="PAPER trend leg (%s) %s: %s x %.3f sold %.1f -> %.1f, hedge %s %.1f -> %.1f. Result %+.2f USD (Rs %+.0f) at full size; worst on the way %+.2f USD; its own strike was %s. Nothing was traded." % (
                NAME.get(S["rule"], S["rule"]), why, S["sym"], S["qty"], S["entry"], a, S["wsym"], S["wentry"], b, pnl, pnl * c["fx"], S.get("worst", 0.0), "TOUCHED" if S.get("again") else "not touched")))
    if left <= 0 or not hv or hv <= 0:
        return ev
    sold = night_sold(legs)
    for side in ("CE", "PE"):
        ce = side == "CE"; mine = [l for l in sold if l["side"] == side]
        if not mine:
            continue
        K0 = min(float(l["strike"]) for l in mine) if ce else max(float(l["strike"]) for l in mine)
        p = chance(K0, max(spot, hi) if ce else min(spot, lo), hv, left, ce); name = "CALL" if ce else "PUT"
        got = P.setdefault("alerts", {}).setdefault(side, [])
        new = [a for a in c["alerts"] if p >= a - 1e-9 and a not in got]
        if new:
            got.extend(new); a = max(new)
            ev.append(dict(ev="ALERT", key=side, txt=("ALERT: BTC %.0f has TOUCHED the sold %s %.0f, %.1f hours left." % (spot, name, K0, left / 3600.0)) if a >= 1.0 else
                           ("ALERT: chance of BTC touching the sold %s %.0f is now %.0f %% (line %.0f %%). BTC %.0f, %.1f %% away, %.1f hours left." % (name, K0, p * 100, a * 100, spot, abs(K0 / spot - 1) * 100, left / 3600.0))))
        if left < c["min_left_s"]:
            continue
        for rk, R in c["rules"].items():
            key = rk + "_" + side
            if P.setdefault("done", {}).get(key) or p < R["p1"] - 1e-9:
                continue
            tg = spot * math.exp((1 if ce else -1) * R["k"] * hv * math.sqrt(left / 31536000.0))
            op = [l for l in legs if not l.get("closed") and l.get("side") == side]
            held = {float(l["strike"]) for l in op}; ss = [float(l["strike"]) for l in op if l.get("dir") == "S" and l.get("kind") not in ("ins", "wing")]
            far = max(ss) if ce else min(ss)
            same = sorted([o for o in chain if o["typ"] == side], key=lambda o: o["strike"] if ce else -o["strike"])
            cand = [o for o in same if ((o["strike"] >= tg - 1e-9 and o["strike"] > far) if ce else (o["strike"] <= tg + 1e-9 and o["strike"] < far)) and float(o["strike"]) not in held][:3]
            pick, why = None, "no strike listed beyond %.0f" % tg
            for o in cand:
                if float(o.get("bid") or 0) < c["min_bid"]:
                    why = "%.0f bids under %.0f USD" % (o["strike"], c["min_bid"]); continue
                w = hedge_for(c, same, o, spot, hv, ce)
                if w is None or float(w["ask"]) > c["wing_max"] * float(o["bid"]):
                    why = "no hedge within half of the sale price for %.0f" % o["strike"]; continue
                pick = (o, w); break
            if not pick:
                if P.setdefault("skip", {}).get(key) != why[:12]:
                    P["skip"][key] = why[:12]
                    ev.append(dict(ev="WAIT", key=key, txt="PAPER trend leg (%s) due but not sold: %s" % (NAME.get(rk, rk), why)))
                continue
            o, w = pick; q = int(R["size"] * sum(int(round(float(l["qty"]) / C)) for l in mine) + 1e-9) * C
            if q < C - 1e-9:
                P["done"][key] = True; continue
            e, a = float(o["bid"]), float(w["ask"])
            P.setdefault("legs", {})[key] = dict(rule=rk, side=side, sym=o["sym"], strike=float(o["strike"]), qty=round(q, 3), entry=e, wsym=w["sym"], wstrike=float(w["strike"]), wentry=a, t=now, spot=spot,
                                                 K0=K0, p=round(p, 3), left_h=round(left / 3600.0, 2), fee_in=fee(c, spot, e, q) + fee(c, spot, a, q), worst=0.0)
            P["done"][key] = True
            ev.append(dict(ev="SOLD", key=key, txt="PAPER trend leg (%s) SOLD, nothing traded: touch chance of the sold %s %.0f is %.0f %%, BTC %.0f, %.1f hours left. %s x %.3f @ %.1f (%.1f %% away), hedge %s @ %.1f. Net %.2f USD at full size." % (
                NAME.get(rk, rk), name, K0, p * 100, spot, left / 3600.0, o["sym"], q, e, abs(o["strike"] / spot - 1) * 100, w["sym"], a, (e - a) * q)))
    return ev


def log(night, spot, events, P):
    os.makedirs(LOGS, exist_ok=True)
    p = os.path.join(LOGS, "trendpaper.csv"); new = not os.path.exists(p)
    with open(p, "a", newline="") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["time_ist", "night", "event", "key", "spot", "symbol", "qty", "sold_at", "hedge", "hedge_at", "chance", "hours_left", "out", "hedge_out", "pnl_usd", "worst_usd", "touched_again", "text"])
        for e in events:
            S = (P.get("legs") or {}).get(e.get("key"), {}) if e["ev"] in ("SOLD", "CLOSED") else {}
            w.writerow([dt.datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S"), night, e["ev"], e.get("key", ""), round(spot, 1), S.get("sym", ""), S.get("qty", ""), S.get("entry", ""), S.get("wsym", ""), S.get("wentry", ""),
                        S.get("p", ""), S.get("left_h", ""), S.get("out", ""), S.get("wout", ""), S.get("pnl", ""), S.get("worst", ""), S.get("again", ""), e["txt"]])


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
        print("trendpaper is off"); return
    pf = os.path.join(STATE, "trendpaper.json")
    P = jl(pf)
    st = jl(os.path.join(STATE, "night_nlive.json"))
    open_paper = any(not v.get("closed") for v in (P.get("legs") or {}).values())
    night, exp, legs = st.get("night"), st.get("exp"), st.get("legs") or []
    if open_paper and (P.get("night") != night or not night_sold(legs)):
        night, exp = P.get("night"), P.get("exp")            # an open paper leg is followed to its own end
        legs = legs if P.get("night") == st.get("night") else []
    elif not night or not exp or not night_sold(legs):
        print("no night position open: nothing to watch"); return
    now = time.time()
    if not open_paper and now > exp:
        print("night is over"); return
    import delta_api as d
    from liveorders import Pub
    pub = Pub()
    tk = pub._http("GET", "/v2/tickers/BTCUSD")["result"]
    spot = float(tk.get("spot_price") or tk.get("mark_price"))
    hi = lo = spot
    try:
        r = d.public("/v2/history/candles", {"resolution": "5m", "symbol": "BTCUSD", "start": int(now - 900), "end": int(now)})["result"]
        t0 = float(P.get("seen") or now - 330)
        z = [x for x in r if int(x["time"]) + 300 > t0 and int(x["time"]) <= now]
        if z:
            hi, lo = max([spot] + [float(x["high"]) for x in z]), min([spot] + [float(x["low"]) for x in z])
    except Exception as e:
        print("candles not readable:", type(e).__name__)
    chain = pub.chain(exp) if now < exp else []
    if now < exp and not chain:
        print("no option prices: try again next time"); return
    hv = P.get("hv") if P.get("hv_n") == night else None
    if not hv:
        hv = float(st.get("hv14_night") or 0) or None
        if not hv:
            try:
                import sizecalc as SC
                hv = float(SC.tonight_ind()["hv14"])
            except Exception as e:
                print("HV14 not readable:", type(e).__name__)
    Q = copy.deepcopy(P)
    if hv:
        Q["hv"], Q["hv_n"] = hv, night
    events = step(c, Q, now, exp, night, legs, chain, spot, hi, lo, hv)
    Q["seen"] = now
    for e in events:
        print(e["ev"], e["txt"])
    if show:
        print("BTC %.0f (high %.0f low %.0f), HV14 %s, alerts %s, paper legs %s" % (spot, hi, lo, hv, Q.get("alerts"), {k: (v["sym"], v.get("closed", False)) for k, v in (Q.get("legs") or {}).items()})); return
    json.dump(Q, open(pf + ".tmp", "w")); os.replace(pf + ".tmp", pf)
    if events:
        log(night, spot, events, Q)
        if c.get("tell"):
            for e in events:
                if e["ev"] in ("ALERT", "SOLD", "CLOSED"):
                    tg(e["txt"])


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(dt.datetime.now(IST).strftime("%Y-%m-%d %H:%M"), "trendpaper error:", type(e).__name__, str(e)[:200])
