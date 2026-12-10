"""Stage 37 self-tests (either window, size by today). Based on the v7 test scaffold. No network, no real orders: a fake exchange client in a temp folder.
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



def w24(ref, hi, lo, spot):
    return dict(ref=ref, hi=hi, lo=lo, spot=spot, n=24, t=0)
QT = dict(c1=60000.0, c2=59900.0, h1=60300.0, l1=59800.0)          # today's rule: no sale (move 0.17 %, range 0.83 %)
def all_sold(n):
    return round(tot(n, "PE") + tot(n, "CE"), 3)
# reference: a quiet night by today's rule (range big) -> its size
n, cl, msgs, clock = setup(v7=dict(shift=False, split=False))
tick(n, cl, clock, 2330, I=dict(ind(moved=False), c1=60000.0, c2=59900.0, h1=61000.0, l1=57000.0))
ref_q = all_sold(n)
check("Q0 reference quiet night sells", ref_q > 0, ref_q)
# Q1 today says no, last 24 h moved 1 % -> sells, same size as a quiet night
n, cl, msgs, clock = setup(v7=dict(shift=False, split=False))
tick(n, cl, clock, 2330, I=dict(ind(moved=False), **QT, w24=w24(59400.0, 60100.0, 59300.0, 60000.0)))
check("Q1 24-h move passes: night sells", all_sold(n) > 0, all_sold(n))
check("Q1 size = quiet size (not bigger)", abs(all_sold(n) - ref_q) < 1e-9, (all_sold(n), ref_q))
check("Q1 legs marked as allowed by the 24-hour window", all(l.get("kind") != "main" for l in n.S["legs"] if l["dir"] == "S"))
# Q2 moved night (HV14 high): 24-h passes only -> still quiet size, never the 3x moved size
n, cl, msgs, clock = setup(v7=dict(shift=False, split=False))
tick(n, cl, clock, 2330, I=dict(ind(moved=True), c1=60000.0, c2=59900.0, h1=61500.0, l1=57000.0))
ref_mq = all_sold(n)
n, cl, msgs, clock = setup(v7=dict(shift=False, split=False))
tick(n, cl, clock, 2330, I=dict(ind(moved=True), **QT, w24=w24(58800.0, 60200.0, 58700.0, 60000.0)))
n2, cl2, _, clock2 = setup(v7=dict(shift=False, split=False))
tick(n2, cl2, clock2, 2330, I=dict(ind(moved=True)))                 # a main moved night by today's rule
check("Q2 moved night via 24 h: size = quiet size", abs(all_sold(n) - ref_mq) < 1e-9 and all_sold(n) > 0, (all_sold(n), ref_mq))
check("Q2 and it is smaller than a main moved night", all_sold(n) < all_sold(n2), (all_sold(n), all_sold(n2)))
# Q3 both windows fail -> no sale, reason names both
n, cl, msgs, clock = setup(v7=dict(shift=False, split=False))
tick(n, cl, clock, 2330, I=dict(ind(moved=False), **QT, w24=w24(59950.0, 60100.0, 59900.0, 60000.0)))
check("Q3 both fail: nothing sold", all_sold(n) == 0)
check("Q3 reason shows the 24-hour figures", "last 24 h" in str(n.S.get("nosale")), n.S.get("nosale"))
# Q4 switch off -> today's rule only
n, cl, msgs, clock = setup(v7=dict(shift=False, split=False))
jw("night_q24.json", dict(on=False))
tick(n, cl, clock, 2330, I=dict(ind(moved=False), **QT, w24=w24(59400.0, 60100.0, 59300.0, 60000.0)))
check("Q4 switch off: nothing sold", all_sold(n) == 0)
# Q5 window missing (Delta candles failed) -> today's rule only
n, cl, msgs, clock = setup(v7=dict(shift=False, split=False))
tick(n, cl, clock, 2330, I=dict(ind(moved=False), **QT))
check("Q5 window missing: nothing sold", all_sold(n) == 0)
# Q6 today's rule passes: unchanged by the window
n, cl, msgs, clock = setup(v7=dict(shift=False, split=False))
tick(n, cl, clock, 2330, I=dict(ind(moved=True), w24=w24(59950.0, 60100.0, 59900.0, 60000.0)))
check("Q6 main night: same size as without stage 37", abs(all_sold(n) - all_sold(n2)) < 1e-9, (all_sold(n), all_sold(n2)))
# Q7 the window reader
import nightq24 as Q
class FF:
    class d:
        @staticmethod
        def public(path, p):
            t0 = p["end"] - 86400
            return {"result": [dict(time=t0 + 3600 * k, open=59000 + 50 * k, high=59100 + 50 * k, low=58900 + 50 * k, close=59050 + 50 * k) for k in range(24)]}
    @staticmethod
    def spot():
        return 60300.0
w = Q.window(FF, 1796900000)
check("Q7 window: ref = first hourly open, hi/lo include spot", w and w["ref"] == 59000 and w["hi"] == 60300.0 and w["lo"] == 58900, w)
n_fail = sum(1 for _, ok, _ in RES if not ok)
print("%d tests, %d failed" % (len(RES), n_fail))
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(1 if n_fail else 0)
