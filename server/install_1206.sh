#!/bin/bash
# 6-Dec-2026: no-profit pair rule (npair.py, wait till 02:30), same-option netting, named /cut (/cut C-BTC-49200 all), report worst-case fix.
# Refuses 22:30-01:00 IST or with an open night position. Self-tests first; restores the backups on any failure. Restarts nightlive + nightv6.
set -e
REF=${1:-main}
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo 0)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
for f in npair.py install_1206.py selftest_npair.py selftest_namedcut.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f; done
md5sum nightlive.py letterbox.py reports.py | cut -c1-12
./venv/bin/python install_1206.py
restore() { for f in nightlive letterbox reports; do [ -f $f.py.bak1206 ] && cp $f.py.bak1206 $f.py; done; rm -f state/night_npair.json; echo "RESTORED the backups - nothing changed"; exit 1; }
./venv/bin/python -m py_compile nightlive.py letterbox.py reports.py npair.py || restore
for t in selftest_npair selftest_namedcut selftest_v7 selftest_touch selftest_oppfirst selftest_oppfirst_live selftest_cut selftest_reports; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; tail -n 12 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
tail -n 1 logs/nightlive.log | cut -c1-200
md5sum nightlive.py letterbox.py reports.py npair.py | cut -c1-12
echo "1206 INSTALL DONE"
