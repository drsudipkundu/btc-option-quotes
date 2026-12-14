#!/bin/bash
# 14-Dec-2026 (Sudip 13-Dec 18:19 "go for paper copy. Park it"): LAZYLOG - PAPER LOGGER for speed-triggered protection (lazy hedge).
#  READ-ONLY: public Delta prices + the live trade log (read only). No orders, no API key, no bot file changed, nothing restarted.
#  New files only (lazylog.py, selftest_lazylog.py) + 1 cron line (every minute; does nothing when no legs are open).
#  Output: ~/deltabot/lazylog/triggers.csv, outcomes.csv.  Refuses 22:30-01:00 IST and while sold legs are open.
set -e
REF=${1:-main}
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
for f in lazylog.py selftest_lazylog.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f; done
[ "$(md5sum lazylog.py | cut -c1-8)" = "88068d6c" ] || { rm -f lazylog.py; echo "downloaded file differs from the tested copy - not installed"; exit 1; }
./venv/bin/python selftest_lazylog.py > logs/selftest_lazylog.txt 2>&1 || { tail -n 8 logs/selftest_lazylog.txt; rm -f lazylog.py; echo "SELFTEST FAILED - not installed"; exit 1; }
echo "selftest: $(tail -n 1 logs/selftest_lazylog.txt)"
./venv/bin/python lazylog.py openlegs || { rm -f lazylog.py; echo "REFUSED: sold legs are open - send again when the night is closed"; exit 1; }
( crontab -l 2>/dev/null | grep -v 'lazylog-l1' ; echo '* * * * * cd /home/ubuntu/deltabot && timeout 55 ./venv/bin/python lazylog.py >> logs/lazylog.log 2>&1 # lazylog-l1' ) | crontab -
echo "cron: $(crontab -l | grep -c lazylog-l1)"
timeout 50 ./venv/bin/python lazylog.py && echo "first run ok (no open legs = nothing to log yet)"
./venv/bin/python lazylog.py report
echo "LAZYLOG INSTALL DONE"
