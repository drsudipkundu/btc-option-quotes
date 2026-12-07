"""killv7 self-tests (built on the v7 harness). No network, no real orders: a fake exchange client in a temp folder.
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




import types, json as _j, time as _time
_hm = tempfile.mkdtemp(); os.symlink(TMP, os.path.join(_hm, 'deltabot')); _oldhome = os.environ.get('HOME'); os.environ['HOME'] = _hm
import tgfast as TF, nightwatch as NW
os.environ['HOME'] = _oldhome or ''
# ---------------- A: tgfast decisions
TF.H = TF.ST = TMP + "/state"
TF.ENV, TF.ALIVE, TF.QUEUE, TF.OFFS, TF.KILLF, TF.NIGHT = [os.path.join(TMP, "state", x) for x in ("telegram.env", "tgfast_alive", "tg_queue.jsonl", "tgfast.json", "kill_now", "night_nlive.json")]
sent, states = [], []
_j.dump({"legs": [dict(dir="S", closed=False)]}, open(TF.NIGHT, "w"))
TF.handle(["/killv7", "/status", "/exit yes"], sender=sent.append, setter=lambda a, b: states.append((a, b)))
check("A1 /killv7: sales stopped at once + kill flag written + reply", states == [("nlive", "stopped")] and os.path.exists(TF.KILLF) and "KILLV7 received" in sent[0], (states, sent))
# ---------------- B: nightwatch takes the queue while tgfast is alive; ignores stale items; falls back when tgfast is dead
NW.H = TMP
open(TF.ALIVE, "w").write("x")
with open(TF.QUEUE, "a") as f:
    f.write(_j.dumps({"t": _time.time() - 600, "text": "/cut c yes"}) + "\n")
st = {}
got = NW.tg_commands(st)
check("B1 nightwatch gets the queued commands (fresh only, old /cut yes dropped)", got == ["/status", "/exit yes"], got)
check("B2 queue emptied (taken once)", NW.tg_commands(st) == [])
os.utime(TF.ALIVE, (_time.time() - 300, _time.time() - 300))
called = []
NW.tg_cfg = lambda: (None, None)
check("B3 tgfast dead -> nightwatch reads Telegram itself again (no token here -> empty)", NW.tg_commands(st) == [])
# ---------------- C: nightwatch fallback /killv7 when tgfast is down
TF.kill = lambda sender=None, setter=None: called.append("kill")
msgs_nw = []
NW.tg_send = lambda t: msgs_nw.append(t)
NW.handle(["/killv7"], {}, _time.time(), "line", [], [])
check("C1 nightwatch fallback runs the same kill", called == ["kill"], called)
check("C2 help lists /killv7", "/killv7" in NW.HELP)
# ---------------- D: the live loop wakes on the kill flag and buys back everything
n, cl, msgs, clock = setup(v7=dict(split=False))
n.S.update(night="2026-12-02", exp=EXP, legs=[], next_id=1, total_pnl=0.0)
def add(side, k, d, kind, q, entry, cover=None):
    sym = "%s-BTC-%d-031226" % ("C" if side == "CE" else "P", k)
    leg = dict(id=n.S["next_id"], set="trend", kind=kind, side=side, sym=sym, strike=float(k), qty=q, dir=d, entry=entry, t="x", closed=False, exit=None, fee=0.0)
    if cover is not None: leg["cover"] = cover
    n.S["next_id"] += 1; n.S["legs"].append(leg)
    cl.pos[sym] = cl.pos.get(sym, 0) + int(round(q / 0.001)) * (-1 if d == "S" else 1)
    return leg
A = add("CE", 63000, "S", "main", 0.045, 37.0); add("CE", 65400, "B", "wing", 0.045, 15.0, A["id"])
P = add("PE", 57000, "S", "main", 0.02, 88.0); add("PE", 54600, "B", "wing", 0.02, 31.5, P["id"])
n.save()
jw("night_live_cfg.json", dict(armed=True, acct="t", base=0.05, base_big=0.05, client="live", rule="v5asl", wing=0.04, fill_wait_s=0, ue_cap=3.0, bb_cap=1.5))
fake_ctl = {"state": "stopped"}
notes = []
class _Stop(Exception): pass
mods = dict(
    bot=types.SimpleNamespace(MODE="", Notifier=lambda: types.SimpleNamespace(send=lambda s, b="": notes.append(s))),
    control=types.SimpleNamespace(get=lambda name: dict(fake_ctl), set_state=lambda a, b: None),
    liveorders=types.SimpleNamespace(Live=lambda acct: cl, Paper=lambda: cl),
    nightbot=types.SimpleNamespace(Feed=lambda: types.SimpleNamespace(spot=lambda: cl.spot, chain=lambda exp: cl.chain(), candles=lambda t: [], rsi4h=lambda t: 50)),
    dotenv=types.SimpleNamespace(load_dotenv=lambda p: None))
saved = {k: sys.modules.get(k) for k in mods}
sys.modules.update(mods)
open(LV.KILLF, "w").write("{}")
real_sleep, real_argv, t_start = LV.time.sleep, sys.argv, _time.time()
sleeps = []
def fsleep(s):
    sleeps.append(s)
    raise _Stop()
LV.time.sleep = fsleep
sys.argv = ["nightlive.py"]
LV.LiveNight.check_books = lambda self, where: True
try:
    LV.main()
except _Stop:
    pass
finally:
    LV.time.sleep, sys.argv = real_sleep, real_argv
    for k, v in saved.items():
        if v is None: sys.modules.pop(k, None)
        else: sys.modules[k] = v
S2 = _j.load(open(os.path.join(TMP, "state", "night_nlive.json")))
sold_open = [l for l in S2["legs"] if l["dir"] == "S" and not l["closed"]]
check("D1 kill flag -> every sold option bought back in the first loop", sold_open == [], [(l["sym"], l["qty"]) for l in sold_open])
check("D2 kill flag removed and KILLV7 done message sent", not os.path.exists(LV.KILLF) and any("KILLV7 done" in x for x in notes), [x for x in notes if "KILL" in x])
check("D3 reacted without waiting (no sleep before the buy-back)", sleeps and sleeps[0] == 0.5, sleeps[:3])
fails = [r for r in RES if not r[1]]
print("%d tests, %d failed" % (len(RES), len(fails)))
sys.exit(1 if fails else 0)
