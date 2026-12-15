#!/bin/bash
# 15-Dec-2026 (Sudip 10:19 "stage 52 today"): STAGE 52 - market-linked STEP-IN FLOOR ("ATM share 4 %").
#  The nearest strike the night sell may step in to = nearest OTM strike whose mark is <= 4 % of the mark of the option nearest BTC
#  (same side); never farther than the old floor (1.4 normal moves). Calm market -> sells nearer; storm -> stays out.
#  Only nightlogic.py changes (anchored patch, refuses if the anchor is not found once) + state/night_floor.json.
#  Backtest on stage 51: real Delta 4,246 -> 4,507/yr, return 349 -> 371 %, worst / open loss / capital same.
#  Needs stage 51 installed. Self-tests first; restores on failure; refuses 22:30-01:00 IST or with open legs.
#  Undo: state/night_floor.json {"on": false} (read every pick, no restart needed).
set -e
REF=${1:-main}
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo 0)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
grep -q "import s51 as" nightlive.py || { echo "REFUSED: stage 51 is not installed"; exit 1; }
if grep -q "_S52" nightlogic.py; then echo "already installed: $(cat state/night_floor.json 2>/dev/null)"; exit 0; fi
m() { md5sum $1 | cut -c1-8; }
echo "now: nightlogic $(m nightlogic.py)"
cp -p nightlogic.py nightlogic.py.bak1215s52
restore() { cp -p nightlogic.py.bak1215s52 nightlogic.py; rm -f state/night_floor.json; sudo systemctl restart nightlive nightv6; echo "RESTORED the old files - nothing changed"; exit 1; }
for f in s52.py s52_patch.py selftest_s52.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f || restore; done
[ "$(m s52.py)" = "7640c750" ] || { echo "s52.py differs from the tested copy"; restore; }
[ "$(m s52_patch.py)" = "afe3969e" ] || { echo "s52_patch.py differs from the tested copy"; restore; }
./venv/bin/python selftest_s52.py > logs/selftest_s52.txt 2>&1 || { echo "FAILED selftest_s52"; tail -n 8 logs/selftest_s52.txt; restore; }
echo "selftest_s52: $(tail -n 1 logs/selftest_s52.txt)"
./venv/bin/python s52_patch.py ~/deltabot || { echo "PATCH REFUSED"; restore; }
./venv/bin/python -m py_compile nightlogic.py s52.py || restore
echo '{"on": true, "fp": 0.04}' > state/night_floor.json
for t in selftest_s51 selftest_v7 selftest_smart selftest_tail selftest_reports selftest_nosale selftest_exitgate; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; tail -n 12 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
echo "S52 INSTALL DONE"
