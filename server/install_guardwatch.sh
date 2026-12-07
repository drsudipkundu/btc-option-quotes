#!/bin/bash
# 7-Dec-2026: live position GUARD as its own program (cron every 10 min), beside nightbot's copy for now.
# Read-only (GET), same guard_state.json so no double messages. Safe at any hour; trading bots untouched.
set -e
REF=${1:-main}
cd ~/deltabot
for f in guardwatch.py selftest_guardwatch.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f; done
./venv/bin/python selftest_guardwatch.py > logs/selftest_guardwatch.txt 2>&1 || { tail -n 12 logs/selftest_guardwatch.txt; rm -f guardwatch.py; echo "SELFTEST FAILED - not installed"; exit 1; }
tail -n 1 logs/selftest_guardwatch.txt
( crontab -l 2>/dev/null | grep -v 'guardwatch-g1' ; echo '*/10 * * * * cd /home/ubuntu/deltabot && ./venv/bin/python guardwatch.py >> logs/guardwatch.log 2>&1 # guardwatch-g1' ) | crontab -
crontab -l | grep -c guardwatch-g1
./venv/bin/python guardwatch.py --show
cat state/guard_state.json 2>/dev/null | head -c 400; echo
echo "nightlive: $(systemctl is-active nightlive)  nightbot: $(systemctl is-active nightbot)"
echo "GUARDWATCH INSTALL DONE"
