#!/usr/bin/env python3
"""Delta BTC option book, FAST only while BTC moves sharply (21-Dec-2026, Sudip 09:15). Public data only: no API key, no orders.
Works beside optbook_recorder.py (every 30 s / 5 min, 1-12 % out of the money), which misses a crash between two looks and drops
a sold option once BTC gets within 1 % of its strike.  Watches the BTCUSD quote by websocket. Starts recording when
  BTC moved >= 1.0 % within 5 min, or >= 2.0 % within 30 min (high to low of the window), or
  BTC is within 0.5 % of, or beyond, a strike the live seller has sold (reads state/night_nlive.json, never writes it).
Stops when none of these is true for 15 min.  Limits can be changed in ~/deltabot/crashbook/cfg.json, re-read every minute.
Records every 3 s (every 10 s after 2 h without a break): the options nearest to BTC in the next expiry on both sides, plus the
seller's own open legs, at most 100, 10 levels a side.  The feed is websocket, so the live seller's REST allowance is not used,
except one list per start and, if the option feed is silent for 20 s, one price list every 10 s.
crash_YYYYMMDD_HH.jsonl: {"t": ms, "sp": BTC mid, "why": reason, "o": {symbol: [[[bid, contracts]...], [[ask, contracts]...]]}}
 only options whose book changed since the last line; "full": 1 marks a line with all of them (every minute).  1 contract = 0.001 BTC.
 "rest": 1 = from the fallback price list (best bid / ask only).   events.csv: every start and stop.
Run: crashbook_recorder.py run | test SECONDS (forces recording, temporary folder, prints a summary)"""
import collections, datetime as dt, glob, gzip, json, os, shutil, socket, sys, tempfile, threading, time, urllib.parse, urllib.request
import websocket
_orig = socket.getaddrinfo
socket.getaddrinfo = lambda h, p, f=0, t=0, pr=0, fl=0: _orig(h, p, socket.AF_INET, t, pr, fl)
E = os.environ.get
WS = E("CB_WS", "wss://public-socket.india.delta.exchange")
API = E("CB_API", "https://api.india.delta.exchange")
H = os.path.expanduser("~/deltabot")
STATE = E("CB_STATE", os.path.join(H, "state", "night_nlive.json"))
CFG = dict(pct5=1.0, pct30=2.0, near=0.5, quiet_min=15, step=3, slow_step=10, slow_after_h=2, max_sym=100, levels=10, disk_min=20)
IST = 19800


def say(*a):
    print(time.strftime("%F %T", time.gmtime(time.time() + IST)), *a, file=sys.stderr, flush=True)


def load(p):
    try:
        return json.load(open(p))
    except Exception:
        return {}


def held():
    """[(symbol, 'S' or 'B', strike)] of the live seller's open legs"""
    out = []
    for l in load(STATE).get("legs", []) or []:
        try:
            if not l.get("closed") and l["sym"][:2] in ("C-", "P-"):
                out.append((l["sym"], l.get("dir"), float(l["sym"].split("-")[2])))
        except Exception:
            pass
    return out


class Feed(threading.Thread):
    """one websocket; on_msg gets every message; stop() ends it"""
    def __init__(self, channel, symbols, on_msg):
        super().__init__(daemon=True)
        self.sub = {"type": "subscribe", "payload": {"channels": [{"name": channel, "symbols": symbols}]}}
        self.on_msg, self.dead, self.ws = on_msg, False, None
        self.start()

    def run(self):
        fails = 0
        while not self.dead:
            try:
                self.ws = websocket.create_connection(WS, timeout=35)
                self.ws.send(json.dumps({"type": "enable_heartbeat"}))
                self.ws.send(json.dumps(self.sub))
                while not self.dead:
                    s = self.ws.recv()
                    if not s:
                        raise ConnectionError("closed")
                    m = json.loads(s)
                    if isinstance(m, dict):
                        if m.get("type") == "subscriptions" and "error" in s:
                            say("subscribe answer:", s[:300])
                        self.on_msg(m)
                        fails = 0
            except Exception as e:
                if not self.dead:
                    fails += 1
                    say(self.sub["payload"]["channels"][0]["name"], "reconnect:", repr(e)[:200])
            finally:
                try:
                    self.ws and self.ws.close()
                except Exception:
                    pass
            if not self.dead:
                time.sleep(min(60, 2 ** min(fails, 6)))

    def stop(self):
        self.dead = True
        try:
            self.ws and self.ws.close()
        except Exception:
            pass


def rest(path, params):
    req = urllib.request.Request(API + path + "?" + urllib.parse.urlencode(params), headers={"User-Agent": "crashbook/1"})
    return json.load(urllib.request.urlopen(req, timeout=8))["result"]


def chain(now):
    e = dt.datetime.fromtimestamp(now, dt.timezone.utc).replace(hour=12, minute=0, second=0, microsecond=0)
    if e.timestamp() <= now:
        e += dt.timedelta(days=1)
    return e.timestamp(), rest("/v2/tickers", {"contract_types": "call_options,put_options", "underlying_asset_symbols": "BTC", "expiry_date": e.strftime("%d-%m-%Y")})


def choose(ticks, spot, legs, n):
    own = [s for s, _, _ in legs]
    rest_ = []
    for t in ticks:
        p = str(t.get("symbol", "")).split("-")
        if len(p) == 4 and p[0] in "CP" and t["symbol"] not in own:
            rest_.append((abs(float(p[2]) / spot - 1), t["symbol"]))
    return (own + [s for _, s in sorted(rest_)])[:n]


class Trigger:
    def __init__(self):
        self.q = collections.deque()

    def add(self, t, p):
        self.q.append((t, p))
        while self.q and self.q[0][0] < t - 1800:
            self.q.popleft()

    def why(self, now, legs, c):
        if not self.q:
            return ""
        p = self.q[-1][1]
        for sec, lim, nm in ((300, c["pct5"], "5min"), (1800, c["pct30"], "30min")):
            w = [x for t, x in self.q if t >= now - sec]
            if w and (max(w) / min(w) - 1) * 100 >= lim:
                return "%s %.2f%%" % (nm, (max(w) / min(w) - 1) * 100)
        for s, d, k in legs:
            if d == "S" and ((p - k) if s[0] == "C" else (k - p)) / p * 100 >= -c["near"]:
                return "near sold " + s
        return ""


class Writer:
    def __init__(self, folder):
        self.dir = folder
        os.makedirs(folder, exist_ok=True)

    def line(self, obj):
        name = os.path.join(self.dir, "crash_" + time.strftime("%Y%m%d_%H", time.gmtime(time.time() + IST)) + ".jsonl")
        with open(name, "a") as f:
            f.write(json.dumps(obj, separators=(",", ":")) + "\n")

    def event(self, what, why, sp):
        p = os.path.join(self.dir, "events.csv")
        new = not os.path.exists(p)
        with open(p, "a") as f:
            f.write(("time_ist,event,reason,btc\n" if new else "") + "%s,%s,%s,%.1f\n" % (time.strftime("%F %T", time.gmtime(time.time() + IST)), what, why, sp))

    def pack(self):
        cur = "crash_" + time.strftime("%Y%m%d_%H", time.gmtime(time.time() + IST)) + ".jsonl"
        for p in glob.glob(os.path.join(self.dir, "crash_*.jsonl")):
            if os.path.basename(p) != cur:
                with open(p, "rb") as s, gzip.open(p + ".part", "wb", 6) as g:
                    shutil.copyfileobj(s, g, 65536)
                os.replace(p + ".part", p + ".gz")
                os.remove(p)


class Episode:
    """the option side while recording"""
    def __init__(self, spot, legs, c):
        self.c, self.book, self.lock, self.last = c, {}, threading.Lock(), {}
        self.spot0, self.legs0, self.t0 = spot, legs, time.time()
        self.rx, self.rest_t, self.full_t = time.time(), 0, 0
        self.exp, ticks = chain(time.time())
        self.syms = choose(ticks, spot, legs, int(c["max_sym"]))
        self.feed = Feed("ob_l2", self.syms, self.on)

    def on(self, m):
        if m.get("type") != "ob_l2":
            return
        n = int(self.c["levels"])
        b = [[[float(p), int(float(q))] for p, q in (m.get(k) or [])[:n]] for k in ("b", "a")]
        with self.lock:
            self.book[m["sy"]] = b
            self.rx = time.time()

    def stale(self, spot, legs):
        return abs(spot / self.spot0 - 1) > 0.025 or legs != self.legs0 or time.time() > self.exp

    def row(self, spot, why):
        now = time.time()
        out = {"t": int(now * 1000), "sp": spot, "why": why}
        if now - self.rx > 20:                               # option feed silent: ask for the plain price list instead
            if now - self.rest_t < 10:
                return None
            self.rest_t = now
            o = {}
            for t in chain(now)[1]:
                q = t.get("quotes") or {}
                if t["symbol"] in self.syms:
                    o[t["symbol"]] = [[[float(q.get(a) or 0), int(float(q.get(z) or 0))]] for a, z in (("best_bid", "bid_size"), ("best_ask", "ask_size"))]
            out.update(rest=1, o=o)
            return out
        full = now - self.full_t >= 60
        with self.lock:
            cur = dict(self.book)
        o = cur if full else {s: b for s, b in cur.items() if self.last.get(s) != b}
        self.last = cur
        if full:
            self.full_t = now
            out["full"] = 1
        out["o"] = o
        return out if o else None

    def stop(self):
        self.feed.stop()


def main():
    test = float(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[1] == "test" else 0
    folder = tempfile.mkdtemp(prefix="crashbook_") if test else os.path.expanduser(E("CB_DIR", "~/deltabot/crashbook"))
    W, T, ep, px = Writer(folder), Trigger(), None, {}

    def quote(m):
        if m.get("type") == "ob_l1" and m.get("bp") and m.get("ap"):
            px.update(p=(float(m["bp"]) + float(m["ap"])) / 2, t=time.time())
    Feed("ob_l1", ["BTCUSD"], quote)
    c, legs, slow_t, last_on, began, retry, lines, optrows, rows_rest, nxt = dict(CFG), [], 0, 0, 0, 0, 0, 0, 0, 0
    seen, end = set(), time.time() + test
    while not test or time.time() < end:
        time.sleep(1)
        now = time.time()
        try:
            if now - slow_t >= 60:
                slow_t = now
                c = dict(CFG, **{k: float(v) for k, v in load(os.path.join(folder, "cfg.json")).items() if k in CFG})
                W.pack()
                u = shutil.disk_usage(folder)
                room = u.free * 100 / u.total >= c["disk_min"]
            legs = held()
            if not px or now - px["t"] > 15:                 # no fresh BTC price: keep an episode going, start none
                fresh = False
            else:
                fresh = True
                T.add(now, px["p"])
            why = "test" if test else (T.why(now, legs, c) if fresh else "")
            if why and fresh:
                last_on, reason = now, why
            on = room and px and last_on and now - last_on < c["quiet_min"] * 60
            if on and ep and ep.stale(px["p"], legs):
                ep.stop(); ep = None
            if on and not ep and now >= retry:
                retry = now + 20
                ep = Episode(px["p"], legs, c)
                if not began:
                    began = now
                    W.event("start", reason, px["p"])
            if not on and (ep or began):
                ep and ep.stop()
                ep, began = None, 0
                W.event("stop", "quiet" if room else "disk low", px.get("p", 0))
            if ep and now >= nxt:
                nxt = now + (c["step"] if now - began < c["slow_after_h"] * 3600 else c["slow_step"]) - 0.5
                r = ep.row(px["p"], why or "after")
                if r:
                    W.line(r)
                    lines += 1; optrows += len(r["o"]); rows_rest += r.get("rest", 0); seen |= set(r["o"])
        except Exception as e:
            say("error:", repr(e)[:300])
            time.sleep(5)
    size = sum(os.path.getsize(p) for p in glob.glob(folder + "/crash_*.jsonl"))
    asked = len(ep.syms) if ep else 0
    print("BTC %s | options asked %d, received %d | lines %d (%d from the fallback list) | %.0f KB in %d s | seller's open legs %d" % (px.get("p"), asked, len(seen), lines, rows_rest, size / 1024, test, len(legs)))
    ok = asked >= 20 and len(seen) >= 0.8 * asked and lines >= test / 6 and rows_rest == 0
    print("TEST PASSED" if ok else "TEST FAILED")
    shutil.rmtree(folder, ignore_errors=True)
    sys.stdout.flush()
    os._exit(0 if ok else 1)


if __name__ == "__main__":
    main()
