#!/bin/bash
# 13-Dec-2026 (Sudip 09:41): STAGE 46 - Delta maintenance watcher (automatic skip of a night sale whose 23:30-17:30 trade
#  touches a maintenance window, auto resume after; warning only if a position is open) + READ-ONLY probe through the window.
#  New files only (maintwatch.py, maintprobe.py, selftest_maint.py) + 2 cron lines. The night seller is NOT changed or restarted.
#  The 14-Dec 01:00-02:00 IST window Sudip saw in the Delta app is also written as a manual window (in case the feed snapshot
#  does not carry it). Refuses 22:30-01:00 IST.
set -e
REF=${1:-main}
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
for f in maintwatch.py maintprobe.py selftest_maint.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f; done
./venv/bin/python -c "import websocket" 2>/dev/null || ./venv/bin/python -c "import websockets" 2>/dev/null || ./venv/bin/pip install -q websocket-client
./venv/bin/python -c "import websocket" 2>/dev/null && echo "websocket-client ok" || echo "using websockets"
./venv/bin/python selftest_maint.py > logs/selftest_maint.txt 2>&1 || { echo "SELFTEST FAILED"; tail -5 logs/selftest_maint.txt; rm -f maintwatch.py maintprobe.py; exit 1; }
echo "selftest_maint: $(tail -n 1 logs/selftest_maint.txt)"
[ -f state/maint_manual.json ] || echo '{"windows": [["2026-12-14T01:00+05:30", "2026-12-14T02:00+05:30"]]}' > state/maint_manual.json
echo "manual windows: $(cat state/maint_manual.json)"
echo "== dry run now (what Delta's feed says, what it would do)"
timeout 60 ./venv/bin/python maintwatch.py --dry 2>&1 | cut -c1-1600
( crontab -l 2>/dev/null | grep -v 'maintwatch-s46' | grep -v 'maintprobe-s46' ; \
  echo '*/5 * * * * cd /home/ubuntu/deltabot && timeout 120 ./venv/bin/python maintwatch.py >> logs/maintwatch.log 2>&1 # maintwatch-s46' ; \
  echo '* * * * * cd /home/ubuntu/deltabot && timeout 55 ./venv/bin/python maintprobe.py >> logs/maintprobe.log 2>&1 # maintprobe-s46' ) | crontab -
echo "cron lines: $(crontab -l | grep -c -- '-s46')"
timeout 60 ./venv/bin/python maintprobe.py --now && echo "probe test row: $(tail -n 1 logs/maint_probe.csv | cut -c1-200)"
echo "S46 MAINT INSTALL DONE"
