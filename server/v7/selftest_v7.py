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


# ---------------- T0: far-strike pick is kept; shift is on top of it
n, cl, msgs, clock = setup(v7=dict(shift=False, split=False))
ch = cl.chain()
pk = NL.make_picks(60000.0, 0.45, ch, [], far=True)
far_strike = pk["pe_m"]
tick(n, cl, clock, 2330)
check("T0a shift off + split off: moved-night strike = the 1-Dec far-strike pick, full 3x sold in one go", sold(n)[0][0] == far_strike and abs(tot(n) - 0.15) < 1e-9,
      "far pick %s (rule %s), sold %s" % (far_strike, pk.get("far", {}).get("pe_m"), sold(n)))
n, cl, msgs, clock = setup(v7=dict(split=False))
tick(n, cl, clock, 2330)
k = sold(n)[0][0]
check("T0b shift on: sold strike is at least 1% of BTC farther than the far pick (nearest listed)", far_strike - k >= 600 - 1e-9 and far_strike - k < 800 + 1e-9, "far %s -> sold %s" % (far_strike, k))

# ---------------- T1: no move -> half at 23:30, nothing until 02:30, leftover at 02:30
n, cl, msgs, clock = setup()
tick(n, cl, clock, 2330)
a = tot(n)
tick(n, cl, clock, 2345); tick(n, cl, clock, 100); tick(n, cl, clock, 229)
b = tot(n)
tick(n, cl, clock, 230)
c = tot(n)
check("T1 no move: half (0.075) at 23:30, nothing before 02:30, leftover at 02:30 -> full 0.150", (a, b, c) == (0.075, 0.075, 0.15), (a, b, c))
check("T1b every sold leg has its own hedge of the same size", all(abs(sum(w[1] for w in wings(n) if w[2] == l["id"]) - l["qty"]) < 1e-9 for l in n.S["legs"] if l["dir"] == "S" and l.get("kind") == "main"), wings(n))

# ---------------- T2: one adverse move of 1.5% -> one part (1/8) at a NEW strike from the then-price
n, cl, msgs, clock = setup()
tick(n, cl, clock, 2330)
k0 = sold(n)[0][0]
tick(n, cl, clock, 2350, 60000 * 0.9851)          # -1.49 %: not yet
x = tot(n)
tick(n, cl, clock, 10, 60000 * 0.985)             # -1.5 %
y = tot(n); s2 = sold(n)
pk2 = NL.make_picks(cl.spot, 0.45, cl.chain(), [], far=True)["pe_m"]
check("T2 one move: nothing at -1.49%, one part of 0.018 (1/8 rounded down) at -1.5%", x == 0.075 and y == 0.093, (x, y))
check("T2b the part is at a NEW strike = far-strike pick from the then-price (not shifted), lower than the first", s2[-1][0] == pk2 and s2[-1][0] < k0, "first %s, part %s, pick-now %s" % (k0, s2[-1][0], pk2))
tick(n, cl, clock, 20, 60000 * 0.985 * 0.99)     # only -1% from the previous sale: no new part
check("T2c trigger is measured from the PREVIOUS sale price", tot(n) == 0.093, tot(n))

# ---------------- T3: two moves, then leftover
tick(n, cl, clock, 40, 60000 * 0.985 * 0.985)
z = tot(n)
tick(n, cl, clock, 230)
check("T3 two moves: second part sold (0.111), leftover at 02:30 completes 0.150", z == 0.111 and tot(n) == 0.15, (z, tot(n)))
tick(n, cl, clock, 300, cl.spot * 0.98)
check("T3b nothing more is sold after the night quantity is complete", tot(n) == 0.15, tot(n))

# ---------------- T3c: four moves use all four parts, 5th move sells nothing extra, leftover = rounding rest
n, cl, msgs, clock = setup()
tick(n, cl, clock, 2330)
sp = 60000.0
for i, hm in enumerate((2340, 2350, 0, 10, 20)):
    sp *= 0.984
    tick(n, cl, clock, hm, sp)
q5 = tot(n)
tick(n, cl, clock, 230)
check("T3c four moves: 0.075 + 4 x 0.018 = 0.147, 5th move adds nothing, leftover 0.003 at 02:30 -> 0.150", q5 == 0.147 and tot(n) == 0.15, (q5, tot(n)))

# ---------------- T4: later sell has no affordable hedge -> hedges missing -> no later part
n, cl, msgs, clock = setup()
cl.no_hedge = True
tick(n, cl, clock, 2330)
tick(n, cl, clock, 10, 60000 * 0.985); tick(n, cl, clock, 230)
check("T4 earlier sale not hedged: later parts and the leftover are NOT sold (stays at half)", tot(n) == 0.075 and any("waits" in m for m in msgs), (tot(n), [m[:60] for m in msgs if "v7" in m]))
cl.no_hedge = False
n._wing_retry_t = 0                                 # the 5-minute hedge retry is due
tick(n, cl, clock, 240)
check("T4b once the hedge retry buys the far option, the leftover is sold", tot(n) == 0.15 and len(wings(n)) == 2, (tot(n), wings(n)))

# ---------------- T5: premium under the floor at the later sell
n, cl, msgs, clock = setup()
tick(n, cl, clock, 2330)
cl.thin = True
tick(n, cl, clock, 10, 60000 * 0.985)
check("T5 premium under the $10 floor at the new strike: part not sold", tot(n) == 0.075 and any("not sold yet" in m for m in msgs), tot(n))

# ---------------- T6: cap reached
n, cl, msgs, clock = setup(cap=0.10)
tick(n, cl, clock, 2330)
tick(n, cl, clock, 10, 60000 * 0.985)
p1 = tot(n)
tick(n, cl, clock, 20, 60000 * 0.985 * 0.985)
tick(n, cl, clock, 230)
check("T6 night cap 0.100: parts stop at the cap (never above)", p1 == 0.093 and tot(n) <= 0.1 + 1e-9, (p1, tot(n)))

# ---------------- T7: pause mid-night
n, cl, msgs, clock = setup()
tick(n, cl, clock, 2330)
tick(n, cl, clock, 10, 60000 * 0.985, stopped=True); tick(n, cl, clock, 230, stopped=True)
check("T7 paused mid-night: no later part, no leftover", tot(n) == 0.075, tot(n))

# ---------------- T8: restart mid-night (state file)
n, cl, msgs, clock = setup()
tick(n, cl, clock, 2330)
tick(n, cl, clock, 10, 60000 * 0.985)
n.save()
n2 = LV.LiveNight(cl, 0.05, lambda s, b="": msgs.append(s), lambda *a: None, sleep=lambda s: None, now_fn=lambda: clock[0])
v = dict(n2.S.get("v7") or {})
tick(n2, cl, clock, 20, 60000 * 0.985 * 0.985)
check("T8 restart mid-night: split state survives (1 part done) and the next part sells after the restart", v.get("done") == 1 and tot(n2) == 0.111, (v.get("done"), tot(n2)))

# ---------------- T9: brake block
n, cl, msgs, clock = setup()
tick(n, cl, clock, 2330)
n.S["brake_block_until"] = EXP
tick(n, cl, clock, 10, 60000 * 0.985); tick(n, cl, clock, 230)
check("T9 5% brake block: no later part, no leftover", tot(n) == 0.075, tot(n))

# ---------------- T10: unshiftable night (no premium 1% farther) -> far strike kept
n, cl, msgs, clock = setup(v7=dict(split=False))
o0 = NL.find(cl.chain(), "PE", far_strike)
o1, note = NV7.shift_pick([dict(o, bid=(5.0 if o["strike"] < far_strike else o["bid"])) for o in cl.chain()], "PE", o0, 60000.0, 0.01, [], NL.MIN_BID)
check("T10 unshiftable: farther strike under the floor -> far strike kept", o1["strike"] == far_strike, note)

# ---------------- T10b/c: both legs shift, all-or-nothing
def ind2(**k):
    d = ind(**k); d["hv365"] = 0.3; return d          # hv14 >= hv365 -> the opposite 1x leg is sold too
n, cl, msgs, clock = setup(v7=dict(shift=False, split=False))
tick(n, cl, clock, 2330, I=ind2())
pe0, ce0 = sold(n)[0][0], sold(n, "CE")[0][0]
n, cl, msgs, clock = setup(v7=dict(split=False))
tick(n, cl, clock, 2330, I=ind2())
pe1, ce1 = sold(n)[0][0], sold(n, "CE")[0][0]
check("T10b both legs shifted 1% of BTC farther (put lower, call higher)", 600 <= pe0 - pe1 <= 800 and 600 <= ce1 - ce0 <= 800, "put %s -> %s, call %s -> %s" % (pe0, pe1, ce0, ce1))
n, cl, msgs, clock = setup(v7=dict(split=False))
_sp = NV7.shift_pick
NV7.shift_pick = lambda ch, side, o0, *a, **k: ((o0, "test: call cannot go farther") if side == "CE" else _sp(ch, side, o0, *a, **k))
tick(n, cl, clock, 2330, I=ind2())
NV7.shift_pick = _sp
check("T10c all-or-nothing: the call leg cannot shift -> the put leg is not shifted either", sold(n)[0][0] == pe0 and sold(n, "CE")[0][0] == ce0, (sold(n), sold(n, "CE")))

# ---------------- F1/F2: flags are measured on the reference (old live-distance) strike, the hedge test on the sold strike
import csv as _csv
n, cl, msgs, clock = setup(v7=dict(shift=False, split=False), flagmode="h")
tick(n, cl, clock, 2330)
pkf = NL.make_picks(60000.0, 0.45, cl.chain(), [], far=True)["far"]["pe_m"]
rows = list(_csv.reader(open(os.path.join(TMP, "state", "prem_hist.csv"))))
ref_sym = "P-BTC-%d-031226" % pkf["live"]
refo = NL.find(cl.chain(), "PE", pkf["live"])
check("F1 moved night: sold strike is the far pick, premium/IV history is written from the reference strike", sold(n)[0][0] == pkf["strike"] and pkf["live"] != pkf["strike"] and rows[-1][3] == ref_sym and abs(float(rows[-1][1]) - round(refo["bid"] / 60000.0 * 100, 4)) < 1e-6,
      "sold %s, reference %s, history row %s" % (pkf["strike"], pkf["live"], rows[-1]))
n, cl, msgs, clock = setup(v7=dict(shift=False, split=False), flagmode="h")
tick(n, cl, clock, 2330, I=ind(moved=False))
rows = list(_csv.reader(open(os.path.join(TMP, "state", "prem_hist.csv"))))
check("F2 normal night: no far pick, flags measured on the sold strike as before", rows[-1][3] == "P-BTC-%d-031226" % sold(n)[0][0], rows[-1])

# ---------------- T11: normal (not moved) night: one sale, shift only, no split
n, cl, msgs, clock = setup()
tick(n, cl, clock, 2330, I=ind(moved=False))
q = tot(n); tick(n, cl, clock, 230, I=ind(moved=False))
check("T11 normal night: single sale of 1x base (0.050), no split, nothing at 02:30", q == 0.05 and tot(n) == 0.05 and not n.S.get("v7"), (q, tot(n)))

# ---------------- T12: call side mirror
n, cl, msgs, clock = setup()
tick(n, cl, clock, 2330, I=ind(up=False))
tick(n, cl, clock, 10, 60000 * 1.015, I=ind(up=False))
s = sold(n, "CE")
check("T12 call side: adverse = BTC up 1.5%; part at a higher new strike", len(s) == 2 and s[1][0] > s[0][0] and tot(n, "CE") == 0.093, s)

# ---------------- T13: v7 off = old behaviour
n, cl, msgs, clock = setup(v7=dict(on=False))
tick(n, cl, clock, 2330)
check("T13 master switch off: old single sale at the far strike, full quantity", sold(n) == [(far_strike, 0.15)], sold(n))

# ---------------- T14: flagged night: size fixed by the 23:30 flag (x1.5 -> 0.225 total)
n, cl, msgs, clock = setup()
n.flags = True
orig = n._rich_qty
n._rich_qty = lambda now, spot, tag, o, qty, ind=None, ref=None: ((qty * 1.5, "test flag x1.5") if tag == "trend" else (qty, ""))
tick(n, cl, clock, 2330); tick(n, cl, clock, 10, 60000 * 0.985); tick(n, cl, clock, 230)
check("T14 flag x1.5 at 23:30 carries through the night: 0.112 first, 0.028 part, total 0.225", [round(q, 3) for _, q in sold(n)][:2] == [0.112, 0.028] and tot(n) == 0.225, sold(n))

# ---------------- T15: books agree with the fake exchange (no mismatch halt)
check("T15 bot record = exchange positions after a split night", not guard.reconcile(cl.positions(), guard.expected_positions([n])) and not n.S.get("halt"))

# ---------------- sizing
c = dict(SZ.DEF)
d0 = SZ.dd_base(c, 60500, 0, 85)
d1 = SZ.dd_base(dict(c, basis="closed"), 60500, 0, 85)
d2 = SZ.dd_base(c, 60500, 25000 / 85.0 + 0.01, 85)
d3 = SZ.dd_base(c, 60500, 24000 / 85.0, 85)
d4 = SZ.dd_base(c, 60500, -500, 85)
d5 = SZ.dd_base(dict(c, basis="closed"), 60500, 50000 / 85.0 + 0.01, 85)
check("S1 open-loss basis start = 0.05; closed-loss basis = 0.08", d0["base"] == 0.05 and d1["base"] == 0.08, (d0["base"], d1["base"]))
check("S2 Rs 25,000 profit -> accepted 37,500 (open 0.07); just under -> still 25,000", d2["accepted"] == 37500 and d2["base"] == 0.07 and d3["accepted"] == 25000, (d2["base"], d3["accepted"]))
check("S3 loss: steps back at once, never below the starting Rs 25,000", d4["accepted"] == 25000 and d4["base"] == 0.05, d4)
check("S4 closed basis ladder 25,000 -> 37,500 -> 50,000 = 0.08 / 0.12 / 0.16", (d1["base"], SZ.dd_base(dict(c, basis="closed"), 60500, 25001 / 85.0, 85)["base"], d5["base"]) == (0.08, 0.12, 0.16))
import autosize as AS
st = dict(max_base=0.5, last_set=0.27, ceiling=0.5, ceiling_from_ts=0)
D = AS.decide(14500.0, 480.0, 0.27, True, st, time.time(), dd_cap=0.05)
D2 = AS.decide(14500.0, 480.0, 0.27, True, st, time.time())
D3 = AS.decide(200.0, 480.0, 0.05, True, dict(st, last_set=0.05), time.time(), dd_cap=0.05)
check("S5 autosize: drawdown cap cuts 0.27 -> 0.05; capital mode unchanged (0.27 -> 0.30); small balance still wins (capital stays the ceiling)",
      (D["action"], D["base"]) == ("cut", 0.05) and D2["base"] == 0.3 and D3["action"] == "pause", (D, D2["base"], D3["action"]))

bad = [r for r in RES if not r[1]]
print("\n%d tests, %d failed" % (len(RES), len(bad)))
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(1 if bad else 0)
