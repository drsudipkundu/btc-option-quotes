#!/bin/bash
# 6-Dec-2026: supervisor (second safety layer), REPORT-ONLY: GET requests only, never an order. Cron every minute.
# Safe at any hour, bot untouched. Self-test first; nothing is added if it fails.
set -e
REF=${1:-main}
cd ~/deltabot
for f in supervisor.py selftest_supervisor.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f; done
./venv/bin/python selftest_supervisor.py > logs/selftest_supervisor.txt 2>&1 || { tail -n 12 logs/selftest_supervisor.txt; rm -f supervisor.py; echo "SELFTEST FAILED - not installed"; exit 1; }
tail -n 1 logs/selftest_supervisor.txt
[ -f state/supervisor_cfg.json ] || echo '{"on": true, "mode": "report"}' > state/supervisor_cfg.json
( crontab -l 2>/dev/null | grep -v 'supervisor-s1' ; echo '* * * * * cd /home/ubuntu/deltabot && ./venv/bin/python supervisor.py >> logs/supervisor.log 2>&1 # supervisor-s1' ) | crontab -
crontab -l | grep -c supervisor-s1
./venv/bin/python supervisor.py --show | head -c 1500
./venv/bin/python supervisor.py --test
echo "nightlive: $(systemctl is-active nightlive)"
echo "SUPERVISOR INSTALL DONE (report-only)"
