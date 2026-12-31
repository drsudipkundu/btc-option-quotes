"""Self-test for stage 68 (trend leg at the touch, half size). Harness of stage 67.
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
n, cl, msgs, clock, I = ts(); TT(n, cl, clock, 100, 63900.0, I=I); a = tls(n); m0 = tot(n, "CE") if False else None
check("A1 BTC below the sold strike: no trend leg", a == [] and not (n.S.get("tleg") or {}).get("CE", {}).get("arm"))
q0 = sum(int(round(l["qty"] * 1000)) for l in n.open_legs() if l["dir"] == "S" and l["side"] == "CE" and l.get("kind") in ("main", "extra")); far0 = max(x[0] for x in sold(n, "CE")); V0 = n.S["v7"]["sold"]
TT(n, cl, clock, 105, 64100.0, I=I); b = tls(n)
check("A2 BTC at the sold strike: ONE trend leg, half size, fully hedged at once", len(b) == 1 and abs(b[0][1] - (q0 // 2) / 1000.0) < 1e-9 and tw(n) and abs(tw(n)[0][1] - b[0][1]) < 1e-9, (q0, b, tw(n)))
check("A3 strike farther than everything sold, about 1.5 x the expected move away, not one of our hedge strikes", b[0][0] > far0 and b[0][0] not in mw(n) and b[0][0] >= 64100.0 * math.exp(1.5 * 0.45 * math.sqrt((n.S["exp"] - clock[0].timestamp()) / 31536000.0)) - 1e-6, (b, far0, mw(n)))
check("A4 the split counter of the main leg is not touched", n.S["v7"]["sold"] == V0, (V0, n.S["v7"]["sold"]))
TT(n, cl, clock, 115, 64300.0, I=I); TT(n, cl, clock, 200, 64600.0, I=I); check("A5 once a night per side", tls(n) == b, tls(n))
m1 = sum(q for k, q in sold(n, "CE")) - sum(q for k, q in tls(n)); TT(n, cl, clock, 230, 64600.0, I=I); TT(n, cl, clock, 233, 64600.0, I=I); m2 = sum(q for k, q in sold(n, "CE")) - sum(q for k, q in tls(n))
check("A6 the second half of the main leg still comes at 02:30, night quantity kept", abs(m2 - 0.1) < 1e-9 and not bare(n), (m1, m2))
n, cl, msgs, clock, I = ts(on=False); TT(n, cl, clock, 105, 64100.0, I=I); check("B1 switch off: nothing", tls(n) == [])
n, cl, msgs, clock, I = ts(); os.remove(os.path.join(TMP, "state", "night_tleg.json")); TT(n, cl, clock, 105, 64100.0, I=I); check("B2 no switch file: nothing", tls(n) == [])
z54 = s54.proc; n, cl, msgs, clock, I = ts(); s54.proc = lambda: "nightv6.py"; TT(n, cl, clock, 105, 64100.0, I=I); s54.proc = z54; check("B3 paper copies never sell it", tls(n) == [])
zd = OF._hedge_depth; n, cl, msgs, clock, I = ts(); far0 = max(x[0] for x in sold(n, "CE")); OF._hedge_depth = lambda b, sp, leg, m: 0 if leg["strike"] > far0 + 1000 else zd(b, sp, leg, m)
TT(n, cl, clock, 105, 64100.0, I=I); a = tls(n); TT(n, cl, clock, 110, 64100.0, I=I); k = sum("trend leg not sold yet" in m for m in msgs); OF._hedge_depth = zd; TT(n, cl, clock, 115, 63800.0, I=I); b = tls(n); TT(n, cl, clock, 120, 64100.0, I=I)
check("C1 no hedge on offer: not sold, told once; BTC back below: still not; BTC there again with a hedge: sold", a == [] and k == 1 and b == [] and len(tls(n)) == 1 and tw(n), (a, k, b, tls(n)))
n, cl, msgs, clock, I = ts(); far0 = max(x[0] for x in sold(n, "CE")); zr = S67.room; S67.room = lambda b, sp, o, kind, m, bid: min(m, 10) if kind == "tleg" else zr(b, sp, o, kind, m, bid)
OF._hedge_depth = lambda b, sp, leg, m: min(m, 10) if leg.get("kind") == "tleg" else zd(b, sp, leg, m); TT(n, cl, clock, 105, 64100.0, I=I); S67.room = zr; OF._hedge_depth = zd; TT(n, cl, clock, 110, 64100.0, I=I)
check("C2 hedge on offer for 10 contracts only: 10 sold and hedged, no more later", [q for k, q in tls(n)] == [0.01] and tw(n)[0][1] == 0.01, (tls(n), tw(n)))
for nm in ("paused", "halt", "loss brake", "/cut", "emergency protection", "main leg bought back", "earlier sale not hedged", "size limit"):
    n, cl, msgs, clock, I = ts(); zc = None
    if nm == "halt": n.S["halt"] = "test"
    if nm == "loss brake": n.S["brake_block_until"] = clock[0].timestamp() + 86400
    if nm == "/cut": n.S["cut_night"] = n.S["night"]
    if nm == "emergency protection": n.S["legs"].append(dict(id=900, set="ins", kind="ins", side="CE", sym="C-BTC-70000-031226", strike=70000.0, qty=0.05, dir="B", entry=1.0, t=clock[0].isoformat(), closed=False, exit=None, fee=0))
    if nm == "main leg bought back":
        for l in n.S["legs"]:
            if l["dir"] == "S" and l["side"] == "CE": l["closed"] = True
    if nm == "earlier sale not hedged":
        zc = LV.LiveNight._wing_retry; LV.LiveNight._wing_retry = lambda *a: False
        for l in n.S["legs"]:
            if l.get("kind") == "wing" and l["side"] == "CE": l["closed"] = True
    if nm == "size limit":
        import guard as G_; zg = G_.check_order
        def _g(sym, side, q, ro, pos, lim=None):
            if side == "sell" and not ro: raise G_.LimitBreach("test")
            return True
        G_.check_order = _g
    try: TT(n, cl, clock, 105, 64100.0, I=I, stopped=(nm == "paused"))
    finally:
        if zc: LV.LiveNight._wing_retry = zc
        if nm == "size limit": G_.check_order = zg
    check("D %s: no trend leg" % nm, tls(n) == [], tls(n))
n, cl, msgs, clock, I = ts(cfgk=dict(min_left_s=72000)); TT(n, cl, clock, 105, 64100.0, I=I); check("E1 too little time left (limit set to 20 h for the test): nothing", tls(n) == [], tls(n))
n, cl, msgs, clock, I = ts(up=True); p0 = [x for x in sold(n)]; TT(n, cl, clock, 105, min(k for k, q in p0) - 100.0 if False else max(k for k, q in p0) - 100.0, I=I); b = [(l["strike"], l["qty"], l["side"]) for l in n.S["legs"] if l.get("set") == "tleg"]
check("F1 put side: same, strike below everything sold", len(b) == 1 and b[0][2] == "PE" and b[0][0] < min(k for k, q in p0), (p0, b))
n, cl, msgs, clock, I = ts(); TT(n, cl, clock, 105, 64100.0, I=I); b = tls(n); n.save(); n = LV.LiveNight(cl, 0.05, lambda s, b="": None, lambda *a: None, sleep=lambda s: None, now_fn=lambda: clock[0]); TT(n, cl, clock, 115, 64200.0, I=I)
check("G1 bot restarted after the sale: not sold again", tls(n) == b and len(b) == 1, tls(n))
n, cl, msgs, clock, I = ts(hv365=0.3); TT(n, cl, clock, 105, 64100.0, I=I); o = [l for l in n.S["legs"] if l.get("set") == "extra" and l["dir"] == "S"]
check("G2 with the opposite put open: call trend leg sold, put side untouched", len(tls(n)) == 1 and len(o) == 1 and not [l for l in n.S["legs"] if l.get("set") == "tleg" and l["side"] == "PE"], tls(n))
n, cl, msgs, clock, I = ts(cfgk=dict(f=1.0, k=2.0)); TT(n, cl, clock, 105, 64100.0, I=I); q0 = sum(int(round(l["qty"] * 1000)) for l in n.open_legs() if l["dir"] == "S" and l["side"] == "CE" and l.get("kind") in ("main", "extra"))
check("H1 settings are read from the switch file (full size, 2 x move)", len(tls(n)) == 1 and abs(tls(n)[0][1] * 1000 - q0) < 1e-6 and tls(n)[0][0] >= 64100.0 * math.exp(2.0 * 0.45 * math.sqrt((n.S["exp"] - clock[0].timestamp()) / 31536000.0)) - 1e-6, (q0, tls(n)))
bad = sum(1 for r in RES if not (r[1] if isinstance(r, (tuple, list)) else r))
print("S68 SELFTEST: %d checks, %d failed" % (len(RES), bad))
sys.exit(1 if bad else 0)
