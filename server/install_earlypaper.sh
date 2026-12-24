#!/bin/bash
# 24-Dec-2026 (Sudip 15:48 "Deploy the paper copy"): EARLY TREND LEG, PAPER ONLY (earlypaper.py).
# READ-ONLY: GET requests for prices only; never an order, never a money move, never a setting change; the night bot is not touched
# or restarted. Adds ONE cron line (marker "# earlypaper", every 5 minutes; does nothing unless a night position is open).
# Rule watched: BTC touches a strike sold tonight and stays within 0.5 % of it for 30 minutes -> paper sale of one more option on that
# side (1.5 x expected move away, own protection 3 % beyond, half size), paper buy-back at 10 %, else closed 17:20.
# Log logs/earlypaper.csv; Telegram only when a paper leg is sold or closed.  Off: state/earlypaper_cfg.json {"on": false}
# Remove: crontab -l | grep -v "# earlypaper" | crontab -      Safe at any hour. Self-test first; nothing is scheduled if it fails.
set -e
REF=${1:-dd5d8f2}
cd ~/deltabot
for f in liveorders.py delta_api.py sizecalc.py nightwatch.py; do [ -f $f ] || { echo "$f missing - nothing done"; exit 1; }; done
for f in earlypaper.py selftest_earlypaper.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f.new; done
[ "$(md5sum earlypaper.py.new | cut -c1-8)" = "e693cf79" ] || { rm -f earlypaper.py.new selftest_earlypaper.py.new; echo "earlypaper.py differs from the tested copy - nothing done"; exit 1; }
mv earlypaper.py.new earlypaper.py; mv selftest_earlypaper.py.new selftest_earlypaper.py
./venv/bin/python -m py_compile earlypaper.py
./venv/bin/python selftest_earlypaper.py > logs/selftest_earlypaper.txt 2>&1 || { tail -n 15 logs/selftest_earlypaper.txt; echo "SELF-TEST FAILED - nothing scheduled"; exit 1; }
tail -n 2 logs/selftest_earlypaper.txt
echo "--- look now (read only, nothing saved):"
OUT=$(./venv/bin/python earlypaper.py --show 2>&1 | cut -c1-300 | tail -n 6); echo "$OUT"
echo "$OUT" | grep -q "earlypaper error" && { echo "THE LOOK FAILED - nothing scheduled"; exit 1; }
L="*/5 * * * * cd $HOME/deltabot && $HOME/deltabot/venv/bin/python earlypaper.py >> logs/earlypaper.log 2>&1 # earlypaper"
( crontab -l 2>/dev/null | grep -v "# earlypaper" ; echo "$L" ) | crontab -
echo "cron lines: $(crontab -l | grep -c '# earlypaper')"
echo "EARLYPAPER INSTALL DONE"
