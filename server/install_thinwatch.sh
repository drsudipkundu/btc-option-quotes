#!/bin/bash
# 9-Dec-2026 (Sudip): STAGE 35 - THIN-LEG WATCH (information only). Reads state/night_nlive.json; for each sold option and its
# protection writes kept % = (sale - protection) / strike gap to logs/thin_leg.csv and one Telegram line "information only".
# No account access, no orders, no setting changed, trading bots not restarted. Safe at any hour.
set -e
REF=${1:-main}
cd ~/deltabot
for f in thinwatch.py selftest_thinwatch.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f; done
[ "$(md5sum thinwatch.py | cut -c1-8)" = "76b187e8" ] || { rm -f thinwatch.py; echo "downloaded file differs from the tested copy - not installed"; exit 1; }
./venv/bin/python selftest_thinwatch.py > logs/selftest_thinwatch.txt 2>&1 || { tail -n 12 logs/selftest_thinwatch.txt; rm -f thinwatch.py; echo "SELFTEST FAILED - not installed"; exit 1; }
tail -n 1 logs/selftest_thinwatch.txt
( crontab -l 2>/dev/null | grep -v 'thinwatch-t1' ; echo '*/5 * * * * cd /home/ubuntu/deltabot && ./venv/bin/python thinwatch.py >> logs/thinwatch.log 2>&1 # thinwatch-t1' ) | crontab -
echo "cron: $(crontab -l | grep -c thinwatch-t1)"
echo "--- pairs in the current night file now:"
./venv/bin/python thinwatch.py | tail -n 8
./venv/bin/python thinwatch.py show | tail -n 8
echo "THINWATCH INSTALL DONE"
