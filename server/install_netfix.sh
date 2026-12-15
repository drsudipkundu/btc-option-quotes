#!/bin/bash
# 15-Dec-2026 20:40 (Sudip 20:35 "today"): retry before alarm. ALERT SCRIPTS ONLY - the night seller is NOT changed or restarted.
#  watchdog.py: Delta check tried 3 times in 15 s before alarm; clock alarm only if off twice on clean answers.
#  supervisor.py: positions read retried 3 times; S2-read alarm only after 3 failed checks in a row.
# Refuses 22:30-01:00 IST, if night legs are open, or if the server copies differ from the known versions.
set -e
REF=${1:-b2b9e8f}
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
./venv/bin/python -c "import json,sys;n=json.load(open('state/night_nlive.json'));sys.exit(1 if any(not l.get('closed') for l in n.get('legs',[])) else 0)" || { echo "REFUSED: night legs open"; exit 1; }
[ "$(md5sum < watchdog.py | cut -c1-32)" = "fdcf4ba175ebedddc79024efc492da7b" ] || { echo "REFUSED: server watchdog.py is not the known version"; exit 1; }
[ "$(md5sum < supervisor.py | cut -c1-32)" = "cb474e5685f386e20a01da2f5441e57b" ] || { echo "REFUSED: server supervisor.py is not the known version"; exit 1; }
mkdir -p backup; cp watchdog.py backup/watchdog.py.bak1215; cp supervisor.py backup/supervisor.py.bak1215
for f in watchdog.py supervisor.py selftest_netfix.py selftest_supervisor.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o /tmp/nf_$f; done
cp /tmp/nf_selftest_netfix.py selftest_netfix.py
cp /tmp/nf_watchdog.py watchdog.py; cp /tmp/nf_supervisor.py supervisor.py; cp /tmp/nf_selftest_supervisor.py selftest_supervisor.py
ok=1
timeout 120 ./venv/bin/python selftest_netfix.py > logs/selftest_netfix.txt 2>&1 || ok=0
timeout 120 ./venv/bin/python selftest_supervisor.py > logs/selftest_supervisor.txt 2>&1 || ok=0
if [ $ok = 0 ]; then cp backup/watchdog.py.bak1215 watchdog.py; cp backup/supervisor.py.bak1215 supervisor.py; echo "SELFTEST FAILED - old versions put back"; tail -3 logs/selftest_netfix.txt logs/selftest_supervisor.txt; exit 1; fi
echo "selftest_netfix: $(tail -n 1 logs/selftest_netfix.txt) | selftest_supervisor: $(tail -n 1 logs/selftest_supervisor.txt)"
sudo systemctl restart watchdog; sleep 3
echo "watchdog: $(systemctl is-active watchdog) | nightlive (untouched): $(systemctl is-active nightlive)"
echo "md5 now: $(md5sum watchdog.py supervisor.py | cut -c1-12 | tr '\n' ' ')"
echo "NETFIX INSTALL DONE"
