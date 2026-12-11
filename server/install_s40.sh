#!/bin/bash
# 11-Dec-2026 (Sudip 13:39 "Built and activate from tonight"): STAGE 40 - SMART TOUCH, back leg first, 15-min slope pause.
#  New nightsmart.py + 6 lines in nighttouch.py (tick() also calls nightsmart). nightlive.py NOT changed.
#  Armed when BTC touches a sold strike; back leg + its own 3 % protection when the candidate strangle's breakeven reaches tonight's
#  breakeven (L1), trend leg + its own protection when it reaches tonight's protection strike (L3); each only after BTC slows
#  (last 15 min slower than the average since the sale). Full size. Recheck after each sale. Old touch strangle stays OFF.
#  Switch state/night_smart.json {"on": true} - installed ON (Sudip: from tonight). "on": false = off at once, no restart.
# Refuses 22:30-01:00 IST or with an open night position. Self-tests first; restores the old files on any failure.
set -e
REF=${1:-main}
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo 0)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
M=$(md5sum nighttouch.py | cut -c1-8)
echo "nighttouch.py now: $M   nightlive.py: $(md5sum nightlive.py | cut -c1-8)"
if [ "$M" = "75aca700" ] && [ -f nightsmart.py ]; then echo "already installed - switch: $(cat state/night_smart.json 2>/dev/null)"; exit 0; fi
if [ "$M" != "7d2a0e03" ]; then echo "REFUSED: nighttouch.py on the server differs from the tested copy (7d2a0e03) - nothing changed"; exit 1; fi
TOUCH=$(./venv/bin/python -c "import json;print(json.load(open('state/night_touch.json')).get('on'))" 2>/dev/null || echo None)
echo "old touch strangle switch: $TOUCH (must stay False)"
cp nighttouch.py nighttouch.py.bak1211s40
restore() { cp nighttouch.py.bak1211s40 nighttouch.py; rm -f nightsmart.py selftest_smart.py; echo '{"on": false}' > state/night_smart.json; echo "RESTORED the old file - nothing changed"; exit 1; }
for f in nighttouch.py nightsmart.py selftest_smart.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f || restore; done
[ "$(md5sum nighttouch.py | cut -c1-8)" = "75aca700" ] && [ "$(md5sum nightsmart.py | cut -c1-8)" = "6e777118" ] || { echo "downloaded files differ from the tested copies"; restore; }
./venv/bin/python -m py_compile nighttouch.py nightsmart.py || restore
for t in selftest_smart selftest_touch selftest_l3 selftest_wingmix selftest_exitcheap selftest_retrylimit selftest_pair selftest_oppfirst_live selftest_oppfirst selftest_v7 selftest_npair selftest_estop selftest_killv7 selftest_edgehook selftest_namedcut selftest_cut selftest_reports selftest_q24 selftest_nosale; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; tail -n 12 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
if [ "$TOUCH" = "True" ]; then echo "NOTE: old touch strangle is ON - smart touch will stay quiet until it is off"; fi
echo '{"on": true}' > state/night_smart.json
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
echo "stage 40 smart touch switch: $(cat state/night_smart.json)   old touch: $(cat state/night_touch.json)"
md5sum nighttouch.py nightsmart.py | cut -c1-12
echo "S40 SMART TOUCH INSTALL DONE"
