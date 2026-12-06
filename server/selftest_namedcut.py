"""v7 self-tests (B4). No network, no real orders: a fake exchange client in a temp folder.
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



import npair as NP, importlib
CH = None
def fresh():
    n, cl, msgs, clock = setup(v7=dict(split=False))
    n.S.update(night="2026-12-02", exp=EXP, legs=[], next_id=1, total_pnl=0.0)
    n.ch = cl.chain()
    return n, cl, msgs, clock
def add(n, cl, side, k, d, kind, q, entry, cover=None, setn="trend"):
    sym = "%s-BTC-%d-031226" % ("C" if side == "CE" else "P", k)
    leg = dict(id=n.S["next_id"], set=setn if kind != "wing" else "wing", kind=kind, side=side, sym=sym, strike=float(k), qty=q, dir=d, entry=entry,
               t="x", closed=False, exit=None, fee=0.0)
    if cover is not None: leg["cover"] = cover
    n.S["next_id"] += 1; n.S["legs"].append(leg)
    cl.pos[sym] = cl.pos.get(sym, 0) + (int(round(q / 0.001)) * (-1 if d == "S" else 1))
    return leg
def at(h, m, day=3):
    return dt.datetime(2026, 12, 2 if h >= 12 else day, h, m, 5, tzinfo=IST)
def run(n, now, spot):
    n._np_t = 0
    return NP.tick(n, now, spot)

import letterbox as LB
n, cl, msgs, clock = fresh(); cl.spot = 60000
A = add(n, cl, "CE", 63000, "S", "main", 0.056, 18.0); wa = add(n, cl, "CE", 65400, "B", "wing", 0.056, 19.0, A["id"])
B = add(n, cl, "CE", 62000, "S", "main", 0.057, 25.7); wb = add(n, cl, "CE", 64400, "B", "wing", 0.057, 11.8, B["id"])
n.save()
st = {}
r1 = LB.cutcmd(["c-btc-63000", "all"], st)
check("N1 named /cut asks to confirm, names the strike, says later parts continue", "CUT asks" in r1 and "call 63000" in r1 and "NOT stopped" in r1, r1)
r2 = LB.cutcmd(["c-btc-63000", "all", "yes"], st)
check("N2 confirmed -> queued with the strike", "CUT queued" in r2 and LB.night_cfg().get("cut_req", {}).get("strike") == 63000.0, (r2, LB.night_cfg().get("cut_req")))
n.cfg = LV.cfg() if hasattr(LV, "cfg") else n.cfg
n.cfg["cut_req"] = LB.night_cfg().get("cut_req")
clock[0] = at(1, 0)
n._cut_exec(at(1, 0), 60000)
check("N3 only the 63000 call bought back; 62000 untouched", A["closed"] and not B["closed"], (A["qty"], B["qty"]))
check("N4 no cut_night (later parts continue)", n.S.get("cut_night") is None, n.S.get("cut_night"))
r3 = LB.cutcmd(["c-btc-61000", "all"], {})
check("N5 unknown strike refused", r3.startswith("REFUSED"), r3)
r4 = LB.cutcmd(["c-btc-62000", "0.05x"], {})
check("N6 bad quantity refused", r4.startswith("REFUSED"), r4)
r5 = LB.cutcmd(["call", "all"], {})
check("N7 old form still works", "CUT asks" in r5 and "biggest loss first" in r5, r5)
print("%d tests, %d failed" % (len(RES), sum(1 for r in RES if not r[1])))
