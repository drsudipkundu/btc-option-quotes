#!/bin/bash
# 28-Dec-2026 (Sudip "Yes"): watch the NSE server from here. New files only (nsewatch.py, selftest_nsewatch.py) + 1 cron line (every 2 min).
# Reads ONE public page, sends Telegram. No BTC bot is read, changed or restarted. No order code. Refuses 22:30-01:00 IST.
# Undo: crontab -l | grep -v nsewatch-s1 | crontab -
set -e
REF=${1:-main}
cd ~/deltabot
HM=$((10#$(TZ=Asia/Kolkata date +%H%M)))
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
for f in nsewatch.py selftest_nsewatch.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f; done
nice ./venv/bin/python selftest_nsewatch.py > logs/selftest_nsewatch.txt 2>&1 || { echo "SELFTEST FAILED"; tail -5 logs/selftest_nsewatch.txt; rm -f nsewatch.py selftest_nsewatch.py; exit 1; }
tail -n 1 logs/selftest_nsewatch.txt
crontab -l > state/crontab_before_nsewatch.txt
N0=$(grep -vc 'nsewatch-s1' state/crontab_before_nsewatch.txt || true)
( grep -v 'nsewatch-s1' state/crontab_before_nsewatch.txt || true
  echo '*/2 8-15 * * 1-5 cd /home/ubuntu/deltabot && flock -n /tmp/nsewatch.lock timeout 100 nice ./venv/bin/python nsewatch.py >> logs/nsewatch.log 2>&1 # nsewatch-s1' ) > state/crontab_new.txt
crontab state/crontab_new.txt; rm -f state/crontab_new.txt
N1=$(crontab -l | grep -vc 'nsewatch-s1' || true)
if [ "$N0" != "$N1" ]; then crontab state/crontab_before_nsewatch.txt; echo "timetable check failed - RESTORED"; exit 1; fi
echo "timetable: other lines unchanged ($N1), nsewatch lines $(crontab -l | grep -c 'nsewatch-s1')"
if [ -s state/nsewatch_url.txt ]; then echo "address: already known"
elif timeout 60 rclone lsf gdrive:delta_bot_server/nse_watch/address.txt 2>/dev/null | grep -q address; then echo "address file is on Drive"
elif printf 'PUT-ADDRESS-HERE' | timeout 60 rclone rcat gdrive:delta_bot_server/nse_watch/address.txt 2>/dev/null; then echo "empty address file made on Drive - Claude fills it in"
else echo "NOTE: address file could not be made on Drive - tell Claude"; fi
echo "NSE WATCH INSTALL DONE"
