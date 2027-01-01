"""Self-test for stage 70 (trend leg waits for the slowdown, stays armed, quantity by open loss). Harness of stage 68 / 67.
old: Self-test for stage 67 (no trend CALL without protection on offer). Fake exchange of selftest_v7.py, helpers of selftest_s56.py. No network, no orders."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "selftest_s56.py")).read().split("n, cl, msgs, clock, I = st(d=None)\n")[0]
exec(compile(src, os.path.join(HERE, "selftest_s56.py"), "exec"))
RES.clear(); st0 = st
def st(sides=("PE", "CE"), d="CE", up=False, go=True, **k):
    r = st0(d=d, up=up, go=False, **k); g = json.load(open(os.path.join(TMP, "state", "night_putgap.json")))
    if sides: g["sides"] = list(sides)
    jw("night_putgap.json", g)
    if go: T(r[0], r[1], r[3], 2330, I=r[4])
    return r
ce = lambda n: tot(n, "CE")
bare = lambda n: sum(1 for l in n.S["legs"] if l["dir"] == "S" and l["side"] == "CE" and l.get("kind") in ("main", "quiet") and sum(w["qty"] for w in n.S["legs"] if w.get("cover") == l["id"]) < l["qty"] - 1e-9)

import s68 as S68, s67 as S67, oppfirst as OF, math, s54
def tl(on=True, **k): jw("night_tleg.json", dict(on=on, **k))
def due(n):
    T_ = n.S.get("tleg") or {}
    for s in ("CE", "PE"):
        if isinstance(T_.get(s), dict): T_[s]["next"] = 0
def TT(n, cl, clock, hm, *a, **k): due(n); T(n, cl, clock, hm, *a, **k)
tls = lambda n: [(l["strike"], round(l["qty"], 3)) for l in n.S["legs"] if l.get("set") == "tleg" and l["dir"] == "S"]
tw = lambda n: [(w["strike"], round(w["qty"], 3)) for w in n.S["legs"] if w.get("kind") == "wing" and any(l["id"] == w.get("cover") and l.get("set") == "tleg" for l in n.S["legs"])]
def ts(on=True, cfgk=None, **k):
    k.setdefault("d", None); r = st(go=False, **k); tl(on, **(cfgk or {})); jw("night_touch.json", dict(on=False)); g = json.load(open(os.path.join(TMP, "state", "night_putgap.json"))); g.update(part=True, part_min=5, sides=["PE", "CE"], until_hm=240); jw("night_putgap.json", g); T(r[0], r[1], r[3], 2330, I=r[4]); return r
mw = lambda n: {w["strike"] for w in n.S["legs"] if w.get("kind") == "wing" and not any(l["id"] == w.get("cover") and l.get("set") == "tleg" for l in n.S["legs"])}

NEW = dict(slow_n=30, lat=0.5, dyn=True)
CAL = []
def mk(old_hi, rec_hi, old_lo=60000.0, rec_lo=60000.0, gap=False, fail=False):
    def f(t0, t1):
        CAL.append((t0, t1))
        if fail: raise RuntimeError("no network")
        cut = t1 - 1800; out = []; t = int(t0) // 60 * 60
        while t < t1 - (600 if gap else 0):
            o = t + 60 <= cut; out.append(dict(time=t, high=old_hi if o else rec_hi, low=old_lo if o else rec_lo)); t += 60
        return out
    return f
zc, zl, zh = S68.candles, S68.open_loss, S68.hedge_ask
S68.open_loss = lambda bot, ch, op, src: 1e6                      # a large open loss: the limit decides (as in 52 of 52 test sales)
def waits(m): return sum("waits for the slowdown" in x for x in m)

n, cl, msgs, clock, I = ts(cfgk=NEW); S68.candles = mk(64000.0, 64150.0)
TT(n, cl, clock, 100, 63900.0, I=I); check("A1 BTC below the sold strike, never touched: nothing, prices not even asked", tls(n) == [] and not CAL, (tls(n), CAL))
q0 = sum(int(round(l["qty"] * 1000)) for l in n.open_legs() if l["dir"] == "S" and l["side"] == "CE" and l.get("kind") in ("main", "extra")); far0 = max(x[0] for x in sold(n, "CE"))
TT(n, cl, clock, 105, 64100.0, I=I); a = tls(n); w1 = waits(msgs); TT(n, cl, clock, 110, 64150.0, I=I)
check("A2 touched, BTC still making new highs: NOT sold, told once", a == [] and tls(n) == [] and w1 == 1 and waits(msgs) == 1 and (n.S["tleg"]["CE"].get("touch")), (a, tls(n), w1, waits(msgs)))
S68.candles = mk(64150.0, 64120.0); TT(n, cl, clock, 145, 64110.0, I=I); b = tls(n)
check("A3 no new high for 30 minutes: ONE trend leg, half size, fully hedged", len(b) == 1 and abs(b[0][1] - (q0 // 2) / 1000.0) < 1e-9 and tw(n) and abs(tw(n)[0][1] - b[0][1]) < 1e-9 and b[0][0] > far0, (q0, b, tw(n)))
TT(n, cl, clock, 200, 64300.0, I=I); check("A4 once a night per side", tls(n) == b, tls(n))

n, cl, msgs, clock, I = ts(cfgk=NEW); S68.candles = mk(64150.0, 64050.0); TT(n, cl, clock, 105, 64100.0, I=I); n0 = tls(n)
n, cl, msgs, clock, I = ts(cfgk=NEW); S68.candles = mk(64000.0, 64150.0); TT(n, cl, clock, 105, 64100.0, I=I); S68.candles = mk(64150.0, 64050.0); TT(n, cl, clock, 145, 63950.0, I=I)
check("B1 stays armed: BTC back just inside the strike (touch chance above 50 %) and slow: sold", len(tls(n)) == 1 and tw(n), tls(n))
check("B1b slow already at the touch: sold at once", len(n0) == 1, n0)
n, cl, msgs, clock, I = ts(cfgk=NEW); S68.candles = mk(64000.0, 64150.0); TT(n, cl, clock, 105, 64100.0, I=I); S68.candles = mk(64150.0, 63000.0); TT(n, cl, clock, 145, 60500.0, I=I); a = tls(n); TT(n, cl, clock, 200, 64110.0, I=I)
check("B2 BTC far back inside (chance under 50 %): not sold; at the strike again and slow: sold", a == [] and len(tls(n)) == 1, (a, tls(n)))
n, cl, msgs, clock, I = ts(cfgk=NEW); S68.candles = mk(64150.0, 64050.0); TT(n, cl, clock, 105, 63950.0, I=I)
check("B3 close to the strike but NEVER touched: nothing", tls(n) == [], tls(n))

n, cl, msgs, clock, I = ts(cfgk=NEW); S68.candles = mk(0, 0, fail=True); TT(n, cl, clock, 105, 64100.0, I=I); a = tls(n); S68.candles = mk(64150.0, 64050.0, gap=True); TT(n, cl, clock, 110, 64100.0, I=I)
check("C1 prices not readable / not complete: NOT sold", a == [] and tls(n) == [] and waits(msgs) >= 1, (a, tls(n)))
S68.candles = mk(64150.0, 64050.0); TT(n, cl, clock, 115, 64100.0, I=I); check("C2 prices back and slow: sold", len(tls(n)) == 1, tls(n))
n, cl, msgs, clock, I = ts(cfgk=NEW); S68.candles = mk(64150.0, 64050.0); TT(n, cl, clock, 2345, 64100.0, I=I)
check("C3 night sale less than 30 minutes old: waits", tls(n) == [], tls(n))
n, cl, msgs, clock, I = ts(up=True, cfgk=NEW); p0 = [x for x in sold(n)]; kp = max(k for k, q in p0); S68.candles = mk(70000.0, 70000.0, old_lo=kp - 50.0, rec_lo=kp - 150.0); TT(n, cl, clock, 105, kp - 100.0, I=I); a = [l for l in n.S["legs"] if l.get("set") == "tleg"]
S68.candles = mk(70000.0, 70000.0, old_lo=kp - 150.0, rec_lo=kp - 120.0); TT(n, cl, clock, 145, kp - 100.0, I=I); b = [(l["strike"], l["side"]) for l in n.S["legs"] if l.get("set") == "tleg" and l["dir"] == "S"]
check("D1 put side: new lows = wait, no new low for 30 minutes = sold below everything sold", a == [] and len(b) == 1 and b[0][1] == "PE" and b[0][0] < min(k for k, q in p0), (a, b, p0))

S68.candles = mk(64150.0, 64050.0)
n, cl, msgs, clock, I = ts(cfgk=NEW); S68.open_loss = lambda bot, ch, op, src: 0.30; S68.hedge_ask = lambda bot, spot, o, q: float(o["bid"]) - 100.0; TT(n, cl, clock, 105, 64100.0, I=I)
check("E1 small open loss: only the contracts that recover it (0.30 USD / 100 USD net = 3), hedged", [q for k, q in tls(n)] == [0.003] and tw(n)[0][1] == 0.003, (tls(n), tw(n)))
n, cl, msgs, clock, I = ts(cfgk=NEW); S68.open_loss = lambda bot, ch, op, src: -5.0; TT(n, cl, clock, 105, 64100.0, I=I); TT(n, cl, clock, 110, 64100.0, I=I)
check("E2 no open loss on the side: no trend leg tonight, told once", tls(n) == [] and n.S["tleg"]["CE"].get("done") and sum("trend leg not needed" in x for x in msgs) == 1, tls(n))
n, cl, msgs, clock, I = ts(cfgk=NEW); S68.open_loss = lambda bot, ch, op, src: None; S68.hedge_ask = zh; TT(n, cl, clock, 105, 64100.0, I=I); q0 = sum(int(round(l["qty"] * 1000)) for l in n.open_legs() if l["dir"] == "S" and l["side"] == "CE" and l.get("kind") in ("main", "extra"))
check("E3 a price for the loss is missing: the limit (half) is used", len(tls(n)) == 1 and abs(tls(n)[0][1] * 1000 - q0 // 2) < 1e-6, (q0, tls(n)))
n, cl, msgs, clock, I = ts(cfgk=NEW); S68.open_loss = zl; S68.hedge_ask = zh; TT(n, cl, clock, 105, 64100.0, I=I); x = tls(n); q0 = sum(int(round(l["qty"] * 1000)) for l in n.open_legs() if l["dir"] == "S" and l["side"] == "CE" and l.get("kind") in ("main", "extra"))
check("E4 real loss and hedge price from the (test) market: runs, at most half, hedged or not needed", (len(x) == 1 and 0 < x[0][1] * 1000 <= q0 // 2 + 1e-6 and tw(n)) or (x == [] and n.S["tleg"]["CE"].get("done")), (x, q0, n.S["tleg"]["CE"]))
by = lambda n: {o["sym"]: o for o in n.ch}
n, cl, msgs, clock, I = ts(cfgk=NEW); S68.open_loss = lambda bot, ch, op, src: 1e6; TT(n, cl, clock, 105, 64100.0, I=I); op = n.open_legs(); srcl = [l for l in op if l["dir"] == "S" and l["side"] == "CE" and l.get("kind") in ("main", "extra")]
ch2 = [dict(sym=l["sym"], ask=l["entry"] + 10.0, bid=l["entry"] + 9.0) for l in srcl] + [dict(sym=w["sym"], bid=w["entry"] + 2.0, ask=w["entry"] + 3.0) for w in op if w.get("kind") == "wing"]
exp = sum(10.0 * l["qty"] for l in srcl) - sum(2.0 * w["qty"] for w in op if w.get("kind") == "wing" and any(w.get("cover") == l["id"] for l in srcl))
check("E5 open loss = cost to close - premium - hedge gain", abs(zl(n, ch2, op, srcl) - exp) < 1e-9 and zl(n, ch2[1:], op, srcl) is None, (zl(n, ch2, op, srcl), exp))
check("E6 chance of a touch: 1 at the strike, about 0.5 a little inside, small far inside", S68.chance(64000, 64000, .45, 50000, True) == 1.0 and S68.chance(64000, 60000, .45, 50000, True) < 0.01 and 0.5 < S68.chance(64000, 63900, .45, 50000, True) < 1.0 and S68.chance(60000, 59000, .45, 50000, False) == 1.0)

S68.open_loss = lambda bot, ch, op, src: 1e6
for nm in ("paused", "halt", "loss brake", "/cut", "emergency protection"):
    n, cl, msgs, clock, I = ts(cfgk=NEW)
    if nm == "halt": n.S["halt"] = "test"
    if nm == "loss brake": n.S["brake_block_until"] = clock[0].timestamp() + 86400
    if nm == "/cut": n.S["cut_night"] = n.S["night"]
    if nm == "emergency protection": n.S["legs"].append(dict(id=900, set="ins", kind="ins", side="CE", sym="C-BTC-70000-031226", strike=70000.0, qty=0.05, dir="B", entry=1.0, t=clock[0].isoformat(), closed=False, exit=None, fee=0))
    TT(n, cl, clock, 105, 64100.0, I=I, stopped=(nm == "paused")); check("F %s: no trend leg" % nm, tls(n) == [], tls(n))
n, cl, msgs, clock, I = ts(on=False, cfgk=NEW); TT(n, cl, clock, 105, 64100.0, I=I); check("G1 switch off: nothing", tls(n) == [])
n, cl, msgs, clock, I = ts(); S68.candles = mk(64000.0, 64150.0); CAL.clear(); TT(n, cl, clock, 105, 64100.0, I=I)
check("G2 switch file without the new settings: stage 68 exactly (sold at the touch, prices not asked)", len(tls(n)) == 1 and not CAL, (tls(n), CAL))
n, cl, msgs, clock, I = ts(cfgk=NEW); S68.candles = mk(64150.0, 64050.0); TT(n, cl, clock, 105, 64100.0, I=I); b = tls(n); n.save(); n = LV.LiveNight(cl, 0.05, lambda s, b="": None, lambda *a: None, sleep=lambda s: None, now_fn=lambda: clock[0]); TT(n, cl, clock, 115, 64200.0, I=I)
check("G3 bot restarted after the sale: not sold again", tls(n) == b and len(b) == 1, tls(n))
n, cl, msgs, clock, I = ts(cfgk=NEW); S68.candles = mk(64000.0, 64150.0); TT(n, cl, clock, 105, 64100.0, I=I); n.save(); n = LV.LiveNight(cl, 0.05, lambda s, b="": None, lambda *a: None, sleep=lambda s: None, now_fn=lambda: clock[0]); S68.candles = mk(64150.0, 64050.0); TT(n, cl, clock, 145, 63950.0, I=I)
check("G4 bot restarted while waiting: the touch is remembered, sold after the slowdown", len(tls(n)) == 1, tls(n))
import guard as G_
def lims(**k):
    p = os.path.join(TMP, "state", "limits.json"); d = json.load(open(p)) if os.path.exists(p) else {}; d.update(k); json.dump(d, open(p, "w"))
L0 = os.path.join(TMP, "state", "limits.json"); keep = open(L0).read() if os.path.exists(L0) else None
S68.candles = mk(64150.0, 64050.0)
n, cl, msgs, clock, I = ts(cfgk=dict(NEW, f=4.0)); TT(n, cl, clock, 100, 63900.0, I=I); lims(max_order_btc=0.1); r0, t0 = S68.limit_room(n); TT(n, cl, clock, 105, 64100.0, I=I); x = tls(n)
check("I1 a high limit (4 x) later: cut to the room the size limits leave (per-order limit 0.1 BTC), sold and hedged, not refused", r0 == 100 and "per-order" in t0 and len(x) == 1 and abs(x[0][1] - 0.1) < 1e-9 and abs(tw(n)[0][1] - 0.1) < 1e-9 and not any("trend leg not sold" in m for m in msgs), (r0, t0, x, tw(n)))
open(L0, "w").write(keep) if keep is not None else os.remove(L0)
n, cl, msgs, clock, I = ts(cfgk=NEW); q = n.S.get("qcap") or {}; lims(max_sold_night_btc=round(float(q.get("sold", 0)) + 0.004, 3)); r1, t1 = S68.limit_room(n)
lims(max_sold_night_btc=99.0, max_bought_night_btc=round(float(q.get("bought", 0)) + 0.007, 3)); r2, t2 = S68.limit_room(n)
pos = G_.open_btc(cl.positions()); lims(max_bought_night_btc=99.0, max_open_btc=round(pos + 0.012, 3)); r3, t3 = S68.limit_room(n)
check("I2 room under each limit: 4 left to sell tonight, 7 left to buy tonight, open total counts sold + hedge (0.012 -> 6)", (r1, r2, r3) == (4, 7, 6) and "sold-per-night" in t1 and "bought-per-night" in t2 and "open-total" in t3, (r1, t1, r2, t2, r3, t3))
open(L0, "w").write(keep) if keep is not None else os.remove(L0)
zr = S68.limit_room; S68.limit_room = lambda bot: (4, "test limit, 0.004 BTC left"); n, cl, msgs, clock, I = ts(cfgk=NEW); TT(n, cl, clock, 105, 64100.0, I=I); S68.limit_room = zr
check("I2b room for 4 contracts: 4 sold and hedged", [q for k, q in tls(n)] == [0.004] and tw(n)[0][1] == 0.004, (tls(n), tw(n)))
zr = S68.limit_room; S68.limit_room = lambda bot: (None, ""); n, cl, msgs, clock, I = ts(cfgk=NEW); TT(n, cl, clock, 105, 64100.0, I=I); S68.limit_room = zr
check("I2c limits not readable: as before (the guard decides)", len(tls(n)) == 1, tls(n))
n, cl, msgs, clock, I = ts(cfgk=NEW); q = n.S.get("qcap") or {}; lims(max_sold_night_btc=round(float(q.get("sold", 0)), 3)); TT(n, cl, clock, 105, 64100.0, I=I); TT(n, cl, clock, 110, 64100.0, I=I)
check("I3 no room at all: no trend leg, told once", tls(n) == [] and n.S["tleg"]["CE"].get("done") and sum("leave no room" in m for m in msgs) == 1, tls(n))
if keep is None: os.remove(L0)
else: open(L0, "w").write(keep)
S68.candles, S68.open_loss, S68.hedge_ask = zc, zl, zh
import types, time as _t
calls = []
fake = types.ModuleType("delta_api")
def _pub(path, params=None):
    calls.append(dict(params)); assert len(calls) < 50, "endless loop"
    return {"result": [dict(time=x, high=1.0, low=1.0) for x in range(int(params["start"]) // 60 * 60, int(params["end"]), 60)][::-1]}
fake.public = _pub; zmod = sys.modules.get("delta_api"); sys.modules["delta_api"] = fake
tn = _t.time(); c1 = S68.candles(tn - 7200.25, tn); n1 = len(calls); calls.clear(); c2 = S68.candles(tn - 18 * 3600.5, tn + 0.75); n2 = len(calls); calls.clear(); c3 = S68.candles(tn, tn - 5); n3 = len(calls)
if zmod is not None: sys.modules["delta_api"] = zmod
else: sys.modules.pop("delta_api", None)
check("H0 the real price reader ENDS with times that are not whole seconds: 2 hours = 1 request, 18 hours = 2 requests, nothing to read = 0", (n1, n2, n3) == (1, 2, 0) and 119 <= len(c1) <= 122 and 1079 <= len(c2) <= 1082 and c1 == sorted(c1, key=lambda x: x["time"]), (n1, n2, n3, len(c1), len(c2)))
ok_, txt_ = S68.slowed(tn, tn - 7200.3, True, 30) if False else (True, "")
import inspect; csrc = inspect.getsource(S68.candles)
check("H1 the price request is read-only (GET candles), no order call in it", "history/candles" in csrc and "public(" in csrc and "_p(" not in csrc and "order" not in csrc)
bad = sum(1 for r in RES if not (r[1] if isinstance(r, (tuple, list)) else r))
print("S70 SELFTEST: %d checks, %d failed" % (len(RES), bad))
sys.exit(1 if bad else 0)
