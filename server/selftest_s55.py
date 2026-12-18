"""Self-test for stage 55 (second half independent of the first half). Uses the fake exchange of selftest_v7.py. No network, no orders."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "selftest_v7.py")).read().split("# ---------------- T0:")[0]
exec(compile(src, os.path.join(HERE, "selftest_v7.py"), "exec"))
import s55 as S55
ON = dict(delink=True, last_hm=240, trigger=0.02)


def ind2(**k):
    d = ind(**k); d["hv365"] = 0.3; return d          # the opposite leg is sold too


def st(base=0.05, I=None, **k):
    """the 23:30 sale done, switch on"""
    n, cl, msgs, clock = setup(base=base, v7=dict(ON, **k.pop("v7", {})), **k)
    tick(n, cl, clock, 2330, I=I)
    return n, cl, msgs, clock


def shut(n, clock, cl, side=None, wings_too=True, kinds=None):
    """square off the sold legs (of one side) and their far options"""
    for d in ("S", "B"):
        for l in list(n.open_legs()):
            if l["dir"] == d and (side is None or l["side"] == side) and (d == "S" or wings_too):
                n._close(clock[0], cl.spot, l, None, "JUICE")


def q(side="PE"):
    return round(sum(s for sym, sd, s, _ in cl.placed if sd == "sell" and sym[0] == ("P" if side == "PE" else "C") and s) * 0.001, 3)


def has(t):
    return any(t in m for m in msgs)


V = lambda: n.S.get("v7") or {}
# 1 first half still open: same as before
n, cl, msgs, clock = st(); tick(n, cl, clock, 100); tick(n, cl, clock, 229); a = tot(n); tick(n, cl, clock, 230)
check("A1 first half open: nothing till 02:30, rest at 02:30", a == 0.075 and tot(n) == 0.15, (a, tot(n)))
n, cl, msgs, clock = st(); tick(n, cl, clock, 100, 60000 * 0.979)
check("A2 first half open: 1/4 of the rest at a 2% adverse move", tot(n) == 0.093, tot(n))
# 2 the whole first half squared off, book flat
n, cl, msgs, clock = st(); tick(n, cl, clock, 30); shut(n, clock, cl)
flat = not n.open_legs()
tick(n, cl, clock, 31); tick(n, cl, clock, 100)
check("B1 first half closed, book flat: night kept open, nothing sold early, told once", flat and not n.S.get("finished") and q() == 0.075 and sum("second half stays on" in m for m in msgs) == 1 and not has("finished:"), q())
check("B1b the main loop stays awake", S55.unfinished(n, NV7.v7cfg()))
tick(n, cl, clock, 110, 60000 * 0.981); x = q()
tick(n, cl, clock, 120, 60000 * 0.979); y = q()
check("B2 flat: nothing at -1.9%, 1/4 at -2.1%", x == 0.075 and y == 0.093, (x, y))
check("B3 the new part has its own protection", wings(n) and abs(sum(w["qty"] for w in n.open_legs() if w.get("kind") == "wing") - 0.018) < 1e-9)
check("B4 the resting 90% buy-back order is placed for the new part", all(l.get("tp_oid") for l in n.open_legs() if l["dir"] == "S"))
tick(n, cl, clock, 229); z = q(); tick(n, cl, clock, 230)
check("B5 whole rest pushed at 02:30: total = night quantity", z == 0.093 and q() == 0.15, (z, q()))
tick(n, cl, clock, 232); tick(n, cl, clock, 300, cl.spot * 0.97)
check("B6 never above the night quantity", q() == 0.15, q())
shut(n, clock, cl); tick(n, cl, clock, 400)
check("B7 after everything closes the night is booked once, with all parts", n.S.get("finished") == "2026-12-02" and sum("night 2026-12-02 finished" in m for m in msgs) == 1 and n.S["last_night"]["legs"] >= 6 and not S55.unfinished(n, NV7.v7cfg()), n.S.get("last_night"))
# 3 flat, no move: rest at 02:30
n, cl, msgs, clock = st(); tick(n, cl, clock, 30); shut(n, clock, cl); tick(n, cl, clock, 230)
check("B8 flat and no 2% move: the whole second half (0.075) at 02:30", q() == 0.15 and tot(n) == 0.15, q())
# 4 closed while the 23:30-23:58 window is on
n, cl, msgs, clock = st(); shut(n, clock, cl); tick(n, cl, clock, 2345); tick(n, cl, clock, 2355); a = q(); tick(n, cl, clock, 230)
check("B9 closed inside the 23:30 window: no re-entry, second half still at 02:30", a == 0.075 and q() == 0.15, (a, q()))
# 5 only partly squared off
n, cl, msgs, clock = st()
l = [l for l in n.open_legs() if l["dir"] == "S"][0]; n._cut_leg(clock[0], cl.spot, l, 30)
tick(n, cl, clock, 230)
check("C1 first half partly squared off: second half goes on", q() == 0.15, q())
# 6 trend side closed, opposite leg still open
import oppfirst as OF
n, cl, msgs, clock = st(I=ind2()); ce = [l for l in n.open_legs() if l["dir"] == "S" and l["side"] == "CE"]
shut(n, clock, cl, "PE"); tick(n, cl, clock, 100, I=ind2()); tick(n, cl, clock, 230, I=ind2())
check("C2 sold side closed, opposite leg open: second half goes on", ce and q() == 0.15, (len(ce), q()))
n, cl, msgs, clock = st(I=ind2()); shut(n, clock, cl); tick(n, cl, clock, 10, I=ind2()); c0 = q("CE"); tick(n, cl, clock, 120, I=ind2()); tick(n, cl, clock, 230, I=ind2()); tick(n, cl, clock, 235, I=ind2())
check("C3 both legs closed: second half goes on, opposite leg is not sold again", q() == 0.15 and q("CE") == c0, (q(), c0, q("CE")))
# 7 no first half -> no second half
n, cl, msgs, clock = setup(v7=ON); cl.thin = True; tick(n, cl, clock, 2330); tick(n, cl, clock, 2358); cl.thin = False
for hm in (2359, 30, 230, 235): tick(n, cl, clock, hm, 60000 * 0.97)
check("D1 first half not qualified (premium under the floor): no second half", q() == 0 and not cl.placed, cl.placed)
n, cl, msgs, clock = setup(v7=ON); _pl = cl.place
def nofill(sym, side, size, price, reduce_only=False, cid=None):
    o = dict(id=cl.nid, state="cancelled", size=size, unfilled=size, filled=0, avg=0.0, fee=0.0, reason=""); cl.ords[cl.nid] = o; cl.nid += 1; return dict(o)
cl.place = nofill; tick(n, cl, clock, 2330); cl.place = _pl; d = dict(V())
for hm in (2350, 30, 230, 235): tick(n, cl, clock, hm, 60000 * 0.97)
check("D2 first half ordered but not filled: no second half", q() == 0 and d.get("dead") is True, d.get("why"))
n, cl, msgs, clock = setup(v7=ON); _p2 = cl.place
cl.place = lambda sym, *a, **k: (nofill if sym[0] == "P" else _p2)(sym, *a, **k)
tick(n, cl, clock, 2330, I=ind2()); tick(n, cl, clock, 2345, I=ind2()); cl.place = _p2; ce = q("CE"); V().update(dead=False, why="")
tick(n, cl, clock, 230, I=ind2()); check("D3 only the opposite leg was sold: sold 0 on the split side = no second half", ce > 0 and q() == 0 and "never sold" in V().get("why", ""), (ce, V().get("why")))
n, cl, msgs, clock = st(I=ind(moved=False)); shut(n, clock, cl); tick(n, cl, clock, 100, I=ind(moved=False))
check("D4 normal (not moved) night: no split, night closes at once as before", n.S.get("finished") == "2026-12-02" and q() == 0.05, q())
# 8 02:40 is the end
n, cl, msgs, clock = st(); tick(n, cl, clock, 30); shut(n, clock, cl); cl.thin = True
tick(n, cl, clock, 230); tick(n, cl, clock, 239); a = q(); cl.thin = False; tick(n, cl, clock, 240); tick(n, cl, clock, 300, 58000)
check("E1 flat, no premium at 02:30-02:39: dropped at 02:40, nothing later, night booked", a == 0.075 and q() == 0.075 and has("dropped for tonight") and n.S.get("finished") == "2026-12-02", V().get("why"))
n, cl, msgs, clock = st(); cl.thin = True; tick(n, cl, clock, 230); cl.thin = False; tick(n, cl, clock, 236)
check("E2 no premium at 02:30 but back at 02:36: sold", q() == 0.15, q())
n, cl, msgs, clock = st(); cl.no_hedge = False; cl.thin = True; tick(n, cl, clock, 230); cl.thin = False; tick(n, cl, clock, 245); tick(n, cl, clock, 500, 58000)
check("E3 first half open: dropped at 02:40, no sale till 06:00 any more", q() == 0.075 and V().get("dead"), V().get("why"))
n, cl, msgs, clock = setup(v7=ON); cl.no_hedge = True; tick(n, cl, clock, 2330); tick(n, cl, clock, 230)
check("E4 open first half without protection: second half still waits (strict rule kept)", q() == 0.075 and has("waits"), q())
# 9 stops that stay
n, cl, msgs, clock = st(); n.S["legs"][0]["kind"] = "main"; n.S["legs"].append(dict(n.S["legs"][0], id=999, kind="ins", dir="B", closed=True)); shut(n, clock, cl); tick(n, cl, clock, 230)
check("F1 crash guard was bought: no second half", q() == 0.075 and "crash guard" in V().get("why", ""), V().get("why"))
n, cl, msgs, clock = st(); n.S["cut_night"] = n.S["night"]; shut(n, clock, cl); tick(n, cl, clock, 230)
check("F2 /cut: no second half", q() == 0.075 and "/cut" in V().get("why", ""), V().get("why"))
n, cl, msgs, clock = st(); tick(n, cl, clock, 30); n.squareoff(clock[0], cl.spot, cl.chain()); tick(n, cl, clock, 230)
check("F3 /exit or /killv7: everything closed, night booked, no second half even after /resume", not n.open_legs() and q() == 0.075 and n.S.get("finished") == "2026-12-02", V().get("why"))
n, cl, msgs, clock = st(); tick(n, cl, clock, 30); shut(n, clock, cl); tick(n, cl, clock, 31); n.squareoff(clock[0], cl.spot, cl.chain()); tick(n, cl, clock, 230)
check("F4 /exit while flat and waiting: no second half", q() == 0.075 and n.S.get("finished") == "2026-12-02")
n, cl, msgs, clock = st(); shut(n, clock, cl); n.S["brake_block_until"] = EXP; tick(n, cl, clock, 30); tick(n, cl, clock, 230)
check("F5 5% loss brake: no second half, night booked", q() == 0.075 and n.S.get("finished") == "2026-12-02")
n, cl, msgs, clock = st(); shut(n, clock, cl)
for hm in (30, 230, 239, 240): tick(n, cl, clock, hm, stopped=True)
check("F6 paused from before 02:30: no second half, night booked at 02:40", q() == 0.075 and n.S.get("finished") == "2026-12-02")
LV.put_cfg(caution=1) if False else None
n, cl, msgs, clock = st(); LV.put_cfg(caution=1); tick(n, cl, clock, 30); shut(n, clock, cl); tick(n, cl, clock, 230)
check("F7 /caution night and first half bought back: no second half", q() == 0.075 and "caution" in V().get("why", ""), V().get("why"))
n, cl, msgs, clock = st(cap=0.10); shut(n, clock, cl); tick(n, cl, clock, 230)
check("F8 night sold-total limit still holds", q() <= 0.1 + 1e-9, q())
# 10 restart while flat
n, cl, msgs, clock = st(); tick(n, cl, clock, 30); shut(n, clock, cl); n.save()
n = LV.LiveNight(cl, 0.05, lambda s, b="": msgs.append(s + " | " + b), lambda *a: None, sleep=lambda s: None, now_fn=lambda: clock[0])
tick(n, cl, clock, 230); check("G1 restart while flat: second half still sold", q() == 0.15, q())
check("G2 bot record = exchange positions", not guard.reconcile(cl.positions(), guard.expected_positions([n])) and not n.S.get("halt"))
# 11 switch off = stage 54
n, cl, msgs, clock = st(v7=dict(delink=False)); tick(n, cl, clock, 30); shut(n, clock, cl); tick(n, cl, clock, 31); a = n.S.get("finished"); tick(n, cl, clock, 230)
check("H1 switch off: night closes when flat, no second half (old behaviour)", a == "2026-12-02" and q() == 0.075)
n, cl, msgs, clock = st(v7=dict(delink=False), I=ind2()); shut(n, clock, cl, "PE"); tick(n, cl, clock, 230, I=ind2())
check("H2 switch off: side bought back stops the split (old behaviour)", q() == 0.075 and "already bought back" in V().get("why", ""), V().get("why"))
n, cl, msgs, clock = st(v7=dict(delink=False)); cl.thin = True; tick(n, cl, clock, 230); cl.thin = False; tick(n, cl, clock, 300)
check("H3 switch off: late try after 02:40 as before", q() == 0.15, q())
# 12 call side
n, cl, msgs, clock = st(I=ind(up=False)); tick(n, cl, clock, 30, I=ind(up=False)); shut(n, clock, cl); tick(n, cl, clock, 100, 60000 * 1.021, I=ind(up=False)); a = q("CE"); tick(n, cl, clock, 230, I=ind(up=False))
check("I1 call side: 1/4 at +2%, rest at 02:30", a == 0.093 and q("CE") == 0.15, (a, q("CE")))
# 13 the real main() loop with a fake clock: first half closed at 00:30, nothing open, second half must still come at 02:30
class _End(BaseException): pass
def mainrun(stop_state=None, kill=False):
    global n, cl, msgs, clock
    n, cl, msgs, clock = st(); T = [dt.datetime(2026, 12, 3, 0, 29, 0, tzinfo=IST).timestamp()]; shut(n, clock, cl); n.save()
    class FT:
        def __getattr__(s, k): return getattr(time, k)
        def time(s): return T[0]
        def sleep(s, x):
            T[0] += max(x, 5)
            if T[0] > dt.datetime(2026, 12, 3, 2, 45, tzinfo=IST).timestamp(): raise _End()
    class Feed:
        def spot(s): return cl.spot
        def chain(s, e): return cl.chain() if abs(e - EXP) < 1 else []
        def candles(s, t): return None
        def rsi4h(s, t): return 50.0
    # every outside module is a FAKE here: no Telegram, no e-mail, no Delta
    import types
    class NF:
        def send(s, a, b="", **k): msgs.append(a + " | " + b)
    fk = {"bot": types.SimpleNamespace(MODE="", Notifier=NF), "nightbot": types.SimpleNamespace(Feed=Feed), "dotenv": types.SimpleNamespace(load_dotenv=lambda *a: None),
          "liveorders": types.SimpleNamespace(Paper=lambda: cl, Live=None),
          "control": types.SimpleNamespace(get=lambda *a, **k: {"state": stop_state or "running"}, set_state=lambda *a, **k: None)}
    sm = {k: sys.modules.get(k) for k in fk}; sys.modules.update(fk)
    sv = {k: getattr(LV, k) for k in ("time", "LiveNight", "indicators")}; svt, av = NV7.time, sys.argv
    LV.time = NV7.time = FT(); LV.indicators = lambda *a: ind(); LV.LiveNight = lambda *a, **k: n; sys.argv = ["nightlive.py"]
    jw("night_live_cfg.json", dict(json.load(open(os.path.join(TMP, "state", "night_live_cfg.json"))), client="paper"))
    if kill: open(LV.KILLF, "w").write("x")
    try:
        LV.main()
    except _End:
        pass
    finally:
        for k, v in sv.items(): setattr(LV, k, v)
        NV7.time, sys.argv = svt, av
        for k, v in sm.items():
            if v is None: sys.modules.pop(k, None)
            else: sys.modules[k] = v
mainrun(); t2 = [l["t"] for l in n.S["legs"] if l["dir"] == "S"][-1:]
check("J2 real main loop: awake while flat, whole second half sold at 02:30", q() == 0.15 and t2 and "02:30" in str(t2[0]), (q(), t2))
mainrun(stop_state="stopped"); check("J3 real main loop, stopped: no second half, night booked", q() == 0.075 and n.S.get("finished") == "2026-12-02", q())
mainrun(kill=True); check("J4 real main loop, /killv7 while flat: no second half, night booked", q() == 0.075 and n.S.get("finished") == "2026-12-02", q())
s = open(os.path.join(HERE, "nightlive.py")).read()
check("J1 main loop, /killv7 and /exit know the waiting night", s.count("S55.unfinished(n, NV7.v7cfg())") == 3)
bad = [r for r in RES if not r[1]]
print("\n%d tests, %d failed" % (len(RES), len(bad)))
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(1 if bad else 0)
