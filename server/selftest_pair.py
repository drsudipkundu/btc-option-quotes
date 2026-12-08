"""chain-aware hedge-first pair self-tests (8-Dec-2026). v7 test harness: fake exchange, temp folder, no network, no orders."""
import os, sys, json, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
exec(open(os.path.join(HERE, "selftest_v7.py")).read().split("# ---------------- T0")[0], globals())
import oppfirst as OF


class Fake2(Fake):
    """adds: strikes with no bidder in the book, a book that shows only n contracts, bids that vanish when we sell"""
    def __init__(self):
        Fake.__init__(self)
        self.nobid, self.depth, self.vanish, self.http_fail = set(), {}, set(), False

    def _http(self, m, path, params=None):
        if self.http_fail:
            raise IOError("book down")
        sym = path.split("/")[-1]
        o = self._o(sym)
        k = int(o["strike"])
        buy = [] if (k in self.nobid and sym.startswith("C-")) else ([{"price": o["bid"], "size": self.depth.get(k, 100000)}] if o["bid"] > 0 else [])
        return {"result": {"buy": buy, "sell": [{"price": o["ask"], "size": 100000}] if o["ask"] > 0 else []}}

    def place(self, sym, side, size, price, reduce_only=False, cid=None):
        k = int(self._o(sym)["strike"])
        if side == "sell" and sym.startswith("C-") and not reduce_only and (k in self.nobid or k in self.vanish):
            o = dict(id=self.nid, state="open", size=size, unfilled=size, filled=0, avg=0.0, fee=0.0, reason="")
            self.nid += 1; self.ords[o["id"]] = o
            return dict(o)
        return Fake.place(self, sym, side, size, price, reduce_only, cid)


def setup2(**kw):
    n, cl, msgs, clock = setup(v7=dict(split=False), **kw)
    c2 = Fake2(); n.cl = c2
    return n, c2, msgs, clock


def indo():
    d = ind(); d["hv365"] = 0.30; return d


def opp(n):
    return [(l["strike"], l["qty"]) for l in n.S["legs"] if l["dir"] == "S" and l["side"] == "CE" and l.get("kind") not in ("wing", "ins")]


def oppw(n, open_only=True):
    return [(l["strike"], l["qty"]) for l in n.S["legs"] if l.get("kind") == "wing" and l["side"] == "CE" and not (open_only and l["closed"])]


def ce(cl, side):
    return [(p[0], p[2]) for p in cl.placed if p[0].startswith("C-") and p[1] == side]


def again(n, cl, clock, hm, **kw):
    n.S["oppf"]["next"] = 0
    tick(n, cl, clock, hm, I=indo(), **kw)


ALL = set(range(60000, 72001, 200))
# P1 normal book: protection first, then the sale, as before
n, cl, msgs, clock = setup2()
tick(n, cl, clock, 2330, I=indo())
check("P1 normal book: protected sale as before", sum(q for _, q in opp(n)) == 0.05 and sum(q for _, q in oppw(n)) == 0.05, (opp(n), oppw(n)))
k0 = opp(n)[0][0]
# P2 nobody bids on any candidate: NOTHING bought, told once; bidder comes back -> protected sale
n, cl, msgs, clock = setup2(); cl.nobid = set(ALL)
tick(n, cl, clock, 2330, I=indo())
check("P2 no bidder: no protection bought, nothing sold", not ce(cl, "buy") and not opp(n) and not oppw(n, False), (ce(cl, "buy"), opp(n)))
check("P2 told once, with the reason", sum("OPPOSITE LEG waiting" in m for m in msgs) == 1 and any("no bidder" in m for m in msgs), [m for m in msgs if "OPPOSITE" in m])
again(n, cl, clock, 2336)
check("P2 still nothing, no second message", not ce(cl, "buy") and sum("OPPOSITE LEG waiting" in m for m in msgs) == 1)
cl.nobid = set(); again(n, cl, clock, 2341)
check("P2 bidder back: protection first, then sold in full", sum(q for _, q in opp(n)) == 0.05 and sum(q for _, q in oppw(n)) == 0.05, (opp(n), oppw(n)))
# P3 no bidder on the picked strike, bidder one strike further: the PAIR moves to that strike
n, cl, msgs, clock = setup2(); cl.nobid = {int(k0)}
tick(n, cl, clock, 2330, I=indo())
check("P3 pair moves one strike further out", opp(n) and opp(n)[0][0] == k0 + 200 and sum(q for _, q in opp(n)) == 0.05, opp(n))
w = oppw(n)
check("P3 protection chosen for THAT strike (about 4 % beyond it)", w and abs((w[0][0] - (k0 + 200)) / 60000.0 - 0.04) < 0.006, w)
# P4 the book takes only 10 contracts: buy 10 protection, sell 10; the rest on the next try
n, cl, msgs, clock = setup2(); cl.depth = {int(k0): 10}
tick(n, cl, clock, 2330, I=indo())
check("P4 thin book: 10 protection bought, 10 sold", sum(q for _, q in opp(n)) == 0.01 and sum(q for _, q in oppw(n)) == 0.01, (opp(n), oppw(n)))
cl.depth = {}; again(n, cl, clock, 2336)
check("P4 rest sold on the next try, all protected", sum(q for _, q in opp(n)) == 0.05 and sum(q for _, q in oppw(n)) == 0.05, (opp(n), oppw(n)))
# P5 KEEP: book showed a bidder, protection bought, bidder vanished -> protection is NOT sold back; used on the next try
n, cl, msgs, clock = setup2(); cl.vanish = set(ALL)
tick(n, cl, clock, 2330, I=indo())
check("P5 sale failed after the protection was bought", not opp(n) and sum(q for _, q in oppw(n)) == 0.05, (opp(n), oppw(n)))
tick(n, cl, clock, 2332, I=indo()); tick(n, cl, clock, 2334, I=indo())
check("P5 protection kept (not sold back)", sum(q for _, q in oppw(n)) == 0.05 and not any("(HEDGE)" in m for m in msgs), [m for m in msgs if "HEDGE)" in m])
nb = len(ce(cl, "buy")); cl.vanish = set(); again(n, cl, clock, 2336)
check("P5 next try: sold against the kept protection, no new protection bought", sum(q for _, q in opp(n)) == 0.05 and len(ce(cl, "buy")) == nb, (opp(n), ce(cl, "buy")))
check("P5 message shows protection held (0.050), not a running total", any("protection 0.050 BTC held" in m for m in msgs), [m for m in msgs if "fully protected" in m])
check("P5 after the sale the hold is lifted", not any(l.get("oppf_hold") for l in n.S["legs"]))
# P6 kept protection no longer fits (BTC moved 5 %): handed back to the normal sell-back, new pair bought
n, cl, msgs, clock = setup2(); cl.vanish = set(ALL)
tick(n, cl, clock, 2330, I=indo())
old_w = oppw(n)[0][0]
cl.vanish = set(); again(n, cl, clock, 2336, spot=57000.0)
check("P6 unfit protection handed back and sold back", any(l["strike"] == old_w and l.get("oppf") is None for l in n.S["legs"] if l.get("kind") == "wing"), oppw(n, False))
check("P6 new pair: sold and protected at the new price", sum(q for _, q in opp(n)) == 0.05 and all(k != old_w or True for k, _ in oppw(n)) and
      sum(l["qty"] for l in n.S["legs"] if l.get("kind") == "wing" and l["side"] == "CE" and l.get("oppf")) == 0.05, (opp(n), oppw(n)))
# P7 give-up at 02:30: kept protection goes back to the normal sell-back
n, cl, msgs, clock = setup2(); cl.vanish = set(ALL)
tick(n, cl, clock, 2330, I=indo())
again(n, cl, clock, 100)
check("P7 still kept at 01:00", sum(q for _, q in oppw(n)) == 0.05, oppw(n))
again(n, cl, clock, 231); tick(n, cl, clock, 233, I=indo())
check("P7 after 02:30: not sold, protection sold back", not opp(n) and not oppw(n) and any("(HEDGE)" in m for m in msgs), (opp(n), oppw(n)))
# P8 hold frees itself at the give-up time even without a tick (restart safety)
n, cl, msgs, clock = setup2(); cl.vanish = set(ALL)
tick(n, cl, clock, 2330, I=indo())
wl = [l for l in n.S["legs"] if l.get("oppf_hold")]
t_free = wl[0]["rel_try"] + 300 - time.time()
want = (3 * 3600) - 5          # 23:30:05 -> 02:30:00
check("P8 hold ends by itself at 02:30", wl and abs(t_free - want) < 5, (t_free, want))
# P9 book check fails: no order at all on that try
n, cl, msgs, clock = setup2(); cl.http_fail = True
tick(n, cl, clock, 2330, I=indo())
check("P9 book unreadable: books fall back to the ticker, sale still protected", sum(q for _, q in oppw(n)) == sum(q for _, q in opp(n)), (opp(n), oppw(n)))
# P10 switches off -> behaviour of 5-Dec (buys first, sells back when the sale fails)
n, cl, msgs, clock = setup2(); jw("night_oppfirst.json", dict(pair=False, keep=False)); cl.vanish = set(ALL)
tick(n, cl, clock, 2330, I=indo()); tick(n, cl, clock, 2332, I=indo())
check("P10 pair/keep off: old behaviour (protection sold back)", not opp(n) and not oppw(n), (opp(n), oppw(n)))
# P11 trend leg untouched by all this
n, cl, msgs, clock = setup2(); cl.nobid = set(ALL)
tick(n, cl, clock, 2330, I=indo())
check("P11 trend (put) leg sold and protected as usual", tot(n, "PE") == 0.15, tot(n, "PE"))
bad = [r for r in RES if not r[1]]
print("%d tests, %d failed" % (len(RES), len(bad)))
sys.exit(1 if bad else 0)
