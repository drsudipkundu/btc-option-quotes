#!/bin/bash
# 10-Dec-2026 (Sudip): STAGE 37 - quiet-day rule with EITHER window, size by today's rule.
#  A night that today's rule (previous UTC day) skips may still be sold if the LAST 24 HOURS up to the sale check
#  pass the same test (move >= 0.5 % or range >= HV14 x 0.063). Such a night is always sold at QUIET size (1x).
#  Switch: state/night_q24.json {"on": true}. 7-yr test: +4.3 % profit, worst/drawdown/open loss unchanged.
# Needs stage 36 installed first. Refuses 22:30-01:00 IST or with an open night position. Restores on any failure.
set -e
REF=${1:-main}
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo 0)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
A=$(md5sum nightlive.py | cut -c1-8)
echo "now: nightlive $A"
if [ "$A" = "90a49885" ]; then echo "already installed"; exit 0; fi
[ "$A" = "2ba64af8" ] || { echo "REFUSED: stage 36 not installed yet (nightlive $A, needs 2ba64af8) - nothing changed"; exit 1; }
cp nightlive.py nightlive.py.bak1210s37
restore() { cp nightlive.py.bak1210s37 nightlive.py; rm -f nightq24.py selftest_q24.py state/night_q24.json; echo "RESTORED the old files - nothing changed"; exit 1; }
for f in nightlive.py nightq24.py selftest_q24.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f || restore; done
[ "$(md5sum nightlive.py | cut -c1-8)" = "90a49885" ] && [ "$(md5sum nightq24.py | cut -c1-8)" = "b1c67239" ] || { echo "downloaded files differ from the tested copies"; restore; }
./venv/bin/python -m py_compile nightlive.py nightq24.py || restore
echo '{"on": true}' > state/night_q24.json
for t in selftest_q24 selftest_nosale selftest_supervisor selftest_v7 selftest_touch selftest_l3 selftest_pair selftest_oppfirst_live selftest_oppfirst selftest_npair selftest_estop selftest_killv7 selftest_edgehook selftest_namedcut selftest_cut selftest_reports selftest_exitcheap selftest_retrylimit selftest_behmon; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; tail -n 12 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-70)"; fi
done
sudo systemctl restart nightlive
sleep 8
echo "nightlive: $(systemctl is-active nightlive)"
md5sum nightlive.py nightq24.py | cut -c1-12
cat state/night_q24.json
echo "S37 INSTALL DONE"
