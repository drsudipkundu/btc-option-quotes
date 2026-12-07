#!/bin/bash
# 7-Dec-2026 (Sudip): stop the chart/control page (ui.service, ~95 MB) to save memory; keep everything to start it again later.
# 1) packs the page's files + service file (+ web proxy config if present) and mails them (base64) for the Drive copy;
# 2) stops and disables ui.service (the watchdog then stops checking it). Trading bots are not touched.
# Start again later: sudo systemctl enable --now ui   (or ask Claude: letterbox install_ui_on.sh)
set -e
cd ~/deltabot
D=$(TZ=Asia/Kolkata date +%Y%m%d_%H%M)
T=/tmp/ui_page_$D.tar.gz
EXTRA=""
for f in /etc/caddy/Caddyfile /etc/nginx/sites-enabled/default; do [ -f $f ] && EXTRA="$EXTRA $f"; done
tar czf $T ui.py chartpage.py control.py variants.py ordertest.py /etc/systemd/system/ui.service $EXTRA 2>/dev/null || tar czf $T ui.py chartpage.py /etc/systemd/system/ui.service
ls -l $T; md5sum ui.py chartpage.py | cut -c1-12
./venv/bin/python - "$T" "$D" <<'PY'
import sys, base64, os
from dotenv import load_dotenv
load_dotenv(os.path.expanduser("~/deltabot/.env"))
sys.path.insert(0, os.path.expanduser("~/deltabot"))
import bot as B
p, d = sys.argv[1], sys.argv[2]
b = base64.b64encode(open(p, "rb").read()).decode()
body = ("Chart/control page backup %s (%d bytes tar.gz) - to be copied to Google Drive delta_bot_server/ui_page_backup.\n"
        "Restore: unpack into ~/deltabot, copy ui.service to /etc/systemd/system, sudo systemctl enable --now ui\n"
        "=====B64 START ui_page_%s.tar.gz=====\n%s\n=====B64 END=====\n" % (d, os.path.getsize(p), d, "\n".join(b[i:i + 76] for i in range(0, len(b), 76))))
B.Notifier()._send_now("[DeltaBot] DRIVEBACKUP ui page %s" % d, body)
print("backup mailed")
PY
cp $T ~/deltabot/ui_page_backup_$D.tar.gz
sudo systemctl disable --now ui
sleep 2
echo "ui: $(systemctl is-active ui) / $(systemctl is-enabled ui)"
echo "nightlive: $(systemctl is-active nightlive)  tgfast: $(systemctl is-active tgfast)"
free -m | head -2
echo "UI OFF DONE"
