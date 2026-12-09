#!/bin/bash
# 9-Dec-2026 (Sudip): STAGE 32 - EXIT INSTEAD OF PROTECT (rule 1). exitcheap.py + 7 lines in nightlive.py (_wing_retry only).
#  A sold option with NO protection, at the protection retry: if buying it back costs no more than the protection (ratio 1.0),
#  buy it back instead. No exit just because protection cannot be bought (Sudip: BTC usually comes back).
#  Switch state/night_exitcheap.json {"on": true, "ratio": 1.0}  (installed ON).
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
if [ "$M" = "344c858d" ] && [ -f exitcheap.py ]; then echo "already installed - switch: $(cat state/night_exitcheap.json 2>/dev/null)"; exit 0; fi
if [ "$M" != "2f28e7f7" ]; then echo "REFUSED: nightlive.py on the server differs from the tested copy (2f28e7f7) - nothing changed"; exit 1; fi
cp nightlive.py nightlive.py.bak1209xc
restore() { cp nightlive.py.bak1209xc nightlive.py; rm -f exitcheap.py selftest_exitcheap.py; echo "RESTORED the old file - nothing changed"; exit 1; }
[ -f state/night_exitcheap.json ] || echo '{"on": true, "ratio": 1.0}' > state/night_exitcheap.json
for f in nightlive.py exitcheap.py selftest_exitcheap.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f || restore; done
[ "$(md5sum nightlive.py | cut -c1-8)" = "344c858d" ] && [ "$(md5sum exitcheap.py | cut -c1-8)" = "5c3ce3c2" ] || { echo "downloaded files differ from the tested copies"; restore; }
./venv/bin/python -m py_compile nightlive.py exitcheap.py || restore
for t in selftest_exitcheap selftest_retrylimit selftest_l3 selftest_touch selftest_pair selftest_oppfirst_live selftest_oppfirst selftest_v7 selftest_npair selftest_estop selftest_killv7 selftest_edgehook selftest_namedcut selftest_cut selftest_reports; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; tail -n 12 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
echo "exit-instead-of-protect switch: $(cat state/night_exitcheap.json)"
md5sum nightlive.py exitcheap.py | cut -c1-12
echo "EXITCHEAP INSTALL DONE"
