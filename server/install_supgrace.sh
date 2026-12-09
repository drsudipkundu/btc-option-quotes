#!/bin/bash
# 9-Dec-2026 (Sudip): supervisor S1 5-minute grace (no "frozen" alarm in the first 5 min after a sale). Report-only supervisor,
# no orders; trading bots untouched. Safe at any hour. Restores the old file if its self-test fails.
set -e
REF=${1:-main}
cd ~/deltabot
M=$(md5sum supervisor.py | cut -c1-8); echo "supervisor.py now: $M"
if [ "$M" = "909d2fa5" ]; then echo "already installed"; exit 0; fi
[ "$M" = "37f6dd95" ] || { echo "REFUSED: supervisor.py differs from the tested copy (37f6dd95) - nothing changed"; exit 1; }
cp supervisor.py supervisor.py.bak1209g; cp selftest_supervisor.py selftest_supervisor.py.bak1209g
for f in supervisor.py selftest_supervisor.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f; done
restore() { cp supervisor.py.bak1209g supervisor.py; cp selftest_supervisor.py.bak1209g selftest_supervisor.py; echo "RESTORED - nothing changed"; exit 1; }
[ "$(md5sum supervisor.py | cut -c1-8)" = "909d2fa5" ] || { echo "download differs"; restore; }
./venv/bin/python selftest_supervisor.py > logs/selftest_supervisor.txt 2>&1 || { tail -n 8 logs/selftest_supervisor.txt; restore; }
tail -n 1 logs/selftest_supervisor.txt
echo "SUPERVISOR GRACE INSTALL DONE"
