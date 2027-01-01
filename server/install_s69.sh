#!/bin/bash
# 1-Jan-2027 (Sudip 10:51): STAGE 69, AUCTION WATCH. Adds one ALERT-ONLY script (auctionwatch.py, cron every minute). No bot file is
# changed, no bot is restarted, it has no order code. Self-test first. Refuses 22:30-02:45 IST.
# Undo: crontab -l | grep -v "# auctionwatch" | crontab -
set -e
REF=${1:-main}
cd ~/deltabot
HM=$((10#$(TZ=Asia/Kolkata date +%H%M)))
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 245 ]; then echo "REFUSED: not between 22:30 and 02:45 IST"; exit 1; fi
m() { md5sum $1 | cut -c1-8; }
for f in auctionwatch.py selftest_auctionwatch.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f.new || { echo "download failed"; exit 1; }; done
[ "$(m auctionwatch.py.new)" = "99052a2e" ] && [ "$(m selftest_auctionwatch.py.new)" = "0e968f7e" ] || { echo "a downloaded file differs from the tested copy"; exit 1; }
for f in auctionwatch.py selftest_auctionwatch.py; do mv $f.new $f; done
./venv/bin/python selftest_auctionwatch.py || { echo "SELF-TEST FAILED - nothing scheduled"; exit 1; }
OUT=$(./venv/bin/python auctionwatch.py --show 2>&1 | cut -c1-200 | head -n 30); echo "$OUT"
if echo "$OUT" | grep -q "auctionwatch error"; then echo "NOT SCHEDULED: the live look failed"; exit 1; fi
L="* * * * * cd $HOME/deltabot && $HOME/deltabot/venv/bin/python auctionwatch.py >> logs/auctionwatch.log 2>&1 # auctionwatch"
{ crontab -l 2>/dev/null | grep -v "# auctionwatch" || true; echo "$L"; } | crontab -
echo "cron lines: $(crontab -l | grep -c '# auctionwatch')"
./venv/bin/python -c "import auctionwatch as A; A.tg('AUCTION WATCH is ON: you get a message when a BTC strike of tonight appears in auction or is newly listed. Alert only.')"
echo "S69 INSTALL DONE"
