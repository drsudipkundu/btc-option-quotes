#!/bin/bash
# 7-Dec-2026: EDGE GAUGE, watch-only (public data, no account, no orders). Cron; measures once a night 23:26-23:29 IST.
# Independent of the trading bots (nothing restarted). Safe at any hour.
set -e
REF=${1:-main}
cd ~/deltabot
for f in edgegauge.py selftest_edgegauge.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f; done
./venv/bin/python selftest_edgegauge.py > logs/selftest_edgegauge.txt 2>&1 || { tail -n 12 logs/selftest_edgegauge.txt; rm -f edgegauge.py; echo "SELFTEST FAILED - not installed"; exit 1; }
tail -n 1 logs/selftest_edgegauge.txt
( crontab -l 2>/dev/null | grep -v 'edgegauge-e1' ; echo '26-29 * * * * cd /home/ubuntu/deltabot && ./venv/bin/python edgegauge.py >> logs/edgegauge.log 2>&1 # edgegauge-e1' ) | crontab -
crontab -l | grep -c edgegauge-e1
echo "--- gauge right now (test reading, nothing sent):"
./venv/bin/python edgegauge.py --now
echo "nightlive: $(systemctl is-active nightlive)"
echo "EDGEGAUGE INSTALL DONE"
