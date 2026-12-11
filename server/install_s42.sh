#!/bin/bash
# 11-Dec-2026 (Sudip 17:02 "Built b"; 17:43 names: smart touch strangle 1 and 2): STAGE 42 - smart touch trend leg waits 30 min after the back leg (option B), PLUS the two
# fixes approved 14:08 that did not go in with stage 41: supervisor S8 watches the smart touch (no false alarm with the old
# touch strangle off) and the HEDGE BOUGHT message shows the distance MIX aimed at and why.
#  nightsmart.py (stage 40/41 behaviour unchanged except the wait; "trend_gap_min": 0 in night_smart.json = no wait),
#  wingmix.py (+explain), nightlive.py (+8 lines, message text only), supervisor.py (S8). Self-tests first; restores on failure.
# Refuses 22:30-01:00 IST or with an open night position.
set -e
REF=${1:-main}
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo 0)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
m() { md5sum $1 | cut -c1-8; }
echo "now: nightsmart $(m nightsmart.py) nighttouch $(m nighttouch.py) nightlive $(m nightlive.py) wingmix $(m wingmix.py) supervisor $(m supervisor.py)"
if [ "$(m nightsmart.py)" = "525a1281" ] && [ "$(m nightlive.py)" = "542092d2" ] && [ "$(m supervisor.py)" = "cb474e56" ]; then echo "already installed"; exit 0; fi
if [ "$(m nightsmart.py)" != "b35e6648" ] || [ "$(m nighttouch.py)" != "75aca700" ] || [ "$(m nightlive.py)" != "db5b96fd" ] || [ "$(m wingmix.py)" != "855098e5" ] || [ "$(m supervisor.py)" != "e2f08e9e" ]; then
  echo "REFUSED: files on the server differ from the tested copies - nothing changed"; exit 1; fi
FILES="nightsmart.py selftest_smart.py nightlive.py wingmix.py selftest_wingmix.py supervisor.py selftest_supervisor.py"
for f in $FILES; do cp $f $f.bak1211s42; done
restore() { for f in $FILES; do cp $f.bak1211s42 $f; done; sudo systemctl restart nightlive nightv6; echo "RESTORED the old files - nothing changed"; exit 1; }
for f in $FILES; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f || restore; done
[ "$(m nightsmart.py)" = "525a1281" ] && [ "$(m nightlive.py)" = "542092d2" ] && [ "$(m wingmix.py)" = "e769eb89" ] && [ "$(m supervisor.py)" = "cb474e56" ] || { echo "downloaded files differ from the tested copies"; restore; }
./venv/bin/python -m py_compile nightsmart.py nightlive.py wingmix.py supervisor.py || restore
for t in selftest_smart selftest_supervisor selftest_wingmix selftest_touch selftest_l3 selftest_exitcheap selftest_retrylimit selftest_estop selftest_killv7 selftest_edgehook selftest_namedcut selftest_cut selftest_q24 selftest_pair selftest_oppfirst_live selftest_oppfirst selftest_v7 selftest_npair selftest_reports selftest_nosale; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; tail -n 12 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
echo "smart touch: $(cat state/night_smart.json)  smart third leg: $(cat state/night_smart3.json)"
md5sum nightsmart.py nightlive.py wingmix.py supervisor.py | cut -c1-12
echo "S42 INSTALL DONE"
