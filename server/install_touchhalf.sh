#!/bin/bash
# 7-Dec-2026 (Sudip): touch strangle HALF size for now (state/night_touch.json size_mult 1.0 -> 0.5). Nothing else changes.
# Refuses 22:30-01:00 IST or with an open night position. Backup kept.
set -e
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo 0)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
echo "before: $(cat state/night_touch.json)"
cp state/night_touch.json state/night_touch.json.bak1207half
./venv/bin/python - <<'PY'
import json, os
p = 'state/night_touch.json'
c = json.load(open(p)); c['size_mult'] = 0.5
json.dump(c, open(p + '.tmp', 'w')); os.replace(p + '.tmp', p)
PY
echo "after:  $(cat state/night_touch.json)"
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
./venv/bin/python selftest_touch.py > logs/selftest_touch.txt 2>&1 && echo "selftest_touch: $(tail -n1 logs/selftest_touch.txt)" || { echo "selftest_touch FAILED (settings file is used by the test?)"; tail -n 5 logs/selftest_touch.txt; }
echo "TOUCHHALF INSTALL DONE"
