#!/bin/bash
# 1-Jan-2027 (Sudip 13:20 "Option a"): STAGE 70. The trend leg (stage 68, live at half size) now
#  1. WAITS FOR THE SLOWDOWN: after BTC touches a sold strike, nothing is sold until BTC has made no new high (call side) / no new low (put side)
#     for 30 minutes (1-minute prices since the night sale; prices not readable = no sale);
#  2. STAYS ARMED after the touch while the chance of touching the sold strike again is 50 % or more (no time limit);
#  3. QUANTITY: only what recovers the open loss of that side's night sale, never more than half its open quantity; no open loss = no trend leg.
#  4. SIZE LIMITS: the quantity is cut to the room state/limits.json leaves (per order, open total, sold / bought per night), never refused as a whole.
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
[ -f s68.py ] || { echo "REFUSED: s68.py not found (stage 68 is not installed)"; exit 1; }
if [ "$(m s68.py)" = "cc1f7c4c" ]; then echo "already installed"; exit 0; fi
{ [ "$(m s68.py)" = "ab499a80" ] || [ "$(m s68.py)" = "01d1d359" ]; } && [ "$(m nightlive.py)" = "be1cfd09" ] || { echo "REFUSED: files are not the copies this stage was tested on: s68 $(m s68.py) nightlive $(m nightlive.py)"; exit 1; }
cp -p s68.py s68.py.bak0101s70b; cp -p state/night_tleg.json state/night_tleg.json.bak0101s70b 2>/dev/null || true
restore() {
  cp -p s68.py.bak0101s70b s68.py; [ -f state/night_tleg.json.bak0101s70b ] && cp -p state/night_tleg.json.bak0101s70b state/night_tleg.json
  sudo systemctl restart nightlive nightv6; echo "RESTORED the old files - nothing changed"; exit 1; }
for f in s68.py selftest_s70.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f.new || restore; done
[ "$(m s68.py.new)" = "cc1f7c4c" ] && [ "$(m selftest_s70.py.new)" = "62e5c935" ] || { echo "a downloaded file differs from the tested copy"; rm -f s68.py.new selftest_s70.py.new; restore; }
for f in s68.py selftest_s70.py; do mv $f.new $f; done
./venv/bin/python -m py_compile s68.py || restore
for t in selftest_s70 selftest_s68 selftest_trendpaper selftest_s67 selftest_s66 selftest_s56 selftest_v7 selftest_oppfirst selftest_wingmix selftest_estop; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; grep FAIL logs/$t.txt | head -5; tail -n 5 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
./venv/bin/python - <<'PY' || { echo "the 1-minute prices could not be read from Delta"; restore; }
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
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
[ "$(systemctl is-active nightlive)" = "active" ] || restore
echo "now: s68 $(m s68.py)"
echo "S70 INSTALL DONE"
