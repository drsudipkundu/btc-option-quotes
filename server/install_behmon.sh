#!/bin/bash
# 9-Dec-2026 (Sudip): STAGE 33 - NIGHT BEHAVIOUR MONITOR (report + alarm only; public prices + the bot's own strike log; no account,
# no orders, no setting changed). Hourly cron records finished nights into logs/behaviour.csv; one line in the daily reports;
# Telegram alarm once when a reading goes beyond the 6.9-year history. Trading bots are not restarted. Safe at any hour.
set -e
REF=${1:-main}
cd ~/deltabot
for f in behmon.py selftest_behmon.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f; done
[ "$(md5sum behmon.py | cut -c1-8)" = "a49f197d" ] || { rm -f behmon.py; echo "downloaded file differs from the tested copy - not installed"; exit 1; }
./venv/bin/python selftest_behmon.py > logs/selftest_behmon.txt 2>&1 || { tail -n 12 logs/selftest_behmon.txt; rm -f behmon.py; echo "SELFTEST FAILED - not installed"; exit 1; }
tail -n 1 logs/selftest_behmon.txt
M=$(md5sum reports.py | cut -c1-8)
if [ "$M" = "ad67b0b8" ]; then
  cp reports.py reports.py.bak1209bm
  curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/reports_behmon.py -o reports.py.new
  if [ "$(md5sum reports.py.new | cut -c1-8)" = "34c0d069" ] && ./venv/bin/python -m py_compile reports.py.new; then
    mv reports.py.new reports.py
    ./venv/bin/python selftest_reports.py > logs/selftest_reports.txt 2>&1 || { cp reports.py.bak1209bm reports.py; echo "reports self-test failed - old report kept"; }
    echo "report line: added"
  else rm -f reports.py.new; echo "report line: download check failed - old report kept"; fi
elif [ "$M" = "34c0d069" ]; then echo "report line: already added"
else echo "report line: NOT added (reports.py on the server is $M, not the tested ad67b0b8) - monitor still runs and alarms"; fi
( crontab -l 2>/dev/null | grep -v 'behmon-b1' ; echo '45 * * * * cd /home/ubuntu/deltabot && ./venv/bin/python behmon.py >> logs/behmon.log 2>&1 # behmon-b1' ) | crontab -
echo "cron: $(crontab -l | grep -c behmon-b1)"
echo "--- recording the finished live nights now:"
./venv/bin/python behmon.py | tail -n 5
./venv/bin/python behmon.py show
echo "BEHMON INSTALL DONE"
