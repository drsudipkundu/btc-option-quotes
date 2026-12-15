"""Self-test for stage 51 (offline, no orders, no network)."""
import os, sys, math, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import s51
ok = 0; bad = 0
def chk(c, m):
    global ok, bad
    if c: ok += 1; print("OK  ", m)
    else: bad += 1; print("FAIL", m)

# 1. ivmin: 14-Dec night - BTC 46544, HV14 0.94, downtrend -> CALL side; call IVs from the 23:30 recorder
ind = dict(hv14=0.94, c1=47575.0, sma50=64387.0)
ch = [dict(typ="CE", strike=k, iv=v) for k, v in [(49400, 0.664), (49600, 0.684), (50000, 0.712), (50400, 0.742), (50800, 0.761)]] + \
     [dict(typ="PE", strike=44400, iv=0.741)]
v = s51.ivmin(46544.0, ind, ch, force=True)
chk(abs(v - 0.742) < 1e-9, "14-Dec: uses market IV 0.742 at the reference call 50400 instead of HV14 0.94 (got %.3f)" % v)
tgt = 46544 * (1 + 0.088192 * v)
chk(49500 < tgt < 49700, "14-Dec: the new target %.0f lands at 49,600 (bid 10) instead of 50,400 (bid 4.3)" % tgt)
chk(s51.ivmin(46544.0, ind, ch, force=False) == 0.94, "switch off -> plain HV14")
chk(s51.ivmin(46544.0, dict(hv14=0.40, c1=47575.0, sma50=64387.0), ch, force=True) == 0.40, "market IV higher than HV14 -> HV14 kept (lower of the two)")
chk(s51.ivmin(46544.0, ind, [dict(typ="CE", strike=50400, iv=0)], force=True) == 0.94, "no IV on offer -> HV14")
chk(s51.ivmin(46544.0, ind, [dict(typ="CE", strike=50400, iv=74.2)], force=True) == 0.742, "IV given in percent is read correctly")
up = dict(hv14=0.5, c1=70000.0, sma50=60000.0)
s51.ivmin(70000.0, up, [dict(typ="PE", strike=66900, iv=0.45), dict(typ="CE", strike=73100, iv=0.30)], force=True)
chk(s51.LAST.get("side") == "PE", "uptrend -> the PUT is the reference side")
chk(s51.ivmin(1.0, dict(hv14=None), ch, force=True) is None, "missing HV14 -> unchanged (None)")

# 2. heat gauge
hv = 0.5
calm = [50000 * math.exp(0.0002 * ((-1) ** i)) for i in range(25)]
hot = [50000 * math.exp(0.004 * i * ((-1) ** i)) for i in range(25)]
hc, hh = s51.heat(calm, hv), s51.heat(hot, hv)
chk(hc is not None and hc < 1, "calm 2 h -> gauge %.2f below 1" % hc)
chk(hh is not None and hh >= 2, "violent 2 h -> gauge %.2f at least 2" % hh)
cfg = dict(cap=0.5, heat=True)
now = dt.datetime(2026, 12, 15, 3, 0, tzinfo=dt.timezone.utc)
chk(s51.heat_cap(now, hv, cfg, closes=calm)[0] == 0.25, "cool -> cap 0.25")
chk(s51.heat_cap(now, hv, cfg, closes=hot)[0] == 0.75, "hot -> cap 0.75")
mid = [50000 * math.exp(0.0011 * ((-1) ** i)) for i in range(25)]
chk(s51.heat_cap(now, hv, cfg, closes=mid)[0] == 0.5, "warm -> cap 0.5 (gauge %.2f)" % s51.heat(mid, hv))
chk(s51.heat_cap(now, hv, dict(cap=0.5), closes=hot)[0] == 0.5, "heat switch off -> plain cap 0.5")
chk(s51.heat_cap(now, hv, cfg, closes=[1, 2])[0] == 0.5, "too few candles -> plain cap 0.5")
print("selftest_s51: %d tests, %d failed" % (ok + bad, bad))
sys.exit(1 if bad else 0)
