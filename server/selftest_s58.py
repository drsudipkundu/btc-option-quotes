"""Self-test for stage 58 (an order is finished only when Delta says so). Fake exchange of selftest_estop.py. No network, no orders."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "selftest_estop.py")).read().split("# A: unprotected call")[0]
exec(compile(src, os.path.join(HERE, "selftest_estop.py"), "exec"))
import s58 as S58
RES.clear()


class Bad(FakeX):
    """Delta with faults: cancels refused, reads refused, replies lost. Waiting bids can be filled later by fill()"""
    def __init__(self):
        FakeX.__init__(self)
        self.nocancel = self.noread = 0      # how many of the next calls fail (big number = always)
        self.lose = None                     # "arrives" / "never": the next place() times out
        self.log, self.meta, self.gapbid = [], {}, False

    def ticker(self, sym):
        t = FakeX.ticker(self, sym)
        return t

    def place(self, sym, side, size, price, reduce_only=False, cid=None):
        if self.lose == "never":
            self.lose = None; self.log.append(("lost", sym, side, size)); raise RuntimeError("Read timed out")
        o = FakeX.place(self, sym, side, size, price, reduce_only, cid)
        self.meta[o["id"]] = dict(sym=sym, side=side, price=price, cid=cid, ro=reduce_only)
        self.log.append(("place", sym, side, size, price, reduce_only))
        if self.lose == "arrives":
            self.lose = None; raise RuntimeError("Read timed out")
        return o

    def cancel(self, oid, sym):
        if self.nocancel > 0:
            self.nocancel -= 1; raise RuntimeError("HTTP 500 cancel refused")
        FakeX.cancel(self, oid, sym)

    def order(self, oid):
        if self.noread > 0:
            self.noread -= 1; raise RuntimeError("HTTP 500 read refused")
        return FakeX.order(self, oid)

    def _p(self, meth, path, params=None, body=None):
        if meth == "GET" and path in ("/v2/orders", "/v2/orders/history"):
            live = path == "/v2/orders"
            return {"result": [dict(id=k, state=o["state"], size=o["size"], unfilled_size=o["unfilled"], average_fill_price=o["avg"], paid_commission=o["fee"],
                                    client_order_id=self.meta.get(k, {}).get("cid"), product_symbol=self.meta.get(k, {}).get("sym"), side=self.meta.get(k, {}).get("side"))
                               for k, o in self.ords.items() if k in self.meta and (o["state"] in ("open", "pending")) == live]}
        return FakeX._p(self, meth, path, params, body)

    def fill(self, oid, n=None):
        o, m = self.ords[oid], self.meta[oid]
        assert o["state"] == "open", o
        n = n or o["unfilled"]
        o["avg"] = (o["avg"] * o["filled"] + m["price"] * n) / (o["filled"] + n)
        o["filled"] += n; o["unfilled"] -= n; o["fee"] += 0.001 * n
        if not o["unfilled"]:
            o["state"] = "closed"
        self.pos[m["sym"]] = self.pos.get(m["sym"], 0) + (n if m["side"] == "buy" else -n)

    def waiting(self):
        return [k for k, o in self.ords.items() if o["state"] == "open" and k in self.meta and not self.meta[k]["ro"]]


def new(on=True, polite=0.01):
    n, cl, msgs, clock = fresh()
    cl = Bad(); n.cl = cl; n.ch = cl.chain()
    jw("night_s58.json", dict(on=on, every_s=0, lost_looks=2)); jw("night_estop.json", dict(on=False)); jw("night_exitcheap.json", dict(on=False))
    jw("night_wingmix.json", dict(on=False))
    c = json.load(open(os.path.join(TMP, "state", "night_live_cfg.json"))); c.update(wing_polite_s=polite, wing_tries=1, wing_cap=1.0, wing_max=0.9, wing_max_put=0.9, polite_s=polite, retries=0, fill_wait_s=0.01)
    jw("night_live_cfg.json", c); n.cfg = LV.cfg()
    n.logs = []; n.log = lambda s: n.logs.append(s)
    clock[0] = at(1, 0)
    return n, cl, msgs, clock


def step(n, cl, clock, spot=60000):
    cl.spot = spot; n._wing_retry_t = 0
    n.step(clock[0], spot, cl.chain(), ind(up=False), False)


buys = lambda cl: [x for x in cl.log if x[2] == "buy" and x[0] == "place" and not x[5]]
wq = lambda n: round(sum(l["qty"] for l in n.S["legs"] if l.get("kind") == "wing" and not l["closed"]), 3)
sq = lambda n: round(sum(l["qty"] for l in n.S["legs"] if l["dir"] == "S" and not l["closed"]), 3)


def night(on):
    """the night of 22-Dec: sold 13 calls, no protection taken at the asking price; the waiting bid is not cancelled and fills later"""
    n, cl, msgs, clock = new(on)
    S = add(n, cl, "CE", 62000, "S", "main", 0.013, 60.0)
    real = n._sweep; n._sweep = lambda *a, **k: (0, 0.0, 0.0)       # the asking price ran away: only the waiting bid is tried
    cl.nocancel = 10 ** 6
    n._wing_quiet = False; n._buy_wings(clock[0], 60000, [dict(S)])
    first = cl.waiting()
    n._sweep = real
    return n, cl, msgs, clock, S, first


# A  the real fault, old code: 26 bought for 13 sold, halt
n, cl, msgs, clock, S, w = night(False)
step(n, cl, clock)
[cl.fill(k) for k in w if cl.ords[k]["state"] == "open"]; n.check_books("minute check")
check("A1 old behaviour reproduces the night: 26 protections on Delta, 13 in the books, halt", len(w) >= 1 and sum(v for v in cl.pos.values() if v > 0) == 26 and wq(n) == 0.013 and n.S.get("halt"), (w, cl.pos, wq(n)))
# B  stage 58: same faults, cancel refused for ever, old bid fills later
n, cl, msgs, clock, S, w = night(True)
check("B1 one waiting bid only, kept as unconfirmed, told", len(cl.waiting()) == 1 and len(n.S["pend58"]) == 1 and any("ORDER NOT CONFIRMED" in m for m in msgs), (cl.waiting(), n.S.get("pend58")))
k = len(buys(cl)); step(n, cl, clock); step(n, cl, clock)
check("B2 no second protection order while it is unsettled", len(buys(cl)) == k, buys(cl))
check("B3 every failed cancel is in the log with its reason", sum("cancel refused" in x for x in n.logs) >= 5)
cl.fill(w[0]); n.check_books("minute check")
check("B4 filled but not booked yet: no false halt", not n.S.get("halt"))
step(n, cl, clock)
L = [l for l in n.S["legs"] if l.get("kind") == "wing"]
check("B5 late fill booked once: 13 protections for 13 sold, right price, right cover", wq(n) == 0.013 and len(L) == 1 and L[0]["cover"] == S["id"] and abs(L[0]["entry"] - cl.meta[w[0]]["price"]) < 1e-9 and any("LATE FILL booked" in m for m in msgs), L)
step(n, cl, clock); n.check_books("minute check")
check("B6 no more buying, books equal Delta, nothing pending, no halt", sum(v for v in cl.pos.values() if v > 0) == 13 and ok_books(n) and not n.S["pend58"] and not n.S.get("halt"), cl.pos)
# C  cancel refused twice, then works: order confirmed inside the same try, protection bought at the next retry, 13 only
n, cl, msgs, clock, S, w = night(True)
cl.nocancel = 0; step(n, cl, clock); step(n, cl, clock)
check("C1 cancelled later, then bought normally: 13 only", wq(n) == 0.013 and sum(v for v in cl.pos.values() if v > 0) == 13 and ok_books(n) and not n.S["pend58"], cl.pos)
n, cl, msgs, clock = new(); cl.nocancel = 2
f = n._order("C-BTC-64000-031226", "buy", 5, 1.0, False, 0.01)
check("C2 two refused cancels, third works: 0 filled, confirmed, nothing kept", f[0] == 0 and not n.S.get("pend58") and not cl.waiting())
# D  partly filled before, rest later
n, cl, msgs, clock = new(); add(n, cl, "CE", 62000, "S", "main", 0.013, 60.0); S = n.S["legs"][0]
real = n._sweep; n._sweep = lambda *a, **k: (0, 0.0, 0.0)
cl.nocancel = 10 ** 6
pl = cl.place
def part(*a, **k):
    o = pl(*a, **k)
    if not o["filled"]: cl.fill(o["id"], 4); o = FakeX.order(cl, o["id"])
    return o
cl.place = part; n._buy_wings(clock[0], 60000, [dict(S)]); cl.place = pl; n._sweep = real
check("D1 4 of 13 booked at once", wq(n) == 0.004, wq(n))
step(n, cl, clock); q = wq(n); cl.fill(cl.waiting()[0]); step(n, cl, clock); step(n, cl, clock)
check("D2 the other 9 booked when they fill, 13 in all", q == 0.004 and wq(n) == 0.013 and ok_books(n), (q, wq(n), cl.pos))
fe = sum(l["fee"] for l in n.S["legs"] if l.get("kind") == "wing")
check("D3 fees booked once", abs(fe - 0.013) < 1e-9, fe)
# E  SALE: waiting sale not cancelled, fills later -> booked as a sale, not sold twice, protection bought
n, cl, msgs, clock = new(); n.S["v7"] = dict(night=n.S["night"], tag="trend", side="CE", sold=0.0, Q=0.02, dead=True)
o = next(x for x in cl.chain() if x["sym"] == "C-BTC-62000-031226")
real = n._sweep; n._sweep = lambda *a, **k: (0, 0.0, 0.0); cl.nocancel = 10 ** 6
r1 = n._open(clock[0], 60000, "trend", "main", "CE", o, 0.01, "S"); n._sweep = real
sells = lambda: [x for x in cl.log if x[2] == "sell" and x[0] == "place" and not x[5]]
k = len(sells()); r2 = n._open(clock[0], 60000, "trend", "main", "CE", o, 0.01, "S")
check("E1 no second sale while the first is unsettled", r1 is None and r2 is None and len(sells()) == k == 1, sells())
cl.fill(cl.waiting()[0]); cl.nocancel = 0; step(n, cl, clock)
sl = [l for l in n.S["legs"] if l["dir"] == "S"]
check("E2 late sale booked: 10 sold, counted in the split, marked as fired", len(sl) == 1 and sl[0]["qty"] == 0.01 and sl[0]["set"] == "trend" and n.S["v7"]["sold"] == 0.01 and "trend" in n.S["fired"], sl)
step(n, cl, clock)
check("E3 it gets its protection at once and a buy-back order", wq(n) == 0.01 and sl[0].get("tp_oid") and ok_books(n), (wq(n), cl.pos))
# F  reply lost
n, cl, msgs, clock = new(); cl.lose = "arrives"
f = n._order("C-BTC-64000-031226", "buy", 5, 9999.0, False, 0.01)
check("F1 reply lost, order did arrive and filled: found by tag, counted", f[0] == 5 and cl.pos.get("C-BTC-64000-031226") == 5 and not n.S.get("pend58"), f)
n, cl, msgs, clock = new(); cl.lose = "never"
f = n._order("C-BTC-64000-031226", "buy", 5, 9999.0, False, 0.01)
check("F2 reply lost, never arrived: nothing counted, watched", f[0] == 0 and len(n.S["pend58"]) == 1)
S58.tick(n, clock[0]); n.S["pend58"] and n.S["pend58"][0].update(look_t=0); S58.tick(n, clock[0])
check("F3 looked up twice, then forgotten; new orders allowed", not n.S["pend58"] and n._order("C-BTC-64000-031226", "buy", 5, 9999.0, False, 0.01)[0] == 5)
n, cl, msgs, clock = new(); n.cl.place  # two orders in the same instant: the lost one must not be mistaken for the first
rt = time.time; T0 = rt(); time.time = lambda: T0
n._order("C-BTC-64000-031226", "buy", 5, 9999.0, False, 0); cl.lose = "never"
f = n._order("C-BTC-64000-031226", "buy", 5, 9999.0, False, 0); time.time = rt
check("F4 same instant, same size: lost order not mixed up with the first", f[0] == 0 and len(n.S["pend58"]) == 1, f)
# G  clear refusal: as before
n, cl, msgs, clock = new()
def refuse(*a, **k): raise RuntimeError("HTTP 400 max_oi_breached")
pl = cl.place; cl.place = refuse
f = n._order("C-BTC-64000-031226", "buy", 5, 9999.0, False, 0.01)
check("G1 refused by Delta: failed try, nothing watched", f[0] == 0 and not n.S.get("pend58") and getattr(n, "_refused", None))
# H  closing is never blocked; a late closing fill is booked on the leg
n, cl, msgs, clock = new(); P = add(n, cl, "PE", 57000, "S", "main", 0.01, 30.0)
n.S["pend58"] = [dict(oid=999, cid="x", sym="P-BTC-55000-031226", side="buy", n=5, ro=False, booked=0, bval=0, bfee=0, t=time.time(), looks=0, night=n.S["night"], ctx={})]
cl.ords[999] = dict(id=999, state="open", size=5, unfilled=5, filled=0, avg=0.0, fee=0.0, reason=""); cl.meta[999] = dict(sym="P-BTC-55000-031226", side="buy", price=5, cid="x", ro=False)
check("H1 new protection blocked, closing order goes through", n._order("P-BTC-55000-031226", "buy", 5, 9999.0, False, 0.01)[0] == 0 and n._order(P["sym"], "buy", 4, 9999.0, True, 0.01)[0] == 4)
n, cl, msgs, clock = new(); P = add(n, cl, "PE", 57000, "S", "main", 0.01, 30.0); cl.nocancel = 10 ** 6
f = n._order(P["sym"], "buy", 10, 2.0, True, 0.01); oid = n.S["pend58"][0]["oid"]
cl.fill(oid); S58.tick(n, clock[0])
check("H2 late buy-back booked: leg closed with its profit", P["closed"] and P["exit"] == 2.0 and abs(P["pnl"] - (28 * 0.01 - 0.01)) < 1e-6 and ok_books(n), P)
# I  resting 90 % buy-back whose cancel fails is remembered and its later fill booked
n, cl, msgs, clock = new(); P = add(n, cl, "PE", 57000, "S", "main", 0.01, 30.0); n._tp_place(P); oid = P["tp_oid"]
cl.nocancel = 1; cl.noread = 1; n._tp_cancel(clock[0], P)
check("I1 kept", len(n.S["pend58"]) == 1 and P["tp_oid"] is None)
cl.nocancel = 10 ** 6; cl.fill(oid); S58.tick(n, clock[0])
check("I2 its fill is booked", P["closed"] and ok_books(n) and not n.S["pend58"])
# J  survives a restart (kept in the saved state), blind period ends -> halt works again
n, cl, msgs, clock, S, w = night(True)
st = json.load(open(n.state_path))
check("J1 unconfirmed order is in the saved file", len(st.get("pend58", [])) == 1)
n.S["pend58"][0]["t"] = time.time() - 700; cl.fill(w[0]); n.check_books("minute check")
check("J2 after 10 minutes a difference halts as before", bool(n.S.get("halt")))
# K  opposite leg bought hedge-first: late protection belongs to it
n, cl, msgs, clock = new(); n.S["oppf"] = dict(night=n.S["night"], tag="extra", kind="extra", side="PE", Q=0.01, sold=0.0, wing=0.0, tries=1, next=9e12, done=False, told=True, note="", pk="m", sym="x")
real = n._sweep; n._sweep = lambda *a, **k: (0, 0.0, 0.0); cl.nocancel = 10 ** 6
n._buy_wings(clock[0], 60000, [dict(id=77, side="PE", sym="P-BTC-57000-031226", strike=57000.0, qty=0.01, entry=60.0, dir="S", kind="extra")]); n._sweep = real
cl.fill(cl.waiting()[0]); S58.tick(n, clock[0])
L = [l for l in n.S["legs"] if l.get("kind") == "wing"]
check("K1 booked for the opposite leg", len(L) == 1 and L[0].get("oppf") == n.S["night"] and n.S["oppf"]["wing"] == 0.01, L)
import oppfirst
check("K2 held for its sale: not released, looked at again at once", n.S["oppf"]["next"] == 0 and (step(n, cl, clock), wq(n))[1] == 0.01, wq(n))
n, cl, msgs, clock = new(); P = add(n, cl, "PE", 57000, "S", "main", 0.01, 30.0); cl.nocancel = 10 ** 6
f = n._order(P["sym"], "buy", 10, 2.0, True, 0.01); P.update(closed=True, pnl=0.1); n.S["pend58"][0]["ro"] = False; n.S["finished"] = None
step(n, cl, clock); a1 = S58.awake(n, clock[0]), n.S.get("finished")
cl.nocancel = 0; step(n, cl, clock); step(n, cl, clock)
check("K3 night waits for the unconfirmed order, stays awake, then finishes", a1 == (True, None) and n.S.get("finished") == n.S["night"] and not S58.awake(n, clock[0]), (a1, n.S.get("finished")))
# L  resting buy-back whose reply was lost: found, cancelled, placed again; if it filled meanwhile it is booked
n, cl, msgs, clock = new(); P = add(n, cl, "PE", 57000, "S", "main", 0.01, 30.0); cl.lose = "arrives"; n._tp_place(P)
check("L1 lost buy-back is watched, no second one yet", len(n.S["pend58"]) == 1 and P.get("tp_oid") is None and (n._tp_place(P), len([o for o in cl.ords.values() if o["state"] == "open"]))[1] == 1)
S58.tick(n, clock[0]); n._tp_place(P)
check("L2 found and cancelled, then a new one rests", not n.S["pend58"] and P.get("tp_oid") and len([o for o in cl.ords.values() if o["state"] == "open"]) == 1)
n, cl, msgs, clock = new(); P = add(n, cl, "PE", 57000, "S", "main", 0.01, 30.0); cl.lose = "arrives"; n._tp_place(P); cl.fill(1); S58.tick(n, clock[0])
check("L3 it filled meanwhile: booked, books equal Delta", P["closed"] and ok_books(n), P)
# N  protection-first route: while a SALE is unsettled no second protection is bought for the same sale, but a sold leg in the books still gets its own
n, cl, msgs, clock = new(); real = add(n, cl, "CE", 62000, "S", "main", 0.01, 60.0)
n.S["pend58"] = [dict(oid=999, cid="x", sym="C-BTC-63000-031226", side="sell", n=5, ro=False, booked=0, bval=0, bfee=0, t=time.time(), looks=0, night=n.S["night"], ctx={})]
n._buy_wings(clock[0], 60000, [dict(real, id=500)]); a0 = wq(n); n._buy_wings(clock[0], 60000, [dict(real)])
check("N1", a0 == 0 and wq(n) == 0.01, (a0, wq(n)))
# M  Delta healthy: nothing different
n, cl, msgs, clock = new(); S = add(n, cl, "CE", 62000, "S", "main", 0.013, 60.0); step(n, cl, clock); step(n, cl, clock)
check("M1 healthy exchange: 13 bought, no messages from stage 58, no log lines", wq(n) == 0.013 and ok_books(n) and not n.S.get("pend58") and not any("NOT CONFIRMED" in m or "LATE" in m for m in msgs) and not any(x.startswith("s58") for x in n.logs), n.logs)
fails = [r for r in RES if not r[1]]
print("S58 SELFTEST: %d checks, %d failed" % (len(RES), len(fails)))
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(1 if fails else 0)
