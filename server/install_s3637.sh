#!/bin/bash
# 10-Dec-2026 (Sudip): STAGES 36 + 37 together (one approval).
#  36: bot saves the new night at 23:30 and records WHY no sale; report shows it; supervisor 5-min grace + no-sale reason.
#  37: quiet-day rule passes if EITHER the previous UTC day OR the last 24 h passes; such nights sold at quiet (1x) size only.
#      Switch state/night_q24.json {"on": true}.
# Refuses 22:30-01:00 IST or with an open night position. Self-tests first; restores all files on any failure.
set -e
REF=${1:-main}
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo 0)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
A=$(md5sum nightlive.py | cut -c1-8); B=$(md5sum reports.py | cut -c1-8); S=$(md5sum supervisor.py | cut -c1-8)
echo "now: nightlive $A reports $B supervisor $S"
if [ "$A" = "90a49885" ] && [ "$B" = "38bdc61e" ] && [ "$S" = "e2f08e9e" ]; then echo "already installed"; exit 0; fi
[ "$A" = "344c858d" ] || [ "$A" = "2ba64af8" ] || { echo "REFUSED: nightlive.py differs from the tested copy - nothing changed"; exit 1; }
[ "$B" = "34c0d069" ] || [ "$B" = "38bdc61e" ] || { echo "REFUSED: reports.py differs from the tested copy - nothing changed"; exit 1; }
[ "$S" = "37f6dd95" ] || [ "$S" = "909d2fa5" ] || [ "$S" = "e2f08e9e" ] || { echo "REFUSED: supervisor.py differs from the tested copy - nothing changed"; exit 1; }
for f in nightlive.py reports.py supervisor.py selftest_supervisor.py; do cp $f $f.bak1210s3637; done
restore() { for f in nightlive.py reports.py supervisor.py selftest_supervisor.py; do cp $f.bak1210s3637 $f; done; rm -f nightq24.py selftest_q24.py selftest_nosale.py state/night_q24.json; echo "RESTORED the old files - nothing changed"; exit 1; }
for f in nightlive.py reports.py supervisor.py nightq24.py selftest_supervisor.py selftest_nosale.py selftest_q24.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f || restore; done
[ "$(md5sum nightlive.py | cut -c1-8)" = "90a49885" ] && [ "$(md5sum reports.py | cut -c1-8)" = "38bdc61e" ] && [ "$(md5sum supervisor.py | cut -c1-8)" = "e2f08e9e" ] && [ "$(md5sum nightq24.py | cut -c1-8)" = "b1c67239" ] || { echo "downloaded files differ from the tested copies"; restore; }
./venv/bin/python -m py_compile nightlive.py reports.py supervisor.py nightq24.py || restore
echo '{"on": true}' > state/night_q24.json
for t in selftest_q24 selftest_nosale selftest_supervisor selftest_v7 selftest_touch selftest_l3 selftest_pair selftest_oppfirst_live selftest_oppfirst selftest_npair selftest_estop selftest_killv7 selftest_edgehook selftest_namedcut selftest_cut selftest_reports selftest_exitcheap selftest_retrylimit selftest_behmon; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; tail -n 12 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-70)"; fi
done
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
md5sum nightlive.py reports.py supervisor.py nightq24.py | cut -c1-12
cat state/night_q24.json
echo "S36+S37 INSTALL DONE"
