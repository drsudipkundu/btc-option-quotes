#!/bin/bash
# 6-Dec-2026: exchange stop on Delta while a sold option is unprotected (estop_live.py), hooked into nightlive.
# Refuses 22:30-01:00 IST or with an open night position. Self-tests first; restores the backup on any failure.
set -e
REF=${1:-main}
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo 0)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
echo "--- v6 paper exchange-stop record so far (last 25 lines):"
tail -n 25 ~/deltabot_v6/logs/estop_paper.csv 2>/dev/null || echo "(no v6 paper record)"
echo "---"
for f in estop_live.py install_estop.py selftest_estop.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f; done
md5sum nightlive.py | cut -c1-12
cp nightlive.py nightlive.py.bak1206e
restore() { cp nightlive.py.bak1206e nightlive.py; rm -f estop_live.py; echo "RESTORED the backup - nothing changed"; exit 1; }
./venv/bin/python install_estop.py || restore
./venv/bin/python -m py_compile nightlive.py estop_live.py || restore
for t in selftest_estop selftest_npair selftest_namedcut selftest_v7 selftest_touch selftest_oppfirst selftest_oppfirst_live selftest_cut selftest_reports; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; tail -n 12 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
[ -f state/night_estop.json ] || echo '{"on": true, "beyond_pct": 0.5, "limx": 1.5, "min_x": 3.0, "every_s": 60}' > state/night_estop.json
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
tail -n 2 logs/nightlive.log | cut -c1-200
md5sum nightlive.py estop_live.py | cut -c1-12
echo "ESTOP INSTALL DONE"
