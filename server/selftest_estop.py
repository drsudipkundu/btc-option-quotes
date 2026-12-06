"""estop self-tests (built on the v7 harness). No network, no real orders: a fake exchange client in a temp folder.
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


# A: unprotected call -> one stop on Delta, trigger 0.5 % beyond the sold strike, limit >= 3 x sale
n, cl, msgs, clock = fresh(); cl.spot = 60000
A = add(n, cl, "CE", 63000, "S", "main", 0.05, 20.0)
run(n, at(23, 35, 2), 60000)
p = cl.pending()
check("A1 one stop placed for the unprotected 50 contracts", len(p) == 1 and p[0]["size"] == 50 and p[0]["sym"] == A["sym"], p)
check("A2 trigger = sold strike + 0.5 %", abs(p[0]["trig"] - 63315.0) < 0.6, p[0]["trig"])
check("A3 limit at least 3 x sale price and covers time value", p[0]["limit"] >= 60.0, p[0]["limit"])
check("A4 tagged nstop-", p[0]["cid"].startswith("nstop-"))
run(n, at(23, 36, 2), 60000)
check("A5 nothing changed -> no new order", len(cl.pending()) == 1 and len(cl.stops) == 1)
# B: part protected -> re-sized; fully protected -> cancelled
w1 = add(n, cl, "CE", 65400, "B", "wing", 0.02, 5.0, A["id"])
run(n, at(23, 40, 2), 60000)
p = cl.pending()
check("B1 20 protected -> stop now 30 contracts (old one cancelled)", len(p) == 1 and p[0]["size"] == 30 and len(cl.stops) == 2, [(o["size"], o["state"]) for o in cl.stops.values()])
w2 = add(n, cl, "CE", 65400, "B", "wing", 0.03, 5.0, A["id"])
run(n, at(23, 45, 2), 60000)
check("B2 fully protected -> no stop on Delta", cl.pending() == [] and n.S["estop"]["stops"] == {})
# C: bot alive: crash guard protection (ins) on the side -> stop cancelled
n, cl, msgs, clock = fresh(); cl.spot = 60000
A = add(n, cl, "CE", 63000, "S", "main", 0.05, 20.0)
run(n, at(23, 35, 2), 60000)
add(n, cl, "CE", 65600, "B", "ins", 0.05, 30.0)
run(n, at(23, 50, 2), 60000)
check("C1 crash-guard protection bought -> stop cancelled", cl.pending() == [])
# D: bot down: BTC jumps through the trigger, Delta fills the stop; on restart sync books it before the position check
n, cl, msgs, clock = fresh(); cl.spot = 60000
A = add(n, cl, "CE", 63000, "S", "main", 0.05, 20.0)
run(n, at(23, 35, 2), 60000)
cl.move(63320)
check("D0 exchange filled while the bot was down", cl.pos.get(A["sym"], 0) == 0, cl.pos.get(A["sym"]))
check("D1 before sync: Delta and the bot disagree (would halt)", not ok_books(n))
n.S["halt"] = None
ok = n.check_books("test")
check("D2 check_books books the fill first: no mismatch, no halt", ok and not n.S.get("halt") and A["closed"], (ok, n.S.get("halt"), A["closed"]))
check("D3 booked as EXIT-EXCHANGE-STOP and told", any("EXCHANGE STOP filled" in m for m in msgs), [m for m in msgs if "EXCHANGE" in m])
run(n, at(1, 0), 63320)
check("D4 nothing left to place after the fill", cl.pending() == [])
# E: partial: 2 legs same option, one protected -> only the unprotected part on the stop; fill books unprotected leg first
n, cl, msgs, clock = fresh(); cl.spot = 60000
A = add(n, cl, "CE", 63000, "S", "main", 0.03, 20.0); add(n, cl, "CE", 65400, "B", "wing", 0.03, 5.0, A["id"])
B = add(n, cl, "CE", 63000, "S", "extra", 0.02, 22.0)
run(n, at(0, 30), 60000)
p = cl.pending()
check("E1 same option: stop only for the 20 unprotected", len(p) == 1 and p[0]["size"] == 20, [o["size"] for o in p])
cl.move(63320); n.check_books("test")
check("E2 fill booked on the unprotected leg, protected pair untouched", B["closed"] and not A["closed"] and abs(A["qty"] - 0.03) < 1e-9, (B["closed"], A["closed"], A["qty"]))
check("E3 books match Delta", ok_books(n))
# F: put side mirror; refusal -> one message, retried
n, cl, msgs, clock = fresh(); cl.spot = 60000
P = add(n, cl, "PE", 57000, "S", "main", 0.04, 30.0)
cl.refuse = True
run(n, at(23, 35, 2), 60000); run(n, at(23, 36, 2), 60000)
check("F1 refused -> told once, nothing resting", sum("NOT placed" in m for m in msgs) == 1 and cl.pending() == [], [m for m in msgs if "NOT placed" in m])
cl.refuse = False
run(n, at(23, 37, 2), 60000)
p = cl.pending()
check("F2 retried next minute: put stop placed, trigger 0.5 % below the strike", len(p) == 1 and abs(p[0]["trig"] - 56715.0) < 0.6, p and p[0]["trig"])
# G: 15 min before expiry -> cancelled; switched off -> cancelled
run(n, dt.datetime.fromtimestamp(EXP - 600, IST), 60000)
check("G1 15 min before expiry: cancelled", cl.pending() == [])
n, cl, msgs, clock = fresh(); cl.spot = 60000
add(n, cl, "CE", 63000, "S", "main", 0.05, 20.0)
run(n, at(23, 35, 2), 60000)
jw("night_estop.json", dict(on=False)); run(n, at(23, 40, 2), 60000)
check("G2 switched off: cancelled", cl.pending() == [])
os.remove(os.path.join(TMP, "state", "night_estop.json"))
# H: stray tagged stop not in the records -> cancelled; paper client -> nothing
n, cl, msgs, clock = fresh(); cl.spot = 60000
cl.stops[999] = cl.ords[999] = dict(id=999, state="pending", size=5, unfilled=5, filled=0, avg=0, fee=0, sym="C-BTC-64000-031226", trig=65000, limit=100, cid="nstop-old")
add(n, cl, "CE", 63000, "S", "main", 0.05, 20.0)
run(n, at(23, 35, 2), 60000)
check("H1 stray nstop order cancelled", cl.ords[999]["state"] == "cancelled")
n2, cl2, msgs2, _ = setup(v7=dict(split=False)); n2.S.update(night="2026-12-02", exp=EXP, legs=[], next_id=1)
add(n2, cl2, "CE", 63000, "S", "main", 0.05, 20.0)
check("H2 paper client: nothing done", ES.tick(n2, at(23, 35, 2), 60000) is False and ES.sync(n2) is False)
# I: through step(): the hook runs in the live loop
n, cl, msgs, clock = fresh(); cl.spot = 60000
A = add(n, cl, "CE", 63000, "S", "main", 0.05, 20.0)
n.S["estop"] = {}
cl.no_hedge = True                                 # no protection on offer -> stays unprotected
clock[0] = at(0, 40)
n.step(clock[0], 60000, cl.chain(), ind(), False)
check("I1 step() places the exchange stop", any(o["sym"] == A["sym"] for o in cl.pending()), [o["sym"] for o in cl.pending()])
src = open(os.path.join(HERE, "estop_live.py")).read()
check("I2 only reduce-only stop buys are ever sent", src.count('"POST"') == 1 and '"reduce_only": "true"' in src and '"side": "buy"' in src)
fails = [r for r in RES if not r[1]]
print("%d tests, %d failed" % (len(RES), len(fails)))
sys.exit(1 if fails else 0)
