#!/bin/bash
# 7-Dec-2026: /killv7 kill switch + fast Telegram listener (tgfast.service). Patches nightlive.py and nightwatch.py.
# Refuses 22:30-01:00 IST or with an open night position. Self-tests first; restores the backups on any failure.
# Also prints a read-only memory report (which programs use the server's 1 GB).
set -e
REF=${1:-main}
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo 0)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
echo "--- MEMORY REPORT (read-only)"; free -m; echo; ps -eo rss,etime,args --sort=-rss | head -n 16 | cut -c1-150; echo; swapon --show || true; echo "---"
for f in tgfast.py install_killv7.py selftest_killv7.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f; done
md5sum nightlive.py nightwatch.py | cut -c1-12
cp nightlive.py nightlive.py.bak1207k; cp nightwatch.py nightwatch.py.bak1207k
restore() { cp nightlive.py.bak1207k nightlive.py; cp nightwatch.py.bak1207k nightwatch.py; rm -f tgfast.py; echo "RESTORED the backups - nothing changed"; exit 1; }
./venv/bin/python install_killv7.py || restore
./venv/bin/python -m py_compile nightlive.py nightwatch.py tgfast.py || restore
./venv/bin/python tgfast.py --test || restore
for t in selftest_killv7 selftest_estop selftest_npair selftest_namedcut selftest_v7 selftest_touch selftest_oppfirst selftest_oppfirst_live selftest_cut selftest_reports selftest_tgplus; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; tail -n 12 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
# swap file (spare memory on disk) - Sudip OK 7-Dec; skipped if one exists or the disk is short
if ! swapon --show | grep -q /swapfile; then
  FREE_GB=$(df -BG --output=avail / | tail -1 | tr -dc 0-9)
  SZ=2G; [ "$FREE_GB" -lt 8 ] && SZ=1G
  if [ "$FREE_GB" -ge 4 ]; then
    sudo fallocate -l $SZ /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile >/dev/null && sudo swapon /swapfile
    grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
    sudo sysctl -q vm.swappiness=10; grep -q '^vm.swappiness' /etc/sysctl.conf || echo 'vm.swappiness=10' | sudo tee -a /etc/sysctl.conf >/dev/null
    echo "swap added: $SZ"
  else echo "swap NOT added: only ${FREE_GB} GB disk free"; fi
fi
swapon --show; free -m | head -3
sudo tee /etc/systemd/system/tgfast.service > /dev/null <<'UNIT'
[Unit]
Description=Fast Telegram listener + /killv7 kill switch (night sell)
After=network-online.target
Wants=network-online.target

[Service]
User=ubuntu
WorkingDirectory=/home/ubuntu/deltabot
ExecStart=/home/ubuntu/deltabot/venv/bin/python /home/ubuntu/deltabot/tgfast.py
Restart=always
RestartSec=5
StandardOutput=append:/home/ubuntu/deltabot/logs/tgfast.log
StandardError=append:/home/ubuntu/deltabot/logs/tgfast.log

[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl daemon-reload
sudo systemctl enable --now tgfast
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)  tgfast: $(systemctl is-active tgfast)"
md5sum nightlive.py nightwatch.py tgfast.py | cut -c1-12
./venv/bin/python -c "import tgfast; tgfast.send('Kill switch installed: /killv7 stops sales and buys back everything at once (no confirm). /exit is unchanged. Other commands work as before.')"
echo "KILLV7 INSTALL DONE"
