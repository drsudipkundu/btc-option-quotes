#!/usr/bin/env python3
"""lazylog - PAPER LOGGER for "speed-triggered protection" (lazy hedge). Built 14-Dec-2026 for Sudip (13-Dec 18:19: "go for paper copy. Park it
for later review"). READ-ONLY: public Delta GET requests only (no API key), never places an order, never touches any bot or state file of a bot.

Question it answers with real quotes: if the protection (far option) of each sold leg were NOT bought at the sale, but only when the speed
trigger fires, what would it cost or save?
  Speed trigger (same as the agreed engine test, z 1.0): from the leg's own sale time T0 and BTC at the sale S0,
      normal move = HV14 / sqrt(252) / sqrt(24) x sqrt(max(hours since sale, 0.25))
      fires when BTC's move toward the sold strike / S0 >= 1.0 x normal move, or when BTC touches the sold strike (fallback).
Every minute (cron) while the live seller has sold legs open:
  - reads the live trade log logs/trades_night_nlive.csv (read only): sold legs (SELL rows, not wing) and their protections
    (BUY wing rows whose note names the leg, else same side bought within 3 minutes of the sale);
  - reads BTC (public ticker) and records the first trigger minute per leg, with the bid/ask/mark of the SAME protection strike then
    (and whether it had a quote at all), plus the highest speed score reached.
After the leg is closed (or expired and settled) it writes one outcome row:
  actual protection cost = what was paid at the sale - what it was sold back for (or its value at expiry)
  lazy cost              = 0 if the trigger never fired; else ask at the trigger x qty - the same sell-back
  saving                 = actual - lazy   (+ = lazy would have been cheaper; NO QUOTE = trigger fired with no ask: unprotected)
Files: ~/deltabot/lazylog/state.json, triggers.csv, outcomes.csv.
Usage: lazylog.py [run] | report | openlegs"""
import csv, datetime as dt, json, math, os, socket, sys, time, urllib.parse, urllib.request

_orig = socket.getaddrinfo
socket.getaddrinfo = lambda h, p, f=0, t=0, pr=0, fl=0: _orig(h, p, socket.AF_INET, t, pr, fl)

API = "https://api.india.delta.exchange"
HOME = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
TLOG = os.path.join(HOME, "logs", "trades_night_nlive.csv")
OUT = os.path.join(HOME, "lazylog")
STF, TRG, OUTC = os.path.join(OUT, "state.json"), os.path.join(OUT, "triggers.csv"), os.path.join(OUT, "outcomes.csv")
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
Z = 1.0
PAIR_S = 180
TF = ["night", "leg", "set", "side", "strike", "qty", "t0", "s0", "hv14", "t_fire", "hrs", "spot", "z", "why", "prot", "prot_paid", "bid", "ask", "mark", "quote"]
OF = ["night", "leg", "set", "side", "strike", "qty", "t0", "prot", "prot_qty", "prot_paid", "prot_back", "fired", "t_fire", "z_max", "ask_fire",
      "actual_usd", "lazy_usd", "saving_usd", "note"]


def get(path, params=None):
    url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, headers={"User-Agent": "lazylog/1"})
    return json.load(urllib.request.urlopen(req, timeout=15))["result"]


def num(v):
    try:
        return float(v)
    except Exception:
        return None


def ts(s):
    return dt.datetime.strptime(str(s)[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=IST).timestamp()


def expiry_ts(sym):
    d = sym.split("-")[-1]
    return dt.datetime(2000 + int(d[4:6]), int(d[2:4]), int(d[0:2]), 12, 0, tzinfo=dt.timezone.utc).timestamp()


def read_log(path=TLOG):
    if not os.path.exists(path):
        return []
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def legs_of(rows):
    """{(night, symbol): leg} for sold legs, with their protections and exits (all from the trade log)."""
    L, prot = {}, []
    for r in rows:
        ev, st, sym = r.get("event", ""), r.get("set", ""), r.get("symbol", "")
        if not sym:
            continue
        q, px, fee = num(r.get("qty_btc")) or 0.0, num(r.get("price")) or 0.0, num(r.get("fee_usd")) or 0.0
        if ev == "SELL" and st != "wing":
            k = (r["night"], sym)
            l = L.setdefault(k, dict(night=r["night"], leg=sym, set=st, side=r["side"], strike=num(r["strike"]), t0=r["time_ist"],
                                     sold=0.0, back=0.0, prot={}))
            l["sold"] += q
        elif ev.startswith("EXIT") and st != "wing" and (r["night"], sym) in L:
            L[(r["night"], sym)]["back"] += q
        elif st == "wing":
            prot.append(r)
    P = {}
    for r in prot:
        k, sym = (r["night"], r["symbol"]), r["symbol"]
        q, px, fee = num(r.get("qty_btc")) or 0.0, num(r.get("price")) or 0.0, num(r.get("fee_usd")) or 0.0
        p = P.setdefault(k, dict(sym=sym, side=r["side"], strike=num(r["strike"]), bq=0.0, bcost=0.0, sq=0.0, sval=0.0, fee=0.0, t=r["time_ist"], note=""))
        if r["event"] == "BUY":
            p["bq"] += q; p["bcost"] += q * px; p["fee"] += fee
            p["note"] += " " + (r.get("note") or "")
        elif r["event"].startswith("EXIT"):
            p["sq"] += q; p["sval"] += q * px; p["fee"] += fee
    for k, p in P.items():                                # pair each protection to one sold leg
        night = k[0]
        cands = [l for l in L.values() if l["night"] == night and l["side"] == p["side"]]
        named = [l for l in cands if l["leg"] in p["note"]]
        if not named:
            named = sorted([l for l in cands if abs(ts(l["t0"]) - ts(p["t"])) <= PAIR_S], key=lambda l: abs(ts(l["t0"]) - ts(p["t"])))[:1]
        if named:
            named[0]["prot"][p["sym"]] = p
    return L


def open_legs(L, now):
    return [l for l in L.values() if l["sold"] - l["back"] > 1e-9 and expiry_ts(l["leg"]) > now]


def spot_now(G=get):
    return float(G("/v2/tickers/BTCUSD")["mark_price"])


def spot_at(t, G=get):
    cs = G("/v2/history/candles", {"resolution": "1m", "symbol": "BTCUSD", "start": int(t) - 120, "end": int(t) + 60})
    cs = sorted([c for c in cs if c["time"] <= t], key=lambda c: c["time"])
    return float(cs[-1]["close"]) if cs else None


def hv14_at(t, G=get):
    """HV14 of completed UTC days before t (same as the live seller's indicator)."""
    end = (int(t) // 86400) * 86400
    cs = G("/v2/history/candles", {"resolution": "1d", "symbol": "BTCUSD", "start": end - 40 * 86400, "end": end})
    C = [float(c["close"]) for c in sorted([c for c in cs if c["time"] + 86400 <= t], key=lambda c: c["time"])]
    if len(C) < 15:
        return None
    r = [math.log(C[k] / C[k - 1]) for k in range(len(C) - 14, len(C))]
    m = sum(r) / 14
    return math.sqrt(sum((x - m) ** 2 for x in r) / 14) * math.sqrt(252)


def speed(side, strike, s0, spot, hrs, hv):
    """(score, why): score = move toward the sold strike / normal move; why set when the trigger fires."""
    mv = (spot / s0 - 1.0) if side == "CE" else (1.0 - spot / s0)
    sg = hv / math.sqrt(252.0) / math.sqrt(24.0) * math.sqrt(max(hrs, 0.25))
    z = mv / sg if sg > 0 else 0.0
    touch = spot >= strike if side == "CE" else spot <= strike
    why = "speed" if z >= Z else ("touch" if touch else "")
    return z, why


def quote(sym, G=get):
    t = G("/v2/tickers/%s" % sym)
    q = t.get("quotes") or {}
    return num(q.get("best_bid")), num(q.get("best_ask")), num(t.get("mark_price"))


def settle(exp, G=get):
    """average of the last 30 one-minute closes before expiry (as whatif.py)"""
    if time.time() < exp + 120:
        return None
    cs = G("/v2/history/candles", {"resolution": "1m", "symbol": "BTCUSD", "start": int(exp) - 1800, "end": int(exp)})
    cs = sorted([c for c in cs if c["time"] < exp], key=lambda c: c["time"])
    return sum(float(c["close"]) for c in cs[-30:]) / len(cs[-30:]) if len(cs) >= 20 else None


def outcome(l, st, S_exp):
    """one outcome row (list) or None when not ready (protection still open and not settled)."""
    ps = list(l["prot"].values())
    if not ps:
        return [l["night"], l["leg"], l["set"], l["side"], l["strike"], round(l["sold"], 4), l["t0"], "", 0, 0, 0, int(bool(st.get("fire"))),
                (st.get("fire") or {}).get("t", ""), round(st.get("zmax", 0), 2), "", 0, 0, 0, "no protection found in the log"]
    pq = sum(p["bq"] for p in ps); paid = sum(p["bcost"] for p in ps); fee = sum(p["fee"] for p in ps)
    back = sum(p["sval"] for p in ps); left = sum(max(p["bq"] - p["sq"], 0) for p in ps)
    if left > 1e-9:
        if S_exp is None:
            return None
        for p in ps:
            iv = max(S_exp - p["strike"], 0) if p["side"] == "CE" else max(p["strike"] - S_exp, 0)
            back += max(p["bq"] - p["sq"], 0) * iv
    actual = paid - back + fee
    f = st.get("fire")
    note = ""
    if not f:
        lazy = 0.0; ask = ""
    else:
        a = (f.get("asks") or {})
        miss = [s for s in l["prot"] if not a.get(s)]
        if miss:
            lazy, ask, note = None, "", "NO QUOTE at the trigger for %s - lazy would have been unprotected" % ",".join(miss)
        else:
            lazy = sum(a[s] * l["prot"][s]["bq"] for s in l["prot"]) - back + fee
            ask = "/".join("%g" % a[s] for s in l["prot"])
    sav = "" if lazy is None else round(actual - lazy, 4)
    return [l["night"], l["leg"], l["set"], l["side"], l["strike"], round(l["sold"], 4), l["t0"], "+".join(l["prot"]), round(pq, 4),
            round(paid, 4), round(back, 4), int(bool(f)), (f or {}).get("t", ""), round(st.get("zmax", 0), 2), ask,
            round(actual, 4), "" if lazy is None else round(lazy, 4), sav, note]


def append(path, head, rows):
    os.makedirs(OUT, exist_ok=True)
    new = not os.path.exists(path)
    with open(path, "a", newline="") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(head)
        w.writerows(rows)


def load():
    try:
        return json.load(open(STF))
    except Exception:
        return dict(legs={}, done=[])


def save(S):
    os.makedirs(OUT, exist_ok=True)
    tmp = STF + ".tmp"
    json.dump(S, open(tmp, "w"), indent=1)
    os.replace(tmp, STF)


def run(now=None, G=get, rows=None):
    now = now or time.time()
    rows = read_log() if rows is None else rows
    L = legs_of(rows)
    S = load()
    done = set(S.get("done", []))
    live = open_legs(L, now)
    keys = lambda l: "%s|%s" % (l["night"], l["leg"])
    todo = [l for l in L.values() if keys(l) not in done and (l in live or keys(l) in S["legs"])]
    if not todo:
        return S
    spot = None
    trig = []
    for l in live:
        k = keys(l)
        st = S["legs"].setdefault(k, dict(zmax=0.0))
        try:
            if "s0" not in st:
                st["s0"] = spot_at(ts(l["t0"]), G); st["hv"] = hv14_at(ts(l["t0"]), G)
            if not st.get("s0") or not st.get("hv"):
                st.pop("s0", None); continue
            if spot is None:
                spot = spot_now(G)
        except Exception as e:
            print("data not read (%s): %s" % (type(e).__name__, e)); continue
        hrs = (now - ts(l["t0"])) / 3600.0
        z, why = speed(l["side"], l["strike"], st["s0"], spot, hrs, st["hv"])
        st["zmax"] = max(st.get("zmax", 0.0), round(z, 3))
        if why and not st.get("fire"):
            f = dict(t=dt.datetime.fromtimestamp(now, IST).strftime("%Y-%m-%d %H:%M:%S"), spot=spot, z=round(z, 2), why=why, asks={})
            for sym, p in (l["prot"].items() or [("", None)]):
                b = a = m = None
                if sym:
                    try:
                        b, a, m = quote(sym, G)
                    except Exception as e:
                        print("quote not read for %s: %s" % (sym, e))
                    f["asks"][sym] = a if (a or 0) > 0 else None
                trig.append([l["night"], l["leg"], l["set"], l["side"], l["strike"], round(l["sold"], 4), l["t0"], round(st["s0"], 1),
                             round(st["hv"], 4), f["t"], round(hrs, 2), round(spot, 1), f["z"], why, sym,
                             (p["bcost"] / p["bq"]) if p and p["bq"] else "", b, a, m, "yes" if (a or 0) > 0 else "NO"])
            st["fire"] = f
            print("%s %s %s: trigger (%s) at BTC %.0f, z %.2f" % (f["t"], l["leg"], l["set"], why, spot, z))
    if trig:
        append(TRG, TF, trig)
    outs, Sx = [], {}
    for l in L.values():
        k = keys(l)
        if k in done or k not in S["legs"] or l in live:
            continue
        exp = expiry_ts(l["leg"])
        if exp not in Sx:
            try:
                Sx[exp] = settle(exp, G)
            except Exception:
                Sx[exp] = None
        o = outcome(l, S["legs"][k], Sx[exp])
        if o is None:
            continue
        outs.append(o); done.add(k); S["legs"].pop(k, None)
    if outs:
        append(OUTC, OF, outs)
    S["done"] = sorted(done)[-400:]
    save(S)
    return S


def report():
    if not os.path.exists(OUTC):
        print("lazylog: no finished legs yet"); return
    R = list(csv.DictReader(open(OUTC)))
    nights = sorted({r["night"] for r in R})
    sav = [float(r["saving_usd"]) for r in R if r["saving_usd"] not in ("", None)]
    fired = sum(1 for r in R if r["fired"] == "1"); nq = sum(1 for r in R if r["note"].startswith("NO QUOTE"))
    print("lazylog: %d nights, %d legs, trigger fired on %d legs, no quote at trigger %d" % (len(nights), len(R), fired, nq))
    print("lazy would have saved %+.2f USD in total (%+.2f per leg); worst leg %+.2f" % (sum(sav), sum(sav) / max(len(sav), 1), min(sav) if sav else 0))
    for n in nights[-10:]:
        s = [float(r["saving_usd"]) for r in R if r["night"] == n and r["saving_usd"] not in ("", None)]
        print("  %s  legs %d  saving %+.2f" % (n, sum(1 for r in R if r["night"] == n), sum(s)))


def openlegs():
    L = legs_of(read_log())
    o = open_legs(L, time.time())
    print("open sold legs in the live trade log: %d %s" % (len(o), " ".join(l["leg"] for l in o)))
    return len(o)


if __name__ == "__main__":
    a = sys.argv[1] if len(sys.argv) > 1 else "run"
    if a == "report":
        report()
    elif a == "openlegs":
        sys.exit(1 if openlegs() else 0)
    else:
        run()
