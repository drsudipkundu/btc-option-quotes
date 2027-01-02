#!/bin/bash
# 2-Jan-2027 (Sudip 17:34 "phased and sliced version till it covers the 2nd breakeven and cap max 5 x", 18:15 "I shall install it tonight"): STAGE 74.
#  1. TREND LEG IN SLICES: after the first trend leg the side stays armed; a further slice is sold when the open loss of the side's night sale
#     that the slices' net premium does not cover has grown by more than 20 % of that premium. Each slice waits for the slowdown again,
#     picks its strike afresh and has its own hedge.
#  2. CEILING: never more than covers the deepest point of the loss valley (loss at the hedge strike). CAP: all slices of a night on a side
#     together at most 5 x the open night sale of that side (was 0.5 x, one sale).
#  3. A tail option bought on the side is counted in the open loss.
#  4. SMART STRANGLES 1 and 2 SWITCHED OFF (state/night_smart.json, night_smart3.json). The tail buy is not touched.
#  5. SIZE LIMITS RAISED so that no sale or hedge is blocked (x base): one order 6 -> 16, open total 56 -> 80, bought per night 36 -> 52,
#     sold per night 24 -> 26 (autosize.py + state/limits.json now). The loss brakes are NOT changed.
#  Replaces s68.py, patches autosize.py. Self-tests first; restores everything on any failure. Refuses 22:30-02:45 IST or with an open night position.
#  Undo (read every tick, no restart): state/night_tleg.json {"on": true, "k": 1.5, "f": 0.5, "slow_n": 30, "lat": 0.5, "dyn": true} = stage 70 exactly;
#  state/night_smart.json and night_smart3.json {"on": true} = smart strangles back.
set -e
REF=${1:-main}
cd ~/deltabot
HM=$((10#$(TZ=Asia/Kolkata date +%H%M)))
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 245 ]; then echo "REFUSED: not between 22:30 and 02:45 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo unknown)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
m() { md5sum $1 | cut -c1-8; }
NEW68=c5d01f09; NEWT=04177b30; NEWA=6d787c0b
if [ "$(m s68.py)" = "$NEW68" ] && [ "$(m autosize.py)" = "$NEWA" ]; then echo "already installed"; exit 0; fi
[ "$(m s68.py)" = "b673259f" ] || [ "$(m s68.py)" = "$NEW68" ] || { echo "REFUSED: installed s68.py is not the expected copy: $(m s68.py)"; exit 1; }
[ "$(m autosize.py)" = "79669a36" ] || [ "$(m autosize.py)" = "$NEWA" ] || { echo "REFUSED: autosize.py is $(m autosize.py), not the copy this stage was tested on"; exit 1; }
[ "$(m nightlive.py)" = "34a902f8" ] && [ "$(m s61.py)" = "3bbccb51" ] || { echo "REFUSED: files are not the copies this stage was tested on: nightlive $(m nightlive.py) s61 $(m s61.py)"; exit 1; }
for f in s68.py selftest_s74.py; do curl -fsSL --max-time 60 https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f.new || { echo "download failed"; rm -f s68.py.new selftest_s74.py.new; exit 1; }; done
[ "$(m s68.py.new)" = "$NEW68" ] && [ "$(m selftest_s74.py.new)" = "$NEWT" ] || { echo "a downloaded file differs from the tested copy"; rm -f s68.py.new selftest_s74.py.new; exit 1; }
mkdir -p state/bak_s74 logs
if [ ! -f state/bak_s74/s68.py ]; then cp -p s68.py autosize.py state/limits.json state/night_tleg.json state/bak_s74/; for f in night_smart.json night_smart3.json; do [ -f state/$f ] && cp -p state/$f state/bak_s74/; done; fi
restore() {
  cp -p state/bak_s74/s68.py s68.py; cp -p state/bak_s74/autosize.py autosize.py; cp -p state/bak_s74/limits.json state/limits.json; cp -p state/bak_s74/night_tleg.json state/night_tleg.json
  for f in night_smart.json night_smart3.json; do if [ -f state/bak_s74/$f ]; then cp -p state/bak_s74/$f state/$f; else rm -f state/$f; fi; done
  sudo systemctl restart nightlive nightv6; echo "RESTORED the old files - nothing changed"; exit 1; }
mv s68.py.new s68.py; mv selftest_s74.py.new selftest_s74.py
./venv/bin/python -m py_compile s68.py || restore
for t in selftest_s74 selftest_s70 selftest_s68 selftest_s73 selftest_s61 selftest_s71 selftest_estop selftest_s67 selftest_s66 selftest_s64 selftest_s60 selftest_s58 selftest_v7 selftest_smart selftest_tail; do
  if [ -f $t.py ]; then timeout 300 ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; grep -a FAIL logs/$t.txt | head -5; tail -n 5 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
grep -aq "S74 SELFTEST: 22 checks, 0 failed" logs/selftest_s74.txt || { echo "stage 74 self-test did not pass"; restore; }
./venv/bin/python - <<'PY' || { echo "the 1-minute prices could not be read from Delta"; restore; }
import time, s68
t = time.time(); c = s68.candles(t - 7200, t)
ok, txt = s68.slowed(t, t - 7200, True, 30)
print("1-minute prices: %d in the last 2 hours, newest %d s old; slowdown check answers: %s" % (len(c), t - c[-1]["time"], ok))
assert len(c) >= 100 and t - c[-1]["time"] < 300 and ok is not None
PY
./venv/bin/python - <<'PY' || { echo "size limits could not be changed"; restore; }
p = "autosize.py"; s = open(p).read()
A = [('    a, b = (6, 56) if fm in ("f", "h") else (3, 8)', '    a, b = (16, 80) if fm in ("f", "h") else (3, 8)   # 2-Jan-2027 stage 74: trend leg in slices up to 5 x the night sale: order 6 -> 16, open 56 -> 80 x base'),
     ('max_bought_night_btc=round(36 * base, 3))', 'max_bought_night_btc=round(52 * base, 3))   # stage 74: bought 36 -> 52 x base;'),
     ('    dflt = round(24 * max(float(base_eff), float(big or 0)), 3)', '    dflt = round(26 * max(float(base_eff), float(big or 0)), 3)  # stage 74: 26 x base;')]
if all(s.count(a) == 1 for a, b in A):
    for a, b in A: s = s.replace(a, b)
    open(p, "w").write(s)
import importlib, autosize as A_
importlib.reload(A_)
L = A_.limits_for(0.04)
assert abs(L["max_bought_night_btc"] - 2.08) < 1e-9 and (abs(L["max_open_btc"] - 3.2) < 1e-9 or abs(L["max_open_btc"] - 0.32) < 1e-9), L
c = A_.jload(A_.CFG_F); base = max(float(c.get("base") or 0), float(c.get("base_big") or 0)); assert base > 0
msg = A_.sync_limits(base)
lim = A_.jload(A_.LIM_F)
if lim.get("cap30_set"):
    lim["max_sold_night_btc"] = max(0.01, round(26 * base, 3)); A_.jsave(A_.LIM_F, lim)
print("base %.3f:" % base, msg or "size limits unchanged", open("state/limits.json").read())
PY
[ "$(m autosize.py)" = "$NEWA" ] || { echo "patched autosize.py differs from the tested copy: $(m autosize.py)"; restore; }
./venv/bin/python -m py_compile autosize.py || restore
./venv/bin/python - <<'PY' || restore
import json, os
def upd(name, **kw):
    p = 'state/' + name
    try: d = json.load(open(p))
    except Exception: d = {}
    d.update(kw); json.dump(d, open(p + '.tmp', 'w')); os.replace(p + '.tmp', p); print(name, open(p).read())
upd('night_tleg.json', on=True, k=1.5, f=5, slow_n=30, lat=0.5, dyn=True, phase=True, phase_step=0.2, phase_total=True, phase_depth=True, tail_in_loss=True)
upd('night_smart.json', on=False)
upd('night_smart3.json', on=False)
PY
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
[ "$(systemctl is-active nightlive)" = "active" ] || restore
echo "now: s68 $(m s68.py) autosize $(m autosize.py)"
echo "S74 INSTALL DONE"
