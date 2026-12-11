"""STAGE 39 MIX protection self-test (10-Dec-2026). REAL LiveNight class (_wing_cands wrapper + _wing_cands_raw), throw-away folder.
Chain: calls every 200 above BTC 50,000, asks falling with distance. Cases:
 1 switch off -> old 4 % order
 2 cheap close protection: 1.5 % candidate ask <= 25 % of the sale price -> 1.5 %
 3 nothing close enough is cheap -> first passing step (3 %)
 4 nothing passes at all -> normal 4 %
 5 moved night (HV14 0.40): budget would pick 3 % -> capped at 2.5 %
 6 touch strangle / third leg ask their own distance (3 %) -> untouched
 7 a protection leg / insurance leg -> untouched
 8 distance stored on the leg: a retry copy (other asks now) keeps the same distance
 9 broken switch file -> normal distance, no crash
10 puts mirror calls"""
import os, sys, json, tempfile
CODE = os.path.dirname(os.path.abspath(__file__))
tmp = tempfile.mkdtemp(); os.makedirs(tmp + "/state"); os.makedirs(tmp + "/logs")
os.environ["BOT_HOME"] = tmp
sys.path.insert(0, CODE)
import nightlive as LV, wingmix as WM
assert WM.HOME == tmp, "test must not touch the real folders"
SPOT, EXP = 50000.0, 1796900000
ok = 0


def chain(asks_c, asks_p=None):
    ch = []
    for k, a in asks_c.items():
        ch.append(dict(typ="CE", strike=k, exp=EXP, ask=a, bid=max(0.0, a - 1), sym="C-BTC-%d" % k, oi=0))
    for k, a in (asks_p or {}).items():
        ch.append(dict(typ="PE", strike=k, exp=EXP, ask=a, bid=max(0.0, a - 1), sym="P-BTC-%d" % k, oi=0))
    return ch


def bot(ch, hv14=0.20):
    b = object.__new__(LV.LiveNight)
    b.S = dict(exp=EXP, full=[], legs=[], hv14_night=hv14)
    b.ch = ch; b.cfg = dict(wing=0.04, further=4)
    b.msgs = []; b.log = lambda m, *a: b.msgs.append(m)
    return b


def setsw(**k):
    c = dict(on=True, budget=0.25, moved_cap=0.025); c.update(k)
    json.dump(c, open(tmp + "/state/night_wingmix.json", "w"))


def check(name, cond):
    global ok
    assert cond, name
    ok += 1; print("ok", name)


# sold call 51,000 @ 40 -> budget 10. Strikes 51,200 .. 54,000. Distance from strike: 1.5 % of 50k = 750 -> first >= 51,750 = 51,800.
asks = {51200: 30, 51400: 24, 51600: 18, 51800: 9, 52000: 8, 52200: 7, 52400: 6, 52600: 5, 52800: 4, 53000: 3.5, 53200: 3, 53400: 2.5}
leg = dict(id=5, kind="main", dir="S", side="CE", strike=51000, entry=40.0, sym="C-BTC-51000")

setsw(on=False); b = bot(chain(asks)); b.S["legs"].append(dict(leg))
check("1 off -> 4 % (53,000 first)", b._wing_cands(dict(leg), SPOT, 0.04)[0]["strike"] == 53000)

setsw(); b = bot(chain(asks)); b.S["legs"].append(dict(leg))
check("2 cheap 1.5 % -> 51,800 first", b._wing_cands(dict(leg), SPOT, 0.04)[0]["strike"] == 51800)
check("2b distance stored on the real leg", abs(b.S["legs"][0].get("w_mix", 0) - 0.015) < 1e-9)

a3 = dict(asks); a3.update({51800: 15, 52000: 14, 52200: 13, 52400: 12, 52600: 11.5})      # 1.5-2.5 % too dear, 3 % (52,500 -> 52,600)?
a3[52600] = 9.5; a3[52800] = 9
b = bot(chain(a3)); l3 = dict(leg); b.S["legs"].append(dict(l3))
w3 = WM.pick_w(b, l3, SPOT, 0.04)
check("3 first passing step is 3 %% (got %.3f)" % w3, abs(w3 - 0.03) < 1e-9)

a4 = {k: 50.0 for k in asks}
b = bot(chain(a4)); l4 = dict(leg)
check("4 nothing cheap -> 4 %", abs(WM.pick_w(b, l4, SPOT, 0.04) - 0.04) < 1e-9)

b = bot(chain(a3), hv14=0.40); l5 = dict(leg)
check("5 moved night cap 2.5 %", abs(WM.pick_w(b, l5, SPOT, 0.04) - 0.025) < 1e-9)
b = bot(chain(a4), hv14=0.40); l5b = dict(leg)
check("5b moved night, nothing cheap -> 2.5 %", abs(WM.pick_w(b, l5b, SPOT, 0.04) - 0.025) < 1e-9)

b = bot(chain(asks)); l6 = dict(leg, kind="touch")
check("6a touch kind untouched", abs(WM.pick_w(b, l6, SPOT, 0.04) - 0.04) < 1e-9)
check("6b own distance 3 % untouched", abs(WM.pick_w(b, dict(leg), SPOT, 0.03) - 0.03) < 1e-9)

check("7 wing / insurance untouched", abs(WM.pick_w(b, dict(leg, kind="wing", dir="B"), SPOT, 0.04) - 0.04) < 1e-9
      and abs(WM.pick_w(b, dict(leg, kind="ins"), SPOT, 0.04) - 0.04) < 1e-9)

b = bot(chain(asks)); real = dict(leg); b.S["legs"].append(real)
b._wing_cands(real, SPOT, 0.04)
b.ch = chain(a4)                                      # later every ask is dear
copy = dict(b.S["legs"][0], qty=0.003)                 # what _wing_retry passes
check("8 retry keeps 1.5 %", b._wing_cands(copy, SPOT, 0.04)[0]["strike"] == 51800)

open(tmp + "/state/night_wingmix.json", "w").write('{"on": true, "steps": ["x"]}')
b = bot(chain(asks)); r9 = b._wing_cands(dict(leg), SPOT, 0.04)
check("9 broken switch -> normal 4 %, logged", r9[0]["strike"] == 53000 and any("failed" in m for m in b.msgs))

setsw()
pa = {49000 - 200 * i: max(2.0, 30 - 6 * i) for i in range(0, 12)}       # puts below a sold 49,000 put; 48,200 ask 6
pleg = dict(id=7, kind="extra", dir="S", side="PE", strike=49000, entry=40.0, sym="P-BTC-49000")
b = bot(chain({}, pa)); pc = b._wing_cands(dict(pleg), SPOT, 0.04)
check("10 put: 1.5 %% below = 48,250 -> 48,200 first (ask %.0f)" % pa[48200], pc[0]["strike"] == 48200)

# 11-Dec-2026: explanation line for the HEDGE BOUGHT message
setsw()
b = bot(chain(asks)); lx = dict(leg); WM.pick_w(b, lx, SPOT, 0.04)
ex = WM.explain(lx, 51800, SPOT)
check("11 explain: aimed 1.5 %% within budget, no 'farther' (%s)" % ex, "aimed 1.5 %" in ex and "budget" in ex and "farther" not in ex)
b = bot(chain(a4), hv14=0.40); ly = dict(leg); WM.pick_w(b, ly, SPOT, 0.04)
ey = WM.explain(ly, 53000, SPOT)
check("12 explain: moved night cap, bought farther (%s)" % ey, "aimed 2.5 %" in ey and "moved night" in ey and "farther" in ey)
check("13 explain: no MIX distance -> empty", WM.explain(dict(leg), 53000, SPOT) == "")

print("ALL %d CHECKS PASSED" % ok)
