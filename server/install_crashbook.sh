#!/bin/bash
# 21-Dec-2026 (Sudip 09:15): Delta option book recorded every 3 s while BTC moves sharply or nears a sold strike. Public data only:
# no .env, no keys, no orders. Reads (never writes) the seller's list of open legs. No bot patched or restarted.
# Tests the real option feed for 45 s first; installs nothing if it fails.  Refuses 22:30-02:45 IST.
# Remove: sudo systemctl disable --now crashbook-recorder
set -eo pipefail
ME=$(id -un); REF=${1:-main}; R=$HOME/deltabot/recorder; PY=$HOME/deltabot/venv/bin/python
HM=$((10#$(TZ=Asia/Kolkata date +%H%M)))
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 245 ]; then echo "REFUSED: not between 22:30 and 02:45 IST"; exit 1; fi
FREE=$(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo)
[ "$FREE" -ge 200 ] || { echo "REFUSED: only $FREE MB memory free, 200 needed to stay clear of the live seller"; exit 1; }
mkdir -p $R ~/deltabot/crashbook ~/deltabot/logs; T=$(mktemp -d)
for f in crashbook_recorder.py bnbook_sync.sh; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $T/$f; done
[ "$(md5sum $T/crashbook_recorder.py | cut -c1-8)" = "02025da5" ] && [ "$(md5sum $T/bnbook_sync.sh | cut -c1-8)" = "3b0a6356" ] || { echo "REFUSED: files differ from the tested copy"; exit 1; }
nice -n 15 $PY $T/crashbook_recorder.py test 45 2>&1 || { echo "Live test failed - nothing installed"; exit 1; }
cp $T/crashbook_recorder.py $T/bnbook_sync.sh $R/; rm -rf $T
sudo tee /etc/systemd/system/crashbook-recorder.service >/dev/null <<UNIT
[Unit]
Description=Delta BTC option book, fast while BTC moves sharply (public data)
After=network-online.target
[Service]
User=$ME
Environment=HOME=$HOME
ExecStart=$PY $R/crashbook_recorder.py run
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
sudo systemctl enable crashbook-recorder 2>&1; sudo systemctl restart crashbook-recorder
{ crontab -l 2>/dev/null | grep -v bnbook_sync || true; echo "40 18 * * * bash $R/bnbook_sync.sh"; } | crontab -
sleep 20
echo "crashbook: $(systemctl is-active crashbook-recorder), user $(systemctl show -p User --value crashbook-recorder), restarts $(systemctl show -p NRestarts --value crashbook-recorder) | bnbook: $(systemctl is-active bnbook-recorder) | nightlive: $(systemctl is-active nightlive) | memory free $(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo) MB"
sudo journalctl -u crashbook-recorder -n 5 --no-pager -o cat || true
# look only: our other services installed with a blank user name (they would run as root and save under /root)
echo "services with a blank user:"
for u in $(grep -l deltabot /etc/systemd/system/*.service); do n=$(basename $u .service); [ -n "$(systemctl show -p User --value $n)" ] || echo "  $n $(systemctl is-active $n)"; done
echo "root's own deltabot folder:"; sudo ls -la /root/deltabot /root/deltabot/logs 2>/dev/null | tail -20 || true
[ "$(systemctl is-active crashbook-recorder)" = active ] || { echo FAILED; exit 1; }
echo "INSTALLED OK - it stays silent until BTC moves 1 % in 5 min, 2 % in 30 min, or comes within 0.5 % of a sold strike"
