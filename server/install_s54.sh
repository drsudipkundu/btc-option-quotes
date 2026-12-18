#!/bin/bash
# 18-Dec-2026 (Sudip 13:18 "Built 54 and skip sizing rule for later"): STAGE 54 - moved-night multiplier 3 -> 2 for the LIVE seller.
#  nightlogic.plan: on a moved night (HV14 > 0.28347) the trend leg = base x 2 (was x 3), only in the process nightlive.py
#  (v6 / paper copies / shadow fleet keep x 3).  Reports' "x 3" text follows the switch.
#  Rule 9 on stage 53, return % 3x -> 2x: real Delta MIX 357 -> 397, Deribit 224 -> 262, model 227 -> 265; better at all 15 levels.
#  Sizing figure NOT changed (still 4,963).  Self-tests first; restores everything on any failure.
#  Refuses 22:30-01:00 IST or with an open night position.
#  Undo (read every night, no restart): state/night_moved_mult.json {"on": false}
set -e
REF=${1:-278c467}
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo 0)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
m() { md5sum $1 | cut -c1-8; }
for f in nightlogic.py nightlive.py s53.py; do [ -f $f ] || { echo "REFUSED: $f not found"; exit 1; }; done
grep -q "import s53 as" nightlive.py || { echo "REFUSED: stage 53 is not installed"; exit 1; }
if grep -q "_S54" nightlogic.py; then echo "already installed: $(cat state/night_moved_mult.json 2>/dev/null)"; exit 0; fi
echo "now: nightlogic $(m nightlogic.py) reports $(m reports.py) reports_behmon $(m reports_behmon.py 2>/dev/null)"
for f in nightlogic.py reports.py reports_behmon.py; do [ -f $f ] && cp -p $f $f.bak1218s54; done
restore() {
  for f in nightlogic.py reports.py reports_behmon.py; do [ -f $f.bak1218s54 ] && cp -p $f.bak1218s54 $f; done
  rm -f state/night_moved_mult.json
  sudo systemctl restart nightlive nightv6; echo "RESTORED the old files - nothing changed"; exit 1; }
for f in s54.py s54_patch.py selftest_s54.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f || restore; done
[ "$(m s54.py)" = "a70b3c3d" ] || { echo "s54.py differs from the tested copy"; restore; }
[ "$(m s54_patch.py)" = "12628f17" ] || { echo "s54_patch.py differs from the tested copy"; restore; }
./venv/bin/python selftest_s54.py > logs/selftest_s54.txt 2>&1 || { echo "FAILED selftest_s54"; tail -n 12 logs/selftest_s54.txt; restore; }
echo "selftest_s54: $(tail -n 1 logs/selftest_s54.txt)"
./venv/bin/python s54_patch.py ~/deltabot || { echo "PATCH REFUSED"; restore; }
./venv/bin/python -m py_compile nightlogic.py s54.py reports.py || restore
[ -f reports_behmon.py ] && { ./venv/bin/python -m py_compile reports_behmon.py || restore; }
echo '{"on": true, "mult": 2, "procs": ["nightlive.py"]}' > state/night_moved_mult.json
for t in selftest_s53 selftest_s52 selftest_s51 selftest_tail selftest_smart selftest_v7 selftest_reports selftest_nosale selftest_exitgate selftest_exitcheap; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; tail -n 12 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
[ "$(systemctl is-active nightlive)" = "active" ] || restore
echo "now: nightlogic $(m nightlogic.py) | switch $(cat state/night_moved_mult.json)"
grep -n "_S54" nightlogic.py | head -3
echo "S54 INSTALL DONE"
