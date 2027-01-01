"""Stage 71 self-tests: stop on Delta at once after every sale, off at once after the hedge. Harness of selftest_estop.py.
old: estop self-tests (built on the v7 harness). No network, no real orders: a fake exchange client in a temp folder.
Run:  python selftest_v7.py            (from the folder that holds nightlive.py, nightlogic.py, nightv7.py, sizing_v7.py, autosize.py)
"""
import os, sys, json, tempfile, shutil, datetime as dt, time
HERE = os.path.dirname(os.path.abspath(__file__))
TMP = tempfile.mkdtemp(prefix="v7test_")
os.makedirs(os.path.join(TMP, "state")); os.makedirs(os.path.join(TMP, "logs"))
os.environ["BOT_HOME"] = TMP
os.environ["NIGHT_FAR_CFG"] = os.path.join(TMP, "state", "night_far.json")
sys.path.insert(0, HERE)
import nightlogic as NL, nightlive as LV, nightv7 as NV7, sizing_v7 as SZ, guard
IST = NL.IST
EXP = dt.datetime(2026, 12, 3, 12, 0, tzinfo=dt.timezone.utc).timestamp()
RES = []


def jw(name, v):
    json.dump(v, open(os.path.join(TMP, "state", name), "w"))


class Fake:
    """fake Delta: option prices from a simple curve around the spot; fills at the touch"""
    def __init__(self):
        self.spot, self.pos, self.ords, self.nid = 60000.0, {}, {}, 1
        self.no_hedge, self.thin, self.full, self.placed = False, False, set(), []

    def px(self, typ, k):
        d = (self.spot - k) / self.spot if typ == "PE" else (k - self.spot) / self.spot   # how far out of the money
        if self.thin:
            return max(1.0, 12.0 - 400 * max(0.0, d))
        return max(2.0, 900.0 * (2.718281828 ** (-max(-0.02, d) / 0.016)))

    def chain(self):
        out = []
        for k in range(48000, 72001, 200):
            for typ in ("PE", "CE"):
                m = self.px(typ, k)
                sym = "%s-BTC-%d-031226" % ("P" if typ == "PE" else "C", k)
                d = (self.spot - k) / self.spot if typ == "PE" else (k - self.spot) / self.spot
                ask = round(m * 1.04, 1)
                if self.no_hedge and d > 0.05:
                    ask = 0.0
                out.append(dict(sym=sym, typ=typ, strike=float(k), exp=EXP, bid=round(m * 0.96, 1), ask=ask, mark=m, iv=0.5,
                                oi=3e7 if sym in self.full else 1e5, ro=False))
        return out

    def _o(self, sym):
        return next(o for o in self.chain() if o["sym"] == sym)

    def ticker(self, sym):
        o = self._o(sym)
        return dict(bid=o["bid"], ask=o["ask"], mark=o["mark"], tick=0.1)

    def _http(self, m, path, params=None):
        o = self._o(path.split("/")[-1])
        return {"result": {"buy": [{"price": o["bid"], "size": 100000}] if o["bid"] > 0 else [],
                           "sell": [{"price": o["ask"], "size": 100000}] if o["ask"] > 0 else []}}

    def positions(self):
        return {k: v for k, v in self.pos.items() if v}

    def place(self, sym, side, size, price, reduce_only=False, cid=None):
        t = self.ticker(sym)
        touch = t["ask"] if side == "buy" else t["bid"]
        cross = touch > 0 and (price >= touch - 1e-9 if side == "buy" else price <= touch + 1e-9)
        o = dict(id=self.nid, state="open", size=size, unfilled=size, filled=0, avg=0.0, fee=0.0, reason="")
        self.nid += 1
        if cross:
            o.update(state="closed", unfilled=0, filled=size, avg=touch, fee=0.01 * size)
            self.pos[sym] = self.pos.get(sym, 0) + (size if side == "buy" else -size)
            if not reduce_only:
                self.placed.append((sym, side, size, self.spot))
        self.ords[o["id"]] = o
        return dict(o)

    def order(self, oid):
        return dict(self.ords[oid])

    def cancel(self, oid, sym):
        if self.ords[oid]["state"] == "open":
            self.ords[oid]["state"] = "cancelled"


def ind(moved=True, up=True):
    hv = 0.45 if moved else 0.20
    return dict(c1=60000.0, c2=59000.0 if up else 61000.0, sma50=55000.0 if up else 65000.0, hv14=hv, hv7=0.45, hv365=0.9, h1=60500.0, l1=58800.0,
                atr=2500.0, day=0, sl_acc=0.0, rsi4h=50.0)


def setup(base=0.05, v7=None, cap=None, wing=0.04, flagmode="off"):
    for f in os.listdir(os.path.join(TMP, "state")):
        os.remove(os.path.join(TMP, "state", f))
    jw("night_live_cfg.json", dict(armed=True, acct="t", base=base, base_big=base, client="paper", rule="v5asl", wing=wing, wing_polite_s=0,
                                   polite_s=0, retry_wait_s=0, juice=0.0, flagmode=flagmode))
    jw("night_far.json", dict(on=True, k=0.125, hedge_min=0.015))
    lim = dict(max_order_btc=5.0, max_open_btc=20.0, daily_loss_usd=60.0)
    if cap is not None:
        lim["max_sold_night_btc"] = cap
    jw("limits.json", lim)
    jw("night_brake.json", dict(on=False))
    jw("night_v7.json", dict(NV7.DEF, **(v7 or {})))
    cl = Fake()
    msgs = []
    clock = [dt.datetime(2026, 12, 2, 23, 30, 5, tzinfo=IST)]
    n = LV.LiveNight(cl, base, lambda s, b="": msgs.append(s + " | " + b), lambda *a: None, sleep=lambda s: None, now_fn=lambda: clock[0])
    return n, cl, msgs, clock


def tick(n, cl, clock, hhmm, spot=None, I=None, stopped=False, day=3):
    if spot is not None:
        cl.spot = spot
    h, m = hhmm // 100, hhmm % 100
    clock[0] = dt.datetime(2026, 12, 2 if h >= 12 else day, h, m, 5, tzinfo=IST)
    for l in n.S.get("legs", []):
        pass
    v = n.S.get("v7")
    if v:
        v["try_at"] = 0
    n.step(clock[0], cl.spot, cl.chain(), I or ind(), stopped)


def sold(n, side="PE"):
    return [(l["strike"], l["qty"]) for l in n.S["legs"] if l["dir"] == "S" and l["side"] == side and l.get("kind") not in ("wing", "ins")]


def wings(n):
    return [(l["strike"], l["qty"], l["cover"]) for l in n.S["legs"] if l.get("kind") == "wing"]


def check(name, cond, detail=""):
    RES.append((name, bool(cond), detail))
    print("%-4s %s %s" % ("PASS" if cond else "FAIL", name, ("| " + str(detail)) if detail else ""))


def tot(n, side="PE"):
    return round(sum(q for _, q in sold(n, side)), 3)




import estop_live as ES


class FakeX(Fake):
    """adds Delta stop orders: _p POST (stop-limit), GET order list, trigger on spot, fills at ask if ask <= limit"""
    def __init__(self):
        Fake.__init__(self)
        self.stops = {}
        self.refuse = False

    def _p(self, meth, path, params=None, body=None):
        if path == "/v2/orders" and meth == "POST":
            assert body.get("stop_order_type") == "stop_loss_order" and body.get("reduce_only") == "true" and body["side"] == "buy"
            if self.refuse:
                raise RuntimeError("HTTP 400 test refusal")
            o = dict(id=self.nid, state="pending", size=int(body["size"]), unfilled=int(body["size"]), filled=0, avg=0.0, fee=0.0, reason="",
                     sym=body["product_symbol"], trig=float(body["stop_price"]), limit=float(body["limit_price"]), cid=body["client_order_id"])
            self.nid += 1
            self.ords[o["id"]] = o
            self.stops[o["id"]] = o
            return {"result": {"id": o["id"]}}
        if path == "/v2/orders" and meth == "GET":
            return {"result": [dict(id=o["id"], client_order_id=o.get("cid"), product_symbol=o.get("sym"), side="buy")
                               for o in self.ords.values() if o["state"] in ("open", "pending")]}
        raise AssertionError((meth, path))

    def move(self, spot):
        """BTC moves: pending stops whose trigger is crossed fire (fill at the ask when ask <= limit, never beyond the short)"""
        self.spot = spot
        for o in self.stops.values():
            if o["state"] != "pending":
                continue
            put = o["sym"].startswith("P-")
            if (put and spot <= o["trig"]) or (not put and spot >= o["trig"]):
                t = self.ticker(o["sym"])
                short = -min(0, self.pos.get(o["sym"], 0))
                n = min(o["size"], short)
                if 0 < t["ask"] <= o["limit"] and n > 0:
                    o.update(state="closed", unfilled=o["size"] - n, filled=n, avg=t["ask"], fee=0.01 * n)
                    self.pos[o["sym"]] = self.pos.get(o["sym"], 0) + n
                else:
                    o["state"] = "open"

    def cancel(self, oid, sym):
        if self.ords[oid]["state"] in ("open", "pending"):
            self.ords[oid]["state"] = "cancelled"

    def pending(self):
        return [o for o in self.stops.values() if o["state"] in ("open", "pending")]


def fresh():
    n, cl, msgs, clock = setup(v7=dict(split=False))
    cl2 = FakeX(); n.cl = cl2
    n.S.update(night="2026-12-02", exp=EXP, legs=[], next_id=1, total_pnl=0.0)
    n.ch = cl2.chain()
    return n, cl2, msgs, clock


def add(n, cl, side, k, d, kind, q, entry, cover=None):
    sym = "%s-BTC-%d-031226" % ("C" if side == "CE" else "P", k)
    leg = dict(id=n.S["next_id"], set="trend" if kind != "wing" else "wing", kind=kind, side=side, sym=sym, strike=float(k), qty=q, dir=d,
               entry=entry, t="x", closed=False, exit=None, fee=0.0)
    if cover is not None: leg["cover"] = cover
    n.S["next_id"] += 1; n.S["legs"].append(leg)
    cl.pos[sym] = cl.pos.get(sym, 0) + (int(round(q / 0.001)) * (-1 if d == "S" else 1))
    return leg


def at(h, m, day=3):
    return dt.datetime(2026, 12, 2 if h >= 12 else day, h, m, 5, tzinfo=IST)


def run(n, now, spot):
    n.S.setdefault("estop", {})["t"] = 0
    n.ch = n.cl.chain()
    return ES.tick(n, now, spot)


def ok_books(n):
    return guard.reconcile(n.real_positions(), guard.expected_positions([n])) == []



EV = []
def spy(cl):
    p0, pl0, c0 = cl._p, cl.place, cl.cancel
    def _p(meth, path, params=None, body=None):
        r = p0(meth, path, params, body)
        if meth == "POST": EV.append(("STOP", body["product_symbol"], int(body["size"]), float(body["stop_price"])))
        return r
    def place(sym, side, size, price, reduce_only=False, cid=None):
        o = pl0(sym, side, size, price, reduce_only, cid)
        if o["filled"]: EV.append(("SELL" if side == "sell" else "BUY", sym, o["filled"]))
        return o
    def cancel(oid, sym):
        was = cl.ords[oid]["state"]; c0(oid, sym)
        if oid in cl.stops and was in ("open", "pending"): EV.append(("STOPOFF", sym))
    cl._p, cl.place, cl.cancel = _p, place, cancel
def opt(cl, typ, k): return next(o for o in cl.chain() if o["typ"] == typ and o["strike"] == float(k))
def go(hedge=True, k=63000, kind="main", key="trend", spot=60000.0, q=0.05, pre=None):
    n, cl, msgs, clock = fresh(); cl.spot = spot; cl.no_hedge = not hedge; EV.clear(); spy(cl); clock[0] = at(23, 35, 2); n.ch = cl.chain()
    if pre: pre(n, cl)
    ES._st(n)["t"] = clock[0].timestamp()          # the one-minute look has just run: only the new hook can act now
    leg = n._open(clock[0], spot, key, kind, "CE", opt(cl, "CE", k), q, "S", "test")
    return n, cl, msgs, clock, leg

n, cl, msgs, clock, leg = go()
i = [e[0] for e in EV]
check("A1 order of events: SELL, then STOP on Delta, then hedge BUY, then stop taken off", i[:4] == ["SELL", "STOP", "BUY", "STOPOFF"], EV)
check("A2 the stop covers the whole sale (50 contracts) at the sold strike + 0.5 %", EV[1][2] == 50 and abs(EV[1][3] - 63315.0) < 0.6, EV[1])
check("A3 hedge bought in full: no stop left on Delta, none in the bot's record", cl.pending() == [] and n.S["estop"]["stops"] == {} and abs(sum(q for k, q, c in wings(n)) - 0.05) < 1e-9, (cl.pending(), wings(n)))
check("A4 books match Delta, no halt", ok_books(n) and not n.S.get("halt"))

n, cl, msgs, clock, leg = go(hedge=False)
p = cl.pending()
check("B1 no hedge on offer: the stop stays on Delta at once (no wait for the next minute)", [e[0] for e in EV][:2] == ["SELL", "STOP"] and len(p) == 1 and p[0]["size"] == 50 and abs(p[0]["trig"] - 63315.0) < 0.6, (EV, p))
cl.move(63320.0); n.ch = cl.chain(); ES.sync(n, at(23, 40, 2))
check("B2 BTC runs past the trigger before any hedge: Delta buys the option back, the bot books it", leg["closed"] and cl.pos.get(leg["sym"], 0) == 0 and any("EXCHANGE STOP filled" in m for m in msgs), (leg["closed"], cl.pos.get(leg["sym"])))

n, cl, msgs, clock = fresh(); cl.spot = 60000.0; EV.clear(); spy(cl); clock[0] = at(23, 35, 2); n.ch = cl.chain(); ES._st(n)["t"] = clock[0].timestamp()
pl = cl.place; got = [0]
def place_half(sym, side, size, price, reduce_only=False, cid=None):
    if side == "buy" and not reduce_only:
        size = min(size, 20 - got[0])                                       # only 20 contracts of hedge can be bought tonight
        if size <= 0:
            o = pl(sym, side, 1, 0.0001, reduce_only, cid); cl.ords[o["id"]]["state"] = "cancelled"; return dict(cl.ords[o["id"]])
        o = pl(sym, side, size, price, reduce_only, cid); got[0] += o["filled"]; return o
    return pl(sym, side, size, price, reduce_only, cid)
cl.place = place_half
leg = n._open(clock[0], 60000.0, "trend", "main", "CE", opt(cl, "CE", 63000), 0.05, "S", "test")
cov = int(round(sum(q for k, q, c in wings(n)) * 1000)); p = cl.pending()
check("C1 hedge bought only in part: the stop is made smaller at once to the unprotected rest", 0 < cov < 50 and len(p) == 1 and p[0]["size"] == 50 - cov, (cov, [(o["size"], o["state"]) for o in cl.stops.values()]))

n, cl, msgs, clock = fresh(); cl.spot = 60000.0; cl.refuse = True; EV.clear(); spy(cl); clock[0] = at(23, 35, 2); n.ch = cl.chain(); ES._st(n)["t"] = clock[0].timestamp()
leg = n._open(clock[0], 60000.0, "trend", "main", "CE", opt(cl, "CE", 63000), 0.05, "S", "test")
check("D1 Delta refuses the stop order: the sale stands, the hedge is bought all the same, told once", leg is not None and abs(sum(q for k, q, c in wings(n)) - 0.05) < 1e-9 and sum("exchange stop NOT placed" in m for m in msgs) == 1 and not n.S.get("halt"), ([m for m in msgs if "NOT" in m], wings(n)))
zt = ES.tick
def boom(*a, **k): raise RuntimeError("estop broken")
ES.tick = boom
n, cl, msgs, clock, leg = go()
ES.tick = zt
check("D2 the stop code itself fails: sale and hedge go on as before", leg is not None and abs(sum(q for k, q, c in wings(n)) - 0.05) < 1e-9 and not n.S.get("halt"), wings(n))

def main_hedged(n, cl):
    A = add(n, cl, "CE", 63000, "S", "main", 0.05, 20.0); add(n, cl, "CE", 65600, "B", "wing", 0.05, 3.0, cover=A["id"])
n, cl, msgs, clock, leg = go(hedge=False, k=66000, kind="tleg", key="tleg", spot=63500.0, q=0.025, pre=main_hedged)
p = cl.pending()
check("E1 trend leg sold with BTC already past the main strike: its stop sits at ITS OWN strike + 0.5 %, not fired at once", len(p) == 1 and p[0]["sym"] == leg["sym"] and abs(p[0]["trig"] - 66330.0) < 0.6 and not leg["closed"] and p[0]["state"] == "pending", [(o["sym"], o["trig"], o["state"]) for o in cl.stops.values()])
n, cl, msgs, clock, leg = go(hedge=False, k=66000, kind="touch", key="smart", spot=63500.0, q=0.025, pre=main_hedged)
p = cl.pending()
check("E2 smart strangle leg: the same", len(p) == 1 and abs(p[0]["trig"] - 66330.0) < 0.6, [(o["sym"], o["trig"]) for o in p])
def main_bare(n, cl): add(n, cl, "CE", 63000, "S", "main", 0.05, 20.0)
n, cl, msgs, clock, leg = go(hedge=False, k=64000, kind="main", key="trend", spot=60000.0, q=0.025, pre=main_bare)
t = sorted(round(o["trig"]) for o in cl.pending())
check("E3 main legs keep the old rule: every unprotected main leg of the side is stopped at the nearest sold strike + 0.5 %", t == [63315, 63315], t)
n, cl, msgs, clock = fresh(); cl.spot = 57500.0; clock[0] = at(23, 35, 2); n.ch = cl.chain()
A = add(n, cl, "PE", 58000, "S", "main", 0.05, 20.0); add(n, cl, "PE", 55600, "B", "wing", 0.05, 3.0, cover=A["id"]); B = add(n, cl, "PE", 55000, "S", "tleg", 0.025, 30.0)
W = ES.want(n, 57500.0, clock[0].timestamp(), ES.ecfg())
check("E4 put side trend leg: own strike - 0.5 %", list(W) == [B["sym"]] and abs(W[B["sym"]]["trig"] - 54725.0) < 0.6, W)

n, cl, msgs, clock = fresh(); cl.spot = 60000.0; clock[0] = at(23, 35, 2); n.ch = cl.chain(); A = add(n, cl, "CE", 63000, "S", "main", 0.05, 20.0)
ES._st(n)["t"] = clock[0].timestamp(); r0 = ES.tick(n, clock[0], 60000.0); a = len(cl.pending()); ES.tick(n, clock[0], 60000.0, force=True)
check("F1 without force the one-minute wait holds; with force the stop is placed now", r0 is False and a == 0 and len(cl.pending()) == 1, (r0, a, len(cl.pending())))
n2, cl2, msgs2, _ = setup(v7=dict(split=False)); n2.S.update(night="2026-12-02", exp=EXP, legs=[], next_id=1); n2.ch = cl2.chain()
l2 = n2._open(at(23, 35, 2), 60000.0, "trend", "main", "CE", opt(cl2, "CE", 63000), 0.05, "S", "test")
check("F2 paper copies: sale and hedge as before, no stop order code runs", l2 is not None and not hasattr(cl2, "stops"))
src = open(os.path.join(HERE, "estop_live.py")).read(); s2 = open(os.path.join(HERE, "nightlive.py")).read()
check("F3 only reduce-only stop buys are ever sent; the hook sits before and after the hedge buy", src.count('"POST"') == 1 and '"reduce_only": "true"' in src and s2.count("self._estop_now(now, spot") == 2)
fails = [r for r in RES if not r[1]]
print("S71 SELFTEST: %d checks, %d failed" % (len(RES), len(fails)))
sys.exit(1 if fails else 0)
