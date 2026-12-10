#!/bin/bash
# 10-Dec-2026 (Sudip "39 mix proceed"): STAGE 39 - MIX protection distance. wingmix.py + 10 lines in nightlive.py
#  (_wing_cands wrapper + HV14 of the night saved). Protection of trend/opposite legs: closest of 1.5..4 % costing <= 25 %
#  of the sold price; never farther than 2.5 % on moved nights. Buying, ceilings, retries, sold legs unchanged.
#  Switch state/night_wingmix.json {"on": true, "budget": 0.25, "moved_cap": 0.025}  (installed ON; "on": false = old 4 %).
# Refuses 22:30-01:00 IST or with an open night position. Self-tests first; restores the old file on any failure.
set -e
REF=${1:-main}
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo 0)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
M=$(md5sum nightlive.py | cut -c1-8)
echo "nightlive.py now: $M"
if [ "$M" = "db5b96fd" ] && [ -f wingmix.py ]; then echo "already installed - switch: $(cat state/night_wingmix.json 2>/dev/null)"; exit 0; fi
if [ "$M" != "90a49885" ]; then echo "REFUSED: nightlive.py on the server differs from the tested copy (90a49885) - nothing changed"; exit 1; fi
cp nightlive.py nightlive.py.bak1210s39
restore() { cp nightlive.py.bak1210s39 nightlive.py; rm -f wingmix.py selftest_wingmix.py; echo '{"on": false}' > state/night_wingmix.json; echo "RESTORED the old file - nothing changed"; exit 1; }
for f in nightlive.py wingmix.py selftest_wingmix.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f || restore; done
[ "$(md5sum nightlive.py | cut -c1-8)" = "db5b96fd" ] && [ "$(md5sum wingmix.py | cut -c1-8)" = "855098e5" ] || { echo "downloaded files differ from the tested copies"; restore; }
./venv/bin/python -m py_compile nightlive.py wingmix.py || restore
for t in selftest_wingmix selftest_exitcheap selftest_retrylimit selftest_l3 selftest_touch selftest_pair selftest_oppfirst_live selftest_oppfirst selftest_v7 selftest_npair selftest_estop selftest_killv7 selftest_edgehook selftest_namedcut selftest_cut selftest_reports selftest_q24 selftest_nosale; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; tail -n 12 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
echo '{"on": true, "budget": 0.25, "moved_cap": 0.025}' > state/night_wingmix.json
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
echo "stage 39 MIX switch: $(cat state/night_wingmix.json)"
md5sum nightlive.py wingmix.py | cut -c1-12
echo "S39 MIX INSTALL DONE"
