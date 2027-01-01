#!/bin/bash
# 1-Jan-2027 (Sudip 13:20 "Option a"; corrected copy, Sudip 14:31 "Yes proceed"): STAGE 70. The price reader of the first copy never ended. The trend leg (stage 68, live at half size) now
#  1. WAITS FOR THE SLOWDOWN: after BTC touches a sold strike, nothing is sold until BTC has made no new high (call side) / no new low (put side)
#     for 30 minutes (1-minute prices since the night sale; prices not readable = no sale);
#  2. STAYS ARMED after the touch while the chance of touching the sold strike again is 50 % or more (no time limit);
#  3. QUANTITY: only what recovers the open loss of that side's night sale, never more than half its open quantity; no open loss = no trend leg.
#  4. SIZE LIMITS: the quantity is cut to the room state/limits.json leaves (per order, open total, sold / bought per night), never refused as a whole.
#  5. SIZE LIMITS RAISED to fit the full stack (Sudip 13:41 option 1): bought per night 26 -> 36 x base, open total 50 -> 56 x base (autosize.py + state/limits.json now).
#  Hedge as before: only with its own hedge on offer, bought at once. The old rule (sold at the touch) stays on PAPER (trendpaper rule T).
#  Only s68.py is replaced and state/night_tleg.json gets the new settings. Self-tests first; restores everything on any failure.
#  Refuses 22:30-02:45 IST or with an open night position.
#  Undo (read every tick, no restart): state/night_tleg.json {"on": true, "k": 1.5, "f": 0.5} = stage 68 exactly; {"on": false} = no trend leg.
set -e
REF=${1:-main}
cd ~/deltabot
HM=$((10#$(TZ=Asia/Kolkata date +%H%M)))
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 245 ]; then echo "REFUSED: not between 22:30 and 02:45 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo unknown)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
m() { md5sum $1 | cut -c1-8; }
# 1-Jan-2027 14:01: the first stage 70 copy had an endless loop in its price reader; its installer was cut off after 15 minutes.
K=0; for p in $(pgrep -fx "./venv/bin/python -" || true); do kill $p 2>/dev/null && K=$((K+1)); done; echo "left-over installer checks stopped: $K"
if [ "$(m s68.py)" = "01d1d359" ] || [ "$(m s68.py)" = "cc1f7c4c" ]; then
  for b in s68.py.bak0101s70b s68.py.bak0101s70c s68.py.bak0101s70; do
    if [ -f $b ] && [ "$(m $b)" = "ab499a80" ]; then cp -p $b s68.py; echo "faulty stage 70 copy removed, stage 68 file put back from $b"; break; fi
  done
fi
[ -f s68.py ] || { echo "REFUSED: s68.py not found (stage 68 is not installed)"; exit 1; }
if [ "$(m s68.py)" = "b673259f" ] && [ "$(m autosize.py)" = "79669a36" ]; then echo "already installed"; exit 0; fi
[ "$(m autosize.py)" = "ed8adcfb" ] || [ "$(m autosize.py)" = "79669a36" ] || { echo "REFUSED: autosize.py is $(m autosize.py), not the copy this stage was tested on"; exit 1; }
[ "$(m s68.py)" = "ab499a80" ] && [ "$(m nightlive.py)" = "be1cfd09" ] || { echo "REFUSED: files are not the copies this stage was tested on: s68 $(m s68.py) nightlive $(m nightlive.py)"; exit 1; }
cp -p autosize.py autosize.py.bak0101s70e; cp -p state/limits.json state/limits.json.bak0101s70e; cp -p s68.py s68.py.bak0101s70e; cp -p state/night_tleg.json state/night_tleg.json.bak0101s70e 2>/dev/null || true
restore() {
  cp -p autosize.py.bak0101s70e autosize.py; cp -p state/limits.json.bak0101s70e state/limits.json
  cp -p s68.py.bak0101s70e s68.py; [ -f state/night_tleg.json.bak0101s70e ] && cp -p state/night_tleg.json.bak0101s70e state/night_tleg.json
  sudo systemctl restart nightlive nightv6; echo "RESTORED the old files - nothing changed"; exit 1; }
for f in s68.py selftest_s70.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f.new || restore; done
[ "$(m s68.py.new)" = "b673259f" ] && [ "$(m selftest_s70.py.new)" = "cd7f8344" ] || { echo "a downloaded file differs from the tested copy"; rm -f s68.py.new selftest_s70.py.new; restore; }
for f in s68.py selftest_s70.py; do mv $f.new $f; done
./venv/bin/python -m py_compile s68.py || restore
for t in selftest_s70 selftest_s68 selftest_trendpaper selftest_s67 selftest_s66 selftest_s56 selftest_v7 selftest_oppfirst selftest_wingmix selftest_estop; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; grep FAIL logs/$t.txt | head -5; tail -n 5 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
timeout 90 ./venv/bin/python - <<'PY' || { echo "the 1-minute prices could not be read from Delta within 90 s"; restore; }
import time, s68
t = time.time(); c = s68.candles(t - 7200, t)
ok, txt = s68.slowed(t, t - 7200, True, 30)
print("1-minute prices: %d in the last 2 hours, newest %d s old; slowdown check answers: %s (%s)" % (len(c), t - c[-1]["time"], ok, txt))
assert len(c) >= 100 and t - c[-1]["time"] < 300 and ok is not None
PY
./venv/bin/python - <<'PY' || restore
import json, os
p = 'state/night_tleg.json'
d = {"on": True, "k": 1.5, "f": 0.5, "slow_n": 30, "lat": 0.5, "dyn": True}
json.dump(d, open(p + '.tmp', 'w')); os.replace(p + '.tmp', p); print(p, open(p).read())
PY
./venv/bin/python - <<'PY' || { echo "size limits could not be changed"; restore; }
p = "autosize.py"; s = open(p).read()
a = '    a, b = (6, 50) if fm in ("f", "h") else (3, 8)'
b = 'max_bought_night_btc=round(26 * base, 3))'
if s.count(a) == 1 and s.count(b) == 1:
    s = s.replace(a, '    a, b = (6, 56) if fm in ("f", "h") else (3, 8)').replace(b, 'max_bought_night_btc=round(36 * base, 3))   # 1-Jan-2027 stage 70: full stack incl. extra hedges on every sold leg + trend leg: bought 26 -> 36 x base, open 50 -> 56 x base')
    open(p, "w").write(s)
import importlib, autosize as A
importlib.reload(A)
L = A.limits_for(0.04)
assert abs(L["max_bought_night_btc"] - 1.44) < 1e-9 and (abs(L["max_open_btc"] - 2.24) < 1e-9 or abs(L["max_open_btc"] - 0.32) < 1e-9), L
c = A.jload(A.CFG_F); base = float(c.get("base_big") or c.get("base"))
print("base %.3f:" % base, A.sync_limits(base) or "size limits unchanged", open("state/limits.json").read())
PY
[ "$(m autosize.py)" = "79669a36" ] || { echo "patched autosize.py differs from the tested copy"; restore; }
./venv/bin/python -m py_compile autosize.py || restore
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
[ "$(systemctl is-active nightlive)" = "active" ] || restore
echo "now: s68 $(m s68.py)"
echo "S70 INSTALL DONE"
