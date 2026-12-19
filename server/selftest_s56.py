"""Self-test for stage 56 (no trend put without protection on offer). Uses the fake exchange of selftest_v7.py. No network, no orders."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "selftest_v7.py")).read().split("# ---------------- T0:")[0]
exec(compile(src, os.path.join(HERE, "selftest_v7.py"), "exec"))
import s54, s55 as S55, s56 as S56
s54.proc = lambda: "nightlive.py"
ON = dict(delink=True, last_hm=240, trigger=0.02)


def dear(cl, typ="PE"):
    """make every far option of this type too dear (ask = 90 % of the bid of the strike 1 % nearer)"""
    real = Fake.chain

    def ch():
        out = real(cl)
        if getattr(cl, "dear_on", True):
            for o in out:
                if o["typ"] == typ and abs(o["strike"] / cl.spot - 1) > 0.03:
                    o["ask"] = round(max(o["ask"], o["bid"] * 8 + 100), 1)
        return out
    cl.chain = ch


def st(on=True, d="PE", up=True, hv365=0.9, moved=True, go=True, **k):
    n, cl, msgs, clock = setup(base=0.05, v7=dict(ON), **k)
    jw("night_moved_mult.json", dict(on=True, mult=2)); jw("night_putgap.json", dict(on=on, until_hm=230, retry_s=60))
    I = ind(moved=moved, up=up); I["hv365"] = hv365
    if d:
        dear(cl, d)
    if go:
        T(n, cl, clock, 2330, I=I)
    return n, cl, msgs, clock, I


def T(n, cl, clock, hm, spot=None, I=None, stopped=False):
    if n.S.get("pg"):
        n.S["pg"]["next"] = 0
    tick(n, cl, clock, hm, spot, I, stopped)


has = lambda t: any(t in m for m in msgs)
cov = lambda n: all(sum(w["qty"] for w in n.S["legs"] if w.get("kind") == "wing" and w.get("cover") == l["id"]) >= l["qty"] - 1e-9 for l in n.S["legs"] if l["dir"] == "S" and l.get("kind") in ("main", "quiet", "extra"))

n, cl, msgs, clock, I = st(d=None)
n2, cl2, m2, c2, I2 = st(on=False, d=None); msgs = msgs
check("A1 protection on offer: same sale as before, at 23:30", sold(n) == sold(n2) and tot(n) == 0.05 and cov(n) and not n.S.get("pg"), (sold(n), sold(n2)))
n, cl, msgs, clock, I = st(on=False)
check("A2 switch off: old behaviour (put sold without protection)", tot(n) == 0.05 and not wings(n), (sold(n), wings(n)))
n, cl, msgs, clock, I = st()
check("B1 protection too dear: no put sold, told once, reason kept for the report", tot(n) == 0 and has("PUT NOT SOLD YET") and "no protection" in str(n.S.get("nosale")), n.S.get("nosale"))
for hm in (2331, 2340, 2358, 2359, 5, 100):
    T(n, cl, clock, hm, I=I)
check("B2 still nothing at 01:00, loop awake, one message only", tot(n) == 0 and S56.awake(n, clock[0]) and sum("PUT NOT SOLD YET" in m for m in msgs) == 1, n.S["pg"]["tries"])
cl.dear_on = False; T(n, cl, clock, 105, 59000.0, I=I)
check("B3 protection appears at 01:05: first half sold, protected, from the then-price", tot(n) == 0.05 and cov(n) and n.S["v7"]["last_spot"] == 59000.0, (sold(n), wings(n)))
T(n, cl, clock, 106, I=I); T(n, cl, clock, 229, I=I); a = tot(n); T(n, cl, clock, 230, I=I)
check("B4 then the second half goes on as normal at 02:30", a == 0.05 and tot(n) == 0.1 and cov(n), (a, tot(n)))
T(n, cl, clock, 233, I=I)
check("B5 never above the night quantity", tot(n) == 0.1)
n, cl, msgs, clock, I = st()
T(n, cl, clock, 229, I=I); w = S56.awake(n, clock[0]); T(n, cl, clock, 230, I=I); cl.dear_on = False; T(n, cl, clock, 231, I=I); T(n, cl, clock, 300, I=I)
check("C1 no protection till 02:30: nothing sold, told once, loop may sleep", tot(n) == 0 and w and not S56.awake(n, clock[0]) and sum("trend put not sold tonight" in m for m in msgs) == 1)
n, cl, msgs, clock, I = st(hv365=0.3)
ce = tot(n, "CE")
check("D1 opposite call still sold with its protection while the put waits", ce == 0.05 and cov(n), (sold(n, "CE")))
for d in ("S", "B"):
    for l in list(n.open_legs()):
        if l["dir"] == d: n._close(clock[0], cl.spot, l, None, "JUICE")
T(n, cl, clock, 20, I=I)
check("D2 opposite leg closed early: the night stays open for the put", not n.S.get("finished") and S56.awake(n, clock[0]))
cl.dear_on = False; T(n, cl, clock, 30, I=I); x = tot(n)
check("D3 put sold later in the same night", x == 0.05 and cov(n) and tot(n, "CE") == ce, (x, tot(n, "CE")))
n, cl, msgs, clock, I = st(hv365=0.3)
for d in ("S", "B"):
    for l in list(n.open_legs()):
        if l["dir"] == d: n._close(clock[0], cl.spot, l, None, "JUICE")
for hm in (229, 230, 231): T(n, cl, clock, hm, I=I)
check("D4 no put by 02:30 and everything closed: the night is booked once", sum("night 2026-12-02 finished" in m for m in msgs) == 1 and not S56.awake(n, clock[0]))
for nm, f in (("stopped / paused", "stopped"), ("loss brake", "brake"), ("halt", "halt")):
    n, cl, msgs, clock, I = st(); cl.dear_on = False
    if f == "brake": n.S["brake_block_until"] = clock[0].timestamp() + 86400
    if f == "halt": n.S["halt"] = "test"
    T(n, cl, clock, 10, I=I, stopped=(f == "stopped"))
    check("E %s: no late put" % nm, tot(n) == 0)
n, cl, msgs, clock, I = st(); n.squareoff(clock[0], cl.spot, cl.chain()); cl.dear_on = False; T(n, cl, clock, 10, I=I)
check("E /exit or /killv7 ends the tries", tot(n) == 0 and not S56.awake(n, clock[0]))
n, cl, msgs, clock, I = st(); n.S["cut_night"] = n.S["night"]; cl.dear_on = False; T(n, cl, clock, 10, I=I)
check("E /cut ends the tries", tot(n) == 0)
# restart while waiting
n, cl, msgs, clock, I = st(); n.save(); m9 = []
n = LV.LiveNight(cl, 0.05, lambda s, b="": m9.append(s), lambda *a: None, sleep=lambda s: None, now_fn=lambda: clock[0]); cl.dear_on = False; T(n, cl, clock, 15, I=I)
check("F1 bot restarted while waiting: goes on and sells once", tot(n) == 0.05 and cov(n), sold(n))
# later parts
n, cl, msgs, clock, I = st(d=None); dear(cl); T(n, cl, clock, 10, 60000 * 0.979, I=I)
check("G1 later part: no protection on offer -> not sold", tot(n) == 0.05, tot(n))
T(n, cl, clock, 231, I=I); a = tot(n); cl.dear_on = False; T(n, cl, clock, 235, I=I)
check("G2 leftover waits, then sold at 02:35 when protection is there", a == 0.05 and tot(n) == 0.1 and cov(n), (a, tot(n)))
n, cl, msgs, clock, I = st(d=None); dear(cl); T(n, cl, clock, 231, I=I); T(n, cl, clock, 240, I=I); cl.dear_on = False; T(n, cl, clock, 245, I=I)
check("G3 no protection till 02:40: second half dropped", tot(n) == 0.05 and n.S["v7"]["dead"])
# call night unchanged
n, cl, msgs, clock, I = st(d="CE", up=False); a = sold(n, "CE"); n2, cl2, _, c2, I2 = st(on=False, d="CE", up=False)
check("H1 call side unchanged by the switch", a == sold(n2, "CE") and not n.S.get("pg"), a)
# quiet / not moved put night: whole quantity is checked
n, cl, msgs, clock, I = st(moved=False)
check("I1 calm night: same check, nothing sold", tot(n) == 0 and n.S.get("pg"), n.S.get("nosale"))
cl.dear_on = False; T(n, cl, clock, 2345, I=I); check("I2 calm night: sold in one go when protection appears", tot(n) == 0.05 and cov(n), sold(n))
# too few contracts on offer
n, cl, msgs, clock, I = st(d=None, go=False); r = cl._http
cl._http = lambda m, p, params=None: (lambda z: {"result": {"buy": z["result"]["buy"], "sell": [dict(x, size=2) for x in z["result"]["sell"]]}})(r(m, p, params))
T(n, cl, clock, 2330, I=I); check("J1 only a few contracts of protection on offer: not sold", tot(n) == 0, n.S.get("nosale"))
import oppfirst as OF
n, cl, msgs, clock, I = st(d=None, go=False); z = OF._hedge_depth; OF._hedge_depth = lambda *a: 1 / 0
T(n, cl, clock, 2330, I=I); OF._hedge_depth = z; check("J2 the check itself fails: not sold (safe side)", tot(n) == 0 and "check failed" in str(n.S.get("nosale")))
s54.proc = lambda: "nightv6.py"; n, cl, msgs, clock, I = st(); check("K1 paper copies keep the old rule", tot(n) > 0)
bad = [r for r in RES if not r[1]]
print("S56 SELFTEST: %d checks, %d failed" % (len(RES), len(bad)))
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(1 if bad else 0)
