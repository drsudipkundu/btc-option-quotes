#!/bin/bash
# 11-Dec-2026 (Sudip 13:54 "Built third leg in the same way full size after l3 of touch strangle and pause criteria for future protection"):
# STAGE 41 - SMART THIRD LEG. New nightsmart.py (stage 40 code unchanged in behaviour + a second level). Armed only after the smart touch
#  sold its trend leg (its L3); when BTC touches a smart-touch sold strike: back leg + own 3 % protection at L1 (breakeven of the smart-touch
#  legs), trend leg + own protection at L3 (their protection strike), each after the 15-min slowdown check, full size, recheck after each sale.
#  Never runs while the old touch strangle or old third leg is on. Own switch state/night_smart3.json - installed ON.
# + 11-Dec 14:08 (Sudip "1. OK 3. OK"): supervisor S8 now watches the smart touch (old touch strangle off -> no false alarm);
#   HEDGE BOUGHT message adds the distance MIX aimed at and why (wingmix.explain + 8 lines in nightlive.py, message text only).
# Refuses 22:30-01:00 IST or with an open night position. Self-tests first; restores the old file on any failure.
set -e
REF=${1:-main}
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo 0)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
M=$(md5sum nightsmart.py | cut -c1-8)
echo "nightsmart.py now: $M  nighttouch.py: $(md5sum nighttouch.py | cut -c1-8)"
if [ "$M" = "b35e6648" ] && [ "$(md5sum nightlive.py | cut -c1-8)" = "542092d2" ]; then echo "already installed - switch: $(cat state/night_smart3.json 2>/dev/null)"; exit 0; fi
if [ "$M" != "6e777118" ] || [ "$(md5sum nighttouch.py | cut -c1-8)" != "75aca700" ] || [ "$(md5sum nightlive.py | cut -c1-8)" != "db5b96fd" ] || [ "$(md5sum wingmix.py | cut -c1-8)" != "855098e5" ] || [ "$(md5sum supervisor.py | cut -c1-8)" != "e2f08e9e" ]; then
  echo "REFUSED: files on the server differ from the tested copies - nothing changed"; md5sum nightsmart.py nighttouch.py nightlive.py wingmix.py supervisor.py | cut -c1-8; exit 1; fi
FILES="nightsmart.py selftest_smart.py nightlive.py wingmix.py selftest_wingmix.py supervisor.py selftest_supervisor.py"
for f in $FILES; do cp $f $f.bak1211s41; done
restore() { for f in $FILES; do cp $f.bak1211s41 $f; done; echo '{"on": false}' > state/night_smart3.json; sudo systemctl restart nightlive nightv6; echo "RESTORED the old files - nothing changed"; exit 1; }
for f in $FILES; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f || restore; done
[ "$(md5sum nightsmart.py | cut -c1-8)" = "b35e6648" ] && [ "$(md5sum nightlive.py | cut -c1-8)" = "542092d2" ] && [ "$(md5sum wingmix.py | cut -c1-8)" = "e769eb89" ] && [ "$(md5sum supervisor.py | cut -c1-8)" = "cb474e56" ] || { echo "downloaded files differ from the tested copies"; restore; }
./venv/bin/python -m py_compile nightsmart.py nightlive.py wingmix.py supervisor.py || restore
for t in selftest_smart selftest_supervisor selftest_touch selftest_l3 selftest_wingmix selftest_exitcheap selftest_retrylimit selftest_estop selftest_killv7 selftest_edgehook selftest_namedcut selftest_cut selftest_q24 selftest_pair selftest_oppfirst_live selftest_oppfirst selftest_v7 selftest_npair selftest_reports selftest_nosale; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; tail -n 12 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
echo '{"on": true}' > state/night_smart3.json
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
echo "smart touch: $(cat state/night_smart.json)  smart third leg: $(cat state/night_smart3.json)  old touch on: $(./venv/bin/python -c "import json;print(json.load(open('state/night_touch.json')).get('on'))")  old third leg: $(./venv/bin/python -c "import json;print(json.load(open('state/night_l3.json')).get('mode'))")"
md5sum nightsmart.py nightlive.py wingmix.py supervisor.py | cut -c1-12
echo "S41 SMART THIRD LEG INSTALL DONE"
