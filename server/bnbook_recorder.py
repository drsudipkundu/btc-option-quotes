#!/usr/bin/env python3
"""Binance + Delta BTC order-book recorder on ONE clock (21-Dec-2026). Public data only: no API key, no orders, reads no bot file.
Purpose: measure later whether the Binance book / price leads Delta India, by how long, and how many false alarms.
Files in ~/deltabot/bnbook/ (finished hours are gzipped, times are IST in the names):
 fast_YYYYMMDD_HH.jsonl  one line per 200 ms, a list in the order of FIELDS (first line of each file = {"fields": [...]})
 wide_YYYYMMDD_HH.jsonl  one line per 10 s: Binance futures book, 1000 levels a side, BTC per $10 row (row r = r*10 .. r*10+10)
b_ = Binance BTCUSDT perpetual, d_ = Delta India BTCUSD perpetual. All sizes in BTC. *_age = ms since that feed last spoke.
A feed that is silent too long is written as null, never as an old price.
Run: bnbook_recorder.py run | bnbook_recorder.py test SECONDS   (test writes to a temporary folder and prints a summary)"""
import glob, gzip, json, os, shutil, socket, sys, tempfile, threading, time, urllib.request
import websocket
_orig = socket.getaddrinfo                                  # IPv4 only, same lesson as the other recorders
socket.getaddrinfo = lambda h, p, f=0, t=0, pr=0, fl=0: _orig(h, p, socket.AF_INET, t, pr, fl)

E = os.environ.get
BOOK_URL = E("BB_BOOK", "wss://fstream.binance.com/public/ws/btcusdt@depth20@100ms")
TRADE_URL = E("BB_TRADE", "wss://fstream.binance.com/market/ws/btcusdt@aggTrade")
DELTA_URL = E("BB_DELTA", "wss://public-socket.india.delta.exchange")
WIDE_URL = E("BB_WIDE", "https://fapi.binance.com/fapi/v1/depth?symbol=BTCUSDT&limit=1000")
STEP = 0.2
WIDE_SEC, WIDE_BIN = 10, 10
STALE_B, STALE_D = 3.0, 12.0                                # Delta repeats an unchanged quote at most every 5 s
DISK_MIN = 20.0                                             # percent free; below this nothing is written
FIELDS = ["t_ms", "b_bid", "b_ask", "b_bidq", "b_askq", "b_bid20", "b_ask20", "b_buy", "b_sell", "b_lag", "b_age",
          "d_bid", "d_ask", "d_bidq", "d_askq", "d_buy", "d_sell", "d_lag", "d_age"]
lock = threading.Lock()
B, D = {}, {}
V = dict(bb=0.0, bs=0.0, db=0.0, ds=0.0)
N = dict(book=0, trade=0, dbook=0, dtrade=0, wide=0, drops=0)


def on_book(m):
    b, a = m.get("b"), m.get("a")
    if not b or not a:
        return
    now = time.time()
    r = dict(bid=float(b[0][0]), ask=float(a[0][0]), bq=float(b[0][1]), aq=float(a[0][1]),
             b20=sum(float(x[1]) for x in b), a20=sum(float(x[1]) for x in a), lag=int(now * 1000 - m["E"]), rx=now)
    with lock:
        B.update(r)
        N["book"] += 1


def on_trade(m):
    if m.get("e") != "aggTrade":
        return
    q = float(m["q"])
    with lock:
        V["bs" if m["m"] else "bb"] += q                    # m true = the buyer was waiting, so a seller hit the bid
        N["trade"] += 1


def on_delta(m):
    k = m.get("type")
    if k == "ob_l1":
        if m.get("bp") is None or m.get("ap") is None:
            return
        now = time.time()
        r = dict(bid=float(m["bp"]), ask=float(m["ap"]), bq=float(m["bs"]) / 1000, aq=float(m["as"]) / 1000,
                 lag=int(now * 1000 - m["ts"] / 1000), rx=now)
        with lock:
            D.update(r)
            N["dbook"] += 1
    elif k == "trades":
        with lock:
            V["db" if m["r"] == "t" else "ds"] += float(m["s"]) / 1000      # r = role of the buyer
            N["dtrade"] += 1


def feed(name, url, handler, hello=(), quiet=20):
    fails = 0
    while True:
        ws = None
        try:
            ws = websocket.create_connection(url, timeout=quiet)
            for h in hello:
                ws.send(json.dumps(h))
            while True:
                s = ws.recv()                               # raises after `quiet` seconds of silence -> reconnect
                if not s:
                    raise ConnectionError("closed")
                m = json.loads(s)
                if isinstance(m, dict):
                    handler(m)
                    fails = 0
        except Exception as e:
            fails += 1
            with lock:
                N["drops"] += 1
            print(time.strftime("%F %T"), name, "reconnect:", repr(e)[:200], file=sys.stderr, flush=True)
        finally:
            try:
                ws and ws.close()
            except Exception:
                pass
        time.sleep(min(60, 2 ** min(fails, 6)))


def line(t_ms):
    now = time.time()
    with lock:
        b, d, v = dict(B), dict(D), dict(V)
        for k in V:
            V[k] = 0.0
    out = [t_ms]
    if b and now - b["rx"] <= STALE_B:
        out += [b["bid"], b["ask"], b["bq"], b["aq"], round(b["b20"], 3), round(b["a20"], 3), round(v["bb"], 4), round(v["bs"], 4), b["lag"], int((now - b["rx"]) * 1000)]
    else:
        out += [None] * 10
    if d and now - d["rx"] <= STALE_D:
        out += [d["bid"], d["ask"], round(d["bq"], 3), round(d["aq"], 3), round(v["db"], 3), round(v["ds"], 3), d["lag"], int((now - d["rx"]) * 1000)]
    else:
        out += [None] * 8
    return out


class Out:
    def __init__(self, folder, kind, head=None):
        self.dir, self.kind, self.head, self.hour, self.f = folder, kind, head, None, None

    def write(self, obj):
        h = time.strftime("%Y%m%d_%H", time.gmtime(time.time() + 19800))
        if h != self.hour:
            if self.f:
                self.f.close()
            p = os.path.join(self.dir, "%s_%s.jsonl" % (self.kind, h))
            for old in glob.glob(os.path.join(self.dir, self.kind + "_*.jsonl")):
                if old != p:
                    threading.Thread(target=pack, args=(old,), daemon=True).start()
            new = not os.path.exists(p)
            self.f, self.hour = open(p, "a", buffering=65536), h
            if new and self.head:
                self.f.write(json.dumps(self.head) + "\n")
        self.f.write(json.dumps(obj, separators=(",", ":")) + "\n")

    def flush(self):
        self.f and self.f.flush()


def pack(p):
    try:
        with open(p, "rb") as s, gzip.open(p + ".part", "wb", 6) as g:
            shutil.copyfileobj(s, g, 65536)
        os.replace(p + ".part", p + ".gz")
        os.remove(p)
    except Exception as e:
        print("gzip failed:", p, repr(e), file=sys.stderr, flush=True)


def rows(levels):
    m = {}
    for p, q in levels:
        r = int(float(p) // WIDE_BIN)
        m[r] = m.get(r, 0.0) + float(q)
    lo, hi = min(m), max(m)
    return lo, [round(m.get(r, 0.0), 2) for r in range(lo, hi + 1)]


def wide(out):
    while True:
        t0, pause = time.time(), 0
        try:
            j = json.load(urllib.request.urlopen(urllib.request.Request(WIDE_URL, headers={"User-Agent": "bnbook/1"}), timeout=8))
            b0, b = rows(j["bids"]); a0, a = rows(j["asks"])
            if disk_ok():
                out.write({"t": int(t0 * 1000), "bin": WIDE_BIN, "b0": b0, "bids": b, "b_far": float(j["bids"][-1][0]),
                           "a0": a0, "asks": a, "a_far": float(j["asks"][-1][0])})
                out.flush()
                N["wide"] += 1
        except Exception as e:
            pause = 300 if getattr(e, "code", 0) in (418, 429) else 20      # asked to slow down: back off properly
            print(time.strftime("%F %T"), "wide book:", repr(e)[:200], file=sys.stderr, flush=True)
        time.sleep(max(pause, WIDE_SEC - (time.time() - t0)))


def disk_ok(folder=os.path.expanduser("~")):
    u = shutil.disk_usage(folder)
    return u.free * 100.0 / u.total >= DISK_MIN


def start(folder):
    os.makedirs(folder, exist_ok=True)
    sub = {"type": "subscribe", "payload": {"channels": [{"name": "ob_l1", "symbols": ["BTCUSD"]}, {"name": "trades", "symbols": ["BTCUSD"]}]}}
    for a in (("binance book", BOOK_URL, on_book), ("binance trades", TRADE_URL, on_trade),
              ("delta", DELTA_URL, on_delta, ({"type": "enable_heartbeat"}, sub), 35)):
        threading.Thread(target=feed, args=a, daemon=True).start()
    threading.Thread(target=wide, args=(Out(folder, "wide"),), daemon=True).start()


def loop(folder, seconds=None):
    start(folder)
    out, t_end, n, ok, res = Out(folder, "fast", {"fields": FIELDS}), seconds and time.time() + seconds, 0, disk_ok(), []
    k = int(time.time() / STEP) + 1
    while not t_end or time.time() < t_end:
        d = k * STEP - time.time()
        if d > 0:
            time.sleep(d)
        elif d < -1:                                        # fell behind: skip on, never write catch-up lines
            k = int(time.time() / STEP) + 1
            continue
        x = line(int(round(k * STEP * 1000)))
        k += 1; n += 1
        if n % 300 == 0:
            ok = disk_ok(); out.flush()
        if ok and (x[1] is not None or x[11] is not None):
            out.write(x)
        if t_end:
            res.append(x)
    out.flush()
    return res


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "test":
        tmp = tempfile.mkdtemp(prefix="bnbook_")
        r = loop(tmp, float(sys.argv[2]))
        both = [x for x in r if x[1] is not None and x[11] is not None]
        print("lines", len(r), "| both exchanges present", len(both), "| messages", N)
        if both:
            print("last:", dict(zip(FIELDS, both[-1])))
        gap = both and abs(both[-1][1] / both[-1][11] - 1)
        good = len(both) >= 0.5 * len(r) and N["trade"] > 0 and N["wide"] > 0 and gap < 0.02
        shutil.rmtree(tmp, ignore_errors=True)
        print("TEST PASSED" if good else "TEST FAILED")
        sys.stdout.flush()
        os._exit(0 if good else 1)
    loop(os.path.expanduser(E("BB_DIR", "~/deltabot/bnbook")))


if __name__ == "__main__":
    main()
