"""Self-test for stage 60 (a leftover far option worth almost nothing is kept). No exchange, no orders. Run: python selftest_s60.py"""
import os, sys, json, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
tmp = tempfile.mkdtemp(); os.makedirs(os.path.join(tmp, "state")); os.environ["BOT_HOME"] = tmp
SF = os.path.join(tmp, "state", "night_s60.json")
import s60 as S60
RES = []


def check(name, cond, detail=""):
    RES.append((name, bool(cond))); print("PASS" if cond else "FAIL", name, "" if cond else detail)


def on(v, **k):
    json.dump(dict(on=v, **k), open(SF, "w"))


class CL:
    def __init__(self, bids): self.bids = bids; self.down = False
    def ticker(self, sym):
        if self.down: raise RuntimeError("502")
        return dict(bid=self.bids.get(sym), ask=None)


class Bot:
    lab = "NIGHT NLIVE V5ASL"
    def __init__(self, bids, base=0.04):
        self.cl = CL(bids); self.base = base; self.logs = []; self.msgs = []
    def log(self, s): self.logs.append(s)
    def notify(self, t, b): self.msgs.append((t, b))


def wing(sym="C-BTC-52000-261226", qty=0.04, side="CE", **k): return dict(kind="wing", sym=sym, qty=qty, dir="B", side=side, **k)


# ---- the rule itself
if os.path.exists(SF): os.remove(SF)
b = Bot({"C-BTC-52000-261226": 0.3}); check("1 no switch file: sold as before", S60.keep(b, wing()) is False)
on(False); check("2 switch off: sold as before", S60.keep(b, wing()) is False)
on(True)
check("3 limit scales with the base: 0.80 USD at base 0.04, 1.00 at 0.05, 2.00 at 0.10", abs(S60.limit(Bot({}, 0.04)) - 0.8) < 1e-9 and abs(S60.limit(Bot({}, 0.05)) - 1.0) < 1e-9 and abs(S60.limit(Bot({}, 0.10)) - 2.0) < 1e-9)
l = wing(); b = Bot({l["sym"]: 0.3})
check("4 worth 0.012 USD (bid 0.3 x 0.04): kept, told once", S60.keep(b, l) is True and len(b.msgs) == 1 and "KEPT" in b.msgs[0][0], b.msgs)
check("5 asked again: still kept, no second message", S60.keep(b, l) is True and len(b.msgs) == 1)
b.cl.bids[l["sym"]] = 25.0
check("6 now worth 1.00 USD (bid 25 x 0.04) > 0.80: sold as before, logged", S60.keep(b, l) is False and any("selling it" in x for x in b.logs) and not l.get("s60"))
l = wing(); b = Bot({l["sym"]: 20.0}); check("7 exactly at the limit (0.80): kept", S60.keep(b, l) is True)
l = wing(); b = Bot({l["sym"]: 20.5}); check("8 just over the limit: sold", S60.keep(b, l) is False and not b.msgs)
l = wing(); b = Bot({}); check("9 nobody bids: kept (nothing to sell anyway)", S60.keep(b, l) is True)
l = wing(); b = Bot({l["sym"]: 0.3}); b.cl.down = True
check("10 price cannot be read: old behaviour (try to sell), logged", S60.keep(b, l) is False and any("could not be read" in x for x in b.logs))
l = wing(); b = Bot({l["sym"]: 0.3}, base=0); check("11 base unknown: old behaviour", S60.keep(b, l) is False)
l = dict(kind="main", sym="C-BTC-51400-261226", qty=0.04, dir="S", side="CE"); b = Bot({l["sym"]: 0.1}); check("12 never applies to a sold option", S60.keep(b, l) is False)
on(True, usd_at_005=2.0); l = wing(); b = Bot({l["sym"]: 35.0}); check("13 limit can be changed in the switch file (2 USD at 0.05 -> 1.60 at 0.04; 1.40 kept)", S60.keep(b, l) is True)
on(True)

# ---- inside the live seller: _wing_release of the patched nightlive.py
try:
    import nightlive as LV
    patched = "import s60 as S60" in open(LV.__file__).read()
except Exception as e:
    LV, patched = None, False; print("nightlive not importable here:", e)
if LV is not None and patched:
    class N(LV.LiveNight):
        def __init__(self, legs, bids):
            self.S = dict(legs=legs); self.cfg = dict(wing_sell_every_s=0); self.cl = CL(bids); self.base = 0.04; self.logs = []; self.msgs = []; self.closed = []; self.lab = "T"
        def open_legs(self): return [l for l in self.S["legs"] if not l.get("closed")]
        def log(self, s): self.logs.append(s)
        def notify(self, t, b): self.msgs.append((t, b))
        def _close(self, now, spot, l, px, why):
            l["closed"] = True; self.closed.append((l["sym"], why)); return 1.0
    w1 = wing(); n = N([w1], {w1["sym"]: 0.3})
    check("14 live: sold option gone, far option worth 0.012 USD -> not sold", n._wing_release(None, 50000) is False and not n.closed and len(n.msgs) == 1)
    n.cl.bids[w1["sym"]] = 30.0
    check("15 live: it becomes worth 1.20 USD -> sold as before", n._wing_release(None, 50000) is True and n.closed == [(w1["sym"], "HEDGE")])
    w2 = wing(); s2 = dict(kind="main", sym="C-BTC-51400-261226", qty=0.04, dir="S", side="CE"); n = N([w2, s2], {w2["sym"]: 30.0})
    check("16 live: sold option still open -> far option untouched (as before)", n._wing_release(None, 50000) is False and not n.closed and not n.msgs)
    w3 = wing(keep=True); n = N([w3], {w3["sym"]: 30.0}); check("17 live: a far option kept by /cut stays kept (as before)", n._wing_release(None, 50000) is False and not n.closed)
    on(False); w4 = wing(); n = N([w4], {w4["sym"]: 0.3}); check("18 live: switch off -> sold as before", n._wing_release(None, 50000) is True and n.closed)
    on(True); w5 = wing(); n = N([w5], {w5["sym"]: 0.3}); n.cl.down = True
    check("19 live: price cannot be read -> sold as before", n._wing_release(None, 50000) is True and n.closed)
    w6 = wing(sym="P-BTC-45600-261226", side="PE"); w7 = wing(); n = N([w6, w7], {w6["sym"]: 0.2, w7["sym"]: 40.0})
    check("20 live: two leftovers, cheap one kept, dear one sold", n._wing_release(None, 50000) is True and n.closed == [(w7["sym"], "HEDGE")])
else:
    print("(live part skipped: nightlive.py here is not the stage-60 copy)")
bad = [n for n, ok in RES if not ok]
print("ALL %d CHECKS PASSED" % len(RES) if not bad else "FAILED: %s" % bad)
sys.exit(1 if bad else 0)
