#!/bin/bash
# 2-Jan-2027 (Sudip 07:33 "Prepare that install"): STAGE 72, AUCTION WATCH third message. After 25 minutes in auction one more alert with a
# fresh fair price and limits. Only the alert script changes; no bot file, no restart, no order code, cron line unchanged.
# Refuses 22:30-02:45 IST. Undo: cp state/bak_s72/auctionwatch.py . ; or state/auctionwatch_cfg.json {"pre_min": 0}
set -e
REF=${1:-main}
cd ~/deltabot
HM=$((10#$(TZ=Asia/Kolkata date +%H%M)))
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 245 ]; then echo "REFUSED: not between 22:30 and 02:45 IST"; exit 1; fi
m() { md5sum $1 | cut -c1-8; }
[ "$(m auctionwatch.py)" = "99052a2e" ] || [ "$(m auctionwatch.py)" = "28feff17" ] || { echo "REFUSED: installed auctionwatch.py is not the expected copy"; exit 1; }
for f in auctionwatch.py selftest_auctionwatch.py; do curl -fsSL --max-time 60 https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f.new || { echo "download failed"; exit 1; }; done
[ "$(m auctionwatch.py.new)" = "28feff17" ] && [ "$(m selftest_auctionwatch.py.new)" = "b140c312" ] || { echo "a downloaded file differs from the tested copy"; exit 1; }
D=$(mktemp -d); cp auctionwatch.py.new $D/auctionwatch.py; cp selftest_auctionwatch.py.new $D/selftest_auctionwatch.py
timeout 60 ./venv/bin/python $D/selftest_auctionwatch.py || { echo "SELF-TEST FAILED - nothing changed"; exit 1; }
cp auctionwatch.py.new $D/auctionwatch_new.py
OUT=$(cd $D && BOT_HOME=$HOME/deltabot timeout 90 $HOME/deltabot/venv/bin/python auctionwatch_new.py --show 2>&1 | cut -c1-200 | head -n 30); echo "$OUT"
echo "$OUT" | grep -q "strikes seen" || { echo "live look failed - nothing changed"; exit 1; }
mkdir -p state/bak_s72; [ -f state/bak_s72/auctionwatch.py ] || cp auctionwatch.py state/bak_s72/
mv auctionwatch.py.new auctionwatch.py; mv selftest_auctionwatch.py.new selftest_auctionwatch.py
echo "S72 INSTALL DONE"
