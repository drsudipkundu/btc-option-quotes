#!/bin/bash
# 21-Dec-2026: Binance + Delta book recorder on one clock (study: does Binance lead Delta?). Public data only: no .env, no keys, no orders.
# Does not patch or restart any bot. Low priority, capped at 25 % of one processor and 100 MB memory. Refuses 22:30-02:45 IST.
# Tests both live feeds for 40 s first; installs nothing if the test fails.
# Remove: sudo systemctl disable --now bnbook-recorder ; crontab -l | grep -v bnbook_sync | crontab -
set -eo pipefail
REF=${1:-main}; R=$HOME/deltabot/recorder; PY=$HOME/deltabot/venv/bin/python
HM=$((10#$(TZ=Asia/Kolkata date +%H%M)))
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 245 ]; then echo "REFUSED: not between 22:30 and 02:45 IST"; exit 1; fi
FREE=$(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo)
[ "$FREE" -ge 200 ] || { echo "REFUSED: only $FREE MB memory free, 200 needed to stay clear of the live seller"; exit 1; }
$PY -c "import websocket" || { echo "REFUSED: websocket-client missing in venv"; exit 1; }
mkdir -p $R ~/deltabot/bnbook ~/deltabot/logs; T=$(mktemp -d)
for f in bnbook_recorder.py bnbook_sync.sh; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $T/$f; done
[ "$(md5sum $T/bnbook_recorder.py | cut -c1-8)" = "a3dff791" ] && [ "$(md5sum $T/bnbook_sync.sh | cut -c1-8)" = "feecc232" ] || { echo "REFUSED: files differ from the tested copy"; exit 1; }
nice -n 15 $PY $T/bnbook_recorder.py test 40 2>&1 || { echo "Live test failed - nothing installed"; exit 1; }
cp $T/bnbook_recorder.py $T/bnbook_sync.sh $R/; rm -rf $T
sudo tee /etc/systemd/system/bnbook-recorder.service >/dev/null <<UNIT
[Unit]
Description=Binance + Delta BTC book recorder (public data, study only)
After=network-online.target
[Service]
User=$USER
ExecStart=$PY $R/bnbook_recorder.py run
Restart=always
RestartSec=30
Nice=15
CPUQuota=25%
MemoryMax=100M
OOMScoreAdjust=900
[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl daemon-reload
sudo systemctl enable bnbook-recorder; sudo systemctl restart bnbook-recorder
{ crontab -l 2>/dev/null | grep -v bnbook_sync || true; echo "40 18 * * * bash $R/bnbook_sync.sh"; } | crontab -
sleep 70
systemctl is-active bnbook-recorder
ls -la ~/deltabot/bnbook | tail -3
echo "nightlive: $(systemctl is-active nightlive) | memory free $(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo) MB"
