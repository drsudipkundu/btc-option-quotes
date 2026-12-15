#!/bin/bash
# 15-Dec-2026 19:40 (Sudip 19:35+19:39 threshold 5 of 30 or 2 in a row): STAGE 53-net-A - Delta API health gate.
# New files only (apiwatch.py, selftest_apiwatch.py) + 1 cron line (every minute). Can only SKIP a sale (pause),
# never orders. Night seller NOT changed or restarted. Refuses 22:30-01:00 IST.
set -e
REF=${1:-1b2673e}
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
for f in apiwatch.py selftest_apiwatch.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f; done
./venv/bin/python selftest_apiwatch.py > logs/selftest_apiwatch.txt 2>&1 || { echo "SELFTEST FAILED"; tail -5 logs/selftest_apiwatch.txt; rm -f apiwatch.py; exit 1; }
echo "selftest_apiwatch: $(tail -n 1 logs/selftest_apiwatch.txt)"
echo "== dry run now:"; timeout 50 ./venv/bin/python apiwatch.py --dry 2>&1 | tail -2
( crontab -l 2>/dev/null | grep -v 'apiwatch-s53' ; \
  echo '* * * * * cd /home/ubuntu/deltabot && timeout 50 ./venv/bin/python apiwatch.py >> logs/apiwatch.log 2>&1 # apiwatch-s53' ) | crontab -
echo "cron line: $(crontab -l | grep -c 'apiwatch-s53')"
echo "S53 APIWATCH v2 (5 of 30) INSTALL DONE"
