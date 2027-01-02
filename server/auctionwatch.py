#!/usr/bin/env python3
"""auctionwatch - ALERT ONLY (stage 69, 1-Jan-2027, Sudip: "auction trading design ... Telegram watch ... include mark price").
Every minute it looks at tonight's BTC options on Delta. One Telegram message when a strike appears in auction (or is newly listed),
with the mark price, a fair price worked out from the nearby open strikes, and the buy / sell limits of the auction trading design;
one more message when that strike opens. Stage 72 (2-Jan-2027): auctions lasted about 30 minutes and prices move meanwhile, so one
more message `pre_min` (25) minutes after a strike was first seen in auction, with the fair price and limits worked out afresh. READ-ONLY: price requests only, no order code in this file.
  fair price: strikes on both sides  = sqrt(lower price x upper price)      (weighted if the gaps differ)
              one side only          = nearest x nearest / the one before it (weighted if the gaps differ)
  limits: buy hedge fair + 15 % (one side + 25 %), sell fair - 15 % (one side - 25 %)
State state/auctionwatch.json, log logs/auctionwatch.log, switch state/auctionwatch_cfg.json {"on": false} = off.
  venv/bin/python auctionwatch.py           run once (cron every minute)
  venv/bin/python auctionwatch.py --show    print what it sees, send and change nothing"""
import os, sys, json, math, time, datetime as dt

H = os.path.expanduser(os.environ.get("BOT_HOME", "~/deltabot"))
sys.path.insert(0, H)
STATE = os.path.join(H, "state")
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
CFG = dict(on=True, within=0.12, band=0.15, band1=0.25, max_rows=6, pre_min=25)


def jl(p):
    try:
        return json.load(open(p))
    except Exception:
        return {}


def num(x):
    try:
        return float(x)
    except Exception:
        return 0.0


def rows(tickers):
    out = []
    for t in tickers:
        sym = str(t.get("symbol") or "")
        if sym[:6] not in ("C-BTC-", "P-BTC-"):
            continue
        q = t.get("quotes") or {}
        out.append(dict(sym=sym, typ=sym[0], strike=num(t.get("strike_price") or sym.split("-")[2]),
                        bid=num(q.get("best_bid")), ask=num(q.get("best_ask")), mark=num(t.get("mark_price"))))
    return out


def crossed(r):
    return r["bid"] > 0 and r["ask"] > 0 and r["bid"] > r["ask"] + 1e-9


def fair(strike, typ, good):
    """good = open two-sided strikes of the same type as {strike: mid}. Returns (price, sides) or (None, 0)"""
    lo = sorted([k for k in good if k < strike], reverse=True); hi = sorted([k for k in good if k > strike])
    if lo and hi:
        a, b = lo[0], hi[0]; w = (strike - a) / (b - a)
        return math.exp((1 - w) * math.log(good[a]) + w * math.log(good[b])), 2
    near = lo if typ == "C" else hi                       # the side nearer to BTC
    if len(near) >= 2:
        b, a = near[0], near[1]
        s = (math.log(good[b]) - math.log(good[a])) / (b - a)
        f = math.exp(math.log(good[b]) + s * (strike - b))
        return (f, 1) if f <= good[b] else (None, 0)      # farther must be cheaper
    return None, 0


def describe(c, r, good, what):
    name = "CALL" if r["typ"] == "C" else "PUT"
    f, sides = fair(r["strike"], r["typ"], good)
    t = "%s %s %.0f %s\nmark price (Delta): %.1f" % (what, name, r["strike"], r["sym"], r["mark"])
    if f is None:
        return t + "\nfair price: cannot be worked out (not enough open strikes nearby)"
    band = c["band"] if sides == 2 else c["band1"]
    t += "\nfair price from nearby strikes: %.1f (%s)" % (f, "both sides" if sides == 2 else "one side only, rougher")
    t += "\nlimits: buy hedge up to %.1f, sell not below %.1f" % (f * (1 + band), f * (1 - band))
    if r["mark"] > 0 and abs(r["mark"] - f) > 0.3 * f and abs(r["mark"] - f) > 0.5:
        t += "\nWARNING: mark and fair price differ a lot - better wait"
    if f < 2:
        t += "\n(below 2 USD the fair price method is not checked)"
    return t


def step(c, P, chain, spot, exp, status, now=None):
    """P = own memory (changed in place), status(sym) -> Delta trading_status. Returns message texts."""
    if P.get("exp") != exp:
        P.clear(); P.update(exp=exp, seen={}, primed=False)
    seen = P["seen"]
    now = time.time() if now is None else now
    since, warned = P.setdefault("since", {}), P.setdefault("warned", {})
    chain = [r for r in chain if abs(r["strike"] / spot - 1) <= c["within"]]
    state = {}
    for r in chain:
        s = seen.get(r["sym"])
        cr = crossed(r)
        if s is None or s == "auction" or cr:
            st = status(r["sym"])
            state[r["sym"]] = "auction" if (cr or st.startswith("disrupted")) else "open"
        else:
            state[r["sym"]] = "open"
    good = {}
    for r in chain:
        if state[r["sym"]] == "open" and r["bid"] > 0 and r["ask"] >= r["bid"]:
            good.setdefault(r["typ"], {})[r["strike"]] = (r["bid"] + r["ask"]) / 2.0
    new, opened, soon = [], [], []
    for r in sorted(chain, key=lambda r: abs(r["strike"] - spot)):
        a, b = seen.get(r["sym"]), state[r["sym"]]
        g = good.get(r["typ"], {})
        g = {k: v for k, v in g.items() if k != r["strike"]}
        if b == "auction" and a != "auction":
            new.append(describe(c, r, g, "IN AUCTION:"))
        elif b == "open" and a is None and P.get("primed"):
            new.append(describe(c, r, g, "NEW STRIKE:"))
        elif b == "open" and a == "auction":
            opened.append("NOW OPEN: %s %.0f  buy %.1f / sell %.1f, mark %.1f" % ("CALL" if r["typ"] == "C" else "PUT", r["strike"], r["ask"], r["bid"], r["mark"]))
        if b == "auction":
            t0 = since.setdefault(r["sym"], now)
            m = float(c.get("pre_min") or 0)
            if m > 0 and now - t0 >= m * 60 and not warned.get(r["sym"]):
                soon.append(describe(c, r, g, "OPENS SOON:") + "\nin auction for %d minutes" % ((now - t0) // 60))
                warned[r["sym"]] = True
        else:
            since.pop(r["sym"], None); warned.pop(r["sym"], None)
        seen[r["sym"]] = b
    P["primed"] = True
    out = []
    head = "AUCTION WATCH %s, BTC %.0f (alert only, nothing is traded)" % (dt.datetime.now(IST).strftime("%H:%M"), spot)
    if new:
        more = len(new) - c["max_rows"]
        out.append(head + "\n\n" + "\n\n".join(new[:c["max_rows"]]) + ("\n\n+ %d more strikes" % more if more > 0 else "") + "\n\nRule: hedge first, then sell.")
    if soon:
        more = len(soon) - c["max_rows"]
        out.append(head + "\n\n" + "\n\n".join(soon[:c["max_rows"]]) + ("\n\n+ %d more strikes" % more if more > 0 else "")
                   + "\n\nFresh limits: change your resting order to these now. Opening is usually about 30 minutes after the start.")
    if opened:
        out.append(head + "\n" + "\n".join(opened))
    return out


def tg(txt):
    try:
        import nightwatch as NW
        return NW.tg_send(txt)
    except Exception as e:
        print("telegram failed:", type(e).__name__)
        return False


def main():
    show = "--show" in sys.argv
    c = dict(CFG); c.update(jl(os.path.join(STATE, "auctionwatch_cfg.json")))
    if not c.get("on"):
        print("auctionwatch is off"); return
    from liveorders import Pub
    from nightlogic import next_expiry_ts
    pub = Pub()
    exp = next_expiry_ts(time.time())
    base = {"contract_types": "call_options,put_options", "underlying_asset_symbols": "BTC",
            "expiry_date": dt.datetime.fromtimestamp(exp, dt.timezone.utc).strftime("%d-%m-%Y")}
    chain = rows(pub._http("GET", "/v2/tickers", base)["result"])
    tk = pub._http("GET", "/v2/tickers/BTCUSD")["result"]
    spot = num(tk.get("spot_price") or tk.get("mark_price"))
    if not chain or spot <= 0:
        print("no prices"); return

    def status(sym):
        try:
            return str((pub._http("GET", "/v2/products/%s" % sym).get("result") or {}).get("trading_status") or "")
        except Exception:
            return ""

    pf = os.path.join(STATE, "auctionwatch.json")
    P = jl(pf)
    if show:
        msgs = step(c, json.loads(json.dumps(P)) if P else {}, chain, spot, exp, status)
        print("strikes seen %d, BTC %.0f, messages due %d" % (len(chain), spot, len(msgs)))
        for m in msgs:
            print(m)
        return
    msgs = step(c, P, chain, spot, exp, status)
    json.dump(P, open(pf + ".tmp", "w")); os.replace(pf + ".tmp", pf)
    for m in msgs:
        print(m); tg(m)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(dt.datetime.now(IST).strftime("%Y-%m-%d %H:%M"), "auctionwatch error:", type(e).__name__, str(e)[:200])
