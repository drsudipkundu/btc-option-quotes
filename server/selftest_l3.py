"""third leg (stage 31) self-tests, 9-Dec-2026. v7 test harness: fake exchange, temp folder, no network, no real orders."""
import os, sys, json, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
exec(open(os.path.join(HERE, "selftest_v7.py")).read().split("# ---------------- T0")[0], globals())
import nightl3 as L3, nighttouch as NT
LV.LiveNight._avail = lambda self: 1e6          # 9-Dec stage 34: plenty of free money unless a test says otherwise


class Fake3(Fake):
    """adds: put strikes with no bidder in the book, bids that vanish when we sell, per-strike book depth"""
    def __init__(self):
        Fake.__init__(self)
        self.nobid, self.vanish, self.depth = set(), set(), {}

    def _http(self, m, path, params=None):
        sym = path.split("/")[-1]
        o = self._o(sym); k = int(o["strike"])
        buy = [] if (k in self.nobid and sym.startswith("P-")) else ([{"price": o["bid"], "size": self.depth.get(k, 100000)}] if o["bid"] > 0 else [])
        return {"result": {"buy": buy, "sell": [{"price": o["ask"], "size": 100000}] if o["ask"] > 0 else []}}

    def place(self, sym, side, size, price, reduce_only=False, cid=None):
        k = int(self._o(sym)["strike"])
        if side == "sell" and sym.startswith("P-") and not reduce_only and (k in self.nobid or k in self.vanish):
            o = dict(id=self.nid, state="open", size=size, unfilled=size, filled=0, avg=0.0, fee=0.0, reason="")
            self.nid += 1; self.ords[o["id"]] = o
            return dict(o)
        return Fake.place(self, sym, side, size, price, reduce_only, cid)


def indo():
    d = ind(); d["hv365"] = 0.30; return d


def start(mode=None, beh=None, max_open=20.0):
    """23:30 sale (put trend leg + call opposite), then BTC falls onto the put strike -> touch strangle"""
    n, cl, msgs, clock = setup(v7=dict(split=False))
    c3 = Fake3(); n.cl = c3
    jw("limits.json", dict(max_order_btc=5.0, max_open_btc=max_open, daily_loss_usd=6000.0, max_sold_night_btc=2.0, max_bought_night_btc=2.0))
    jw("night_brake.json", dict(on=False))
    jw("night_touch.json", dict(on=True, size_mult=0.5))
    if mode is not None:
        jw("night_l3.json", dict(mode=mode))
    tick(n, c3, clock, 2330, I=indo())
    kput = max(l["strike"] for l in n.S["legs"] if l["dir"] == "S" and l["side"] == "PE" and l["kind"] == "main")
    tick(n, c3, clock, 30, spot=kput - 50.0, I=indo())
    return n, c3, msgs, clock


def touch_legs(n, side=None):
    return [l for l in n.S["legs"] if l.get("set") == "touch" and l["dir"] == "S" and (side is None or l["side"] == side)]


def l3_sold(n):
    return [l for l in n.S["legs"] if l.get("set") == "l3" and l["dir"] == "S"]


def l3_wings(n, open_only=True):
    return [l for l in n.S["legs"] if l.get("kind") == "wing" and l.get("l3") and not (open_only and l["closed"])]


def nxt(n):
    if n.S.get("l3"):
        n.S["l3"]["next"] = 0


def puts(cl, side, i0=0):
    return [(p[0], p[2]) for p in cl.placed[i0:] if p[0].startswith("P-") and p[1] == side]


# ---- the touch strangle itself still works through the wrapper
n, cl, msgs, clock = start()
tp = touch_legs(n, "PE"); tc = touch_legs(n, "CE")
check("L0 touch strangle sold on both sides (wrapper keeps the old behaviour)", len(tp) == 1 and len(tc) == 1, (tp, tc))
ko = tp[0]["strike"]; q2 = tp[0]["qty"]
# ---- L1 default = OFF: outer strike touched, nothing more is sold
tick(n, cl, clock, 130, spot=ko - 50.0, I=indo())
check("L1 switch off (default): no third sale", not l3_sold(n) and not n.S.get("l3"), l3_sold(n))
# ---- L2 ON: one more PUT only, same quantity, protection bought first
n, cl, msgs, clock = start("on")
ko = touch_legs(n, "PE")[0]["strike"]; q2 = touch_legs(n, "PE")[0]["qty"]; i0 = len(cl.placed)
tick(n, cl, clock, 130, spot=ko - 50.0, I=indo())
s3 = l3_sold(n); w3 = l3_wings(n)
check("L2 on: third leg sold on the moving (put) side only", len(s3) == 1 and s3[0]["side"] == "PE" and not [l for l in n.S["legs"] if l.get("set") == "l3" and l["side"] == "CE"], s3)
check("L2 same quantity as the touch strangle", s3 and abs(s3[0]["qty"] - q2) < 1e-9, (s3 and s3[0]["qty"], q2))
check("L2 strike about 1.5 x expected move below BTC, beyond the outer strike", s3 and s3[0]["strike"] < ko - 50.0 and s3[0]["strike"] < ko, (s3 and s3[0]["strike"], ko))
pb = puts(cl, "buy", i0); ps = puts(cl, "sell", i0)
order = [p[1] for p in cl.placed[i0:] if p[0].startswith("P-")]
check("L2 protection bought BEFORE the sale", order[:2] == ["buy", "sell"], order)
check("L2 protection = sold quantity, about 3 % beyond, pointing at the sold leg", w3 and abs(sum(w["qty"] for w in w3) - s3[0]["qty"]) < 1e-9 and all(w["cover"] == s3[0]["id"] for w in w3)
      and abs((s3[0]["strike"] - w3[0]["strike"]) / (ko - 50.0) - 0.03) < 0.007, [(w["strike"], w["qty"], w["cover"]) for w in w3])
check("L2 told: armed + sold", any("third leg armed" in m for m in msgs) and any("third leg put sold" in m for m in msgs), [m[:60] for m in msgs if "third" in m])
check("L2 hedge setting restored after the sale", abs(n.cfg["wing"] - 0.04) < 1e-9 and n.cfg.get("further", 4) == 4, (n.cfg["wing"], n.cfg.get("further")))
heldB = set(l["sym"] for l in n.S["legs"] if l["dir"] == "B" and l["id"] < s3[0]["id"] and l.get("l3") is None)
check("L2 never sells a strike the bot holds as protection; the third leg stays its own open leg", s3[0]["sym"] not in heldB and not s3[0]["closed"], (s3[0]["sym"], heldB))
# ---- L3 once per night
nxt(n); tick(n, cl, clock, 200, spot=ko - 400.0, I=indo())
check("L3 only once per night", len(l3_sold(n)) == 1, l3_sold(n))
# ---- L4 auto = money check at the touch
n, cl, msgs, clock = start("auto"); n._avail = lambda: None
ko = touch_legs(n, "PE")[0]["strike"]; i0 = len(cl.placed)
tick(n, cl, clock, 130, spot=ko - 50.0, I=indo())
check("L4 auto, free money cannot be read: nothing bought or sold, told", not l3_sold(n) and not puts(cl, "buy", i0) and any("free money" in m for m in msgs), [m[:90] for m in msgs if "third" in m])
n, cl, msgs, clock = start("auto"); n._avail = lambda: 1.0
ko = touch_legs(n, "PE")[0]["strike"]; i0 = len(cl.placed)
tick(n, cl, clock, 130, spot=ko - 50.0, I=indo())
check("L4 auto, almost no free money: nothing bought or sold", not l3_sold(n) and not puts(cl, "buy", i0), l3_sold(n))
n, cl, msgs, clock = start("auto"); n._avail = lambda: 100000.0
ko = touch_legs(n, "PE")[0]["strike"]; q2 = touch_legs(n, "PE")[0]["qty"]
tick(n, cl, clock, 130, spot=ko - 50.0, I=indo())
check("L4 auto, plenty of free money: full quantity sold", abs(sum(l["qty"] for l in l3_sold(n)) - q2) < 1e-9, l3_sold(n))
n, cl, msgs, clock = start("auto"); n._avail = lambda: 60.0
ko = touch_legs(n, "PE")[0]["strike"]; q2 = touch_legs(n, "PE")[0]["qty"]
tick(n, cl, clock, 130, spot=ko - 50.0, I=indo())
qa = sum(l["qty"] for l in l3_sold(n)); wa = sum(l["qty"] for l in n.S["legs"] if l.get("kind") == "wing" and l.get("l3") and not l.get("closed"))
per = (0.03 * (ko - 50.0) * 1.15) * 0.001 * 1.1
check("L4 auto, some free money: sells only what the money covers, protection = sold", 0 < qa < q2 and qa <= 60.0 / per * 0.001 + 1e-9 and abs(wa - qa) < 1e-9, (qa, wa, q2, 60.0 / per * 0.001))
n._avail = lambda: 100000.0
nxt(n); tick(n, cl, clock, 136, spot=ko - 50.0, I=indo())
qb = sum(l["qty"] for l in l3_sold(n)); wb = sum(l["qty"] for l in n.S["legs"] if l.get("kind") == "wing" and l.get("l3") and not l.get("closed"))
check("L4 auto, money arrives later (sweep): the rest is sold on the next try, protected", abs(qb - q2) < 1e-9 and abs(wb - q2) < 1e-9, (qb, wb, q2))
# ---- L5 nobody bids: nothing bought, told once; bidder returns -> protected sale
n, cl, msgs, clock = start("on")
ko = touch_legs(n, "PE")[0]["strike"]; i0 = len(cl.placed); cl.nobid = set(range(48000, 60001, 200))
tick(n, cl, clock, 130, spot=ko - 50.0, I=indo())
check("L5 no bidder: no protection bought, nothing sold", not puts(cl, "buy", i0) and not l3_sold(n) and not l3_wings(n, False), puts(cl, "buy", i0))
nxt(n); tick(n, cl, clock, 136, spot=ko - 50.0, I=indo())
check("L5 told once", sum("third leg waiting" in m and "books checked" in m for m in msgs) == 1, [m[:80] for m in msgs if "third" in m])
cl.nobid = set(); nxt(n); tick(n, cl, clock, 141, spot=ko - 50.0, I=indo())
check("L5 bidder back: sold, protected", len(l3_sold(n)) == 1 and abs(sum(w["qty"] for w in l3_wings(n)) - l3_sold(n)[0]["qty"]) < 1e-9, (l3_sold(n), l3_wings(n)))
# ---- L6 bidder vanishes after the protection is bought: protection KEPT, used on the next try
n, cl, msgs, clock = start("on")
ko = touch_legs(n, "PE")[0]["strike"]; cl.vanish = set(range(48000, int(ko), 200))
tick(n, cl, clock, 130, spot=ko - 50.0, I=indo())
w = l3_wings(n)
check("L6 sale failed after the protection was bought", not l3_sold(n) and w, (l3_sold(n), w))
tick(n, cl, clock, 132, spot=ko - 50.0, I=indo()); tick(n, cl, clock, 134, spot=ko - 50.0, I=indo())
check("L6 protection kept (not sold back)", l3_wings(n) and all(x.get("l3_hold") for x in l3_wings(n)), [(x["strike"], x["closed"]) for x in l3_wings(n, False)])
nb = len(puts(cl, "buy")); cl.vanish = set(); nxt(n); tick(n, cl, clock, 140, spot=ko - 50.0, I=indo())
check("L6 next try: sold against the kept protection, none bought again", len(l3_sold(n)) == 1 and len(puts(cl, "buy")) == nb, (l3_sold(n), puts(cl, "buy")[nb:]))
check("L6 hold lifted after the sale", not any(x.get("l3_hold") for x in n.S["legs"]))
# ---- L7 window ends (2 h before expiry): kept protection handed back
n, cl, msgs, clock = start("on")
ko = touch_legs(n, "PE")[0]["strike"]; cl.vanish = set(range(48000, int(ko), 200))
tick(n, cl, clock, 130, spot=ko - 50.0, I=indo())
wl = [x for x in n.S["legs"] if x.get("l3_hold")]
free_in = wl[0]["rel_try"] + 300 - time.time() if wl else -1
check("L7 kept protection frees itself 2 h before expiry (15:30), even if the bot is restarted", wl and abs(free_in - (14 * 3600 - 5)) < 10, free_in)
import datetime as _dt, guard as _g
L3.tick(n, _dt.datetime(2026, 12, 3, 15, 31, 5, tzinfo=IST), ko - 50.0, cl.chain(), indo(), guard=_g, is_full=NL.is_full, min_bid=10.0)
check("L7 window over: done, hold lifted, told", n.S["l3"]["done"] and not any(x.get("l3_hold") for x in n.S["legs"]) and any("window over" in m for m in msgs), [m[:70] for m in msgs if "third" in m])
# ---- L8 only the OUTER strike triggers: BTC goes back up to the touch strangle's call -> nothing
n, cl, msgs, clock = start("on")
kc = touch_legs(n, "CE")[0]["strike"]
tick(n, cl, clock, 130, spot=kc + 50.0, I=indo())
check("L8 inner (call) strike touched: no third sale", not l3_sold(n) and not n.S.get("l3"), l3_sold(n))
# ---- L9 size limit: nothing bought, told
n, cl, msgs, clock = start("on")
ko = touch_legs(n, "PE")[0]["strike"]; i0 = len(cl.placed)
jw("limits.json", dict(max_order_btc=5.0, max_open_btc=0.01, daily_loss_usd=6000.0, max_sold_night_btc=2.0, max_bought_night_btc=2.0))
tick(n, cl, clock, 130, spot=ko - 50.0, I=indo())
check("L9 size limit: nothing bought or sold, told", not puts(cl, "buy", i0) and not l3_sold(n) and any("third leg waiting" in m and "size limit" in m for m in msgs), [m[:90] for m in msgs if "third" in m])
# ---- L10 a failure inside the third leg never breaks the touch strangle
n, cl, msgs, clock = setup(v7=dict(split=False)); c3 = Fake3(); n.cl = c3
jw("limits.json", dict(max_order_btc=5.0, max_open_btc=20.0, daily_loss_usd=6000.0, max_sold_night_btc=2.0, max_bought_night_btc=2.0))
jw("night_touch.json", dict(on=True, size_mult=0.5)); jw("night_l3.json", dict(mode="on"))
real = L3.tick
L3.tick = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
try:
    tick(n, c3, clock, 2330, I=indo())
    kput = max(l["strike"] for l in n.S["legs"] if l["dir"] == "S" and l["side"] == "PE" and l["kind"] == "main")
    tick(n, c3, clock, 30, spot=kput - 50.0, I=indo())
finally:
    L3.tick = real
check("L10 third leg error: touch strangle still sold", len(touch_legs(n)) == 2, touch_legs(n))
# ---- L11 the third leg does not re-trigger the touch strangle, and books match
n, cl, msgs, clock = start("on")
ko = touch_legs(n, "PE")[0]["strike"]
tick(n, cl, clock, 130, spot=ko - 50.0, I=indo())
k3 = l3_sold(n)[0]["strike"]
tick(n, cl, clock, 200, spot=k3 - 50.0, I=indo())
check("L11 touching the third strike sells nothing more", len(touch_legs(n)) == 2 and len(l3_sold(n)) == 1, (len(touch_legs(n)), len(l3_sold(n))))
pos = {k: v for k, v in cl.positions().items()}
book = {}
for l in n.S["legs"]:
    if not l["closed"]:
        book[l["sym"]] = book.get(l["sym"], 0) + int(round(l["qty"] / 0.001)) * (1 if l["dir"] == "B" else -1)
check("L11 bot's books = exchange positions", {k: v for k, v in book.items() if v} == pos, (book, pos))
bad = [r for r in RES if not r[1]]
print("%d tests, %d failed" % (len(RES), len(bad)))
sys.exit(1 if bad else 0)
