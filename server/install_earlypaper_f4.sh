#!/bin/bash
# 26-Dec-2026 (Sudip 16:00 "Built it on paper"): earlypaper gets a second rule and switches to it - THE FIRST-4-HOURS TREND LEG, PAPER ONLY.
# Rule: the live bot's own tail trigger fires on a side with 14 hours or more left (up to about 03:30 IST) -> paper sale of one more option
# on that side (1.0 x expected move away, own protection 2.5 % beyond costing at most half, FULL sold quantity of that side),
# paper buy-back at 10 %, else closed 17:20. The old rule (touch + stay 30 minutes, half size) stays in the file: "rule": "stay".
# READ-ONLY: GET requests for prices only; never an order, never a money move; the night bot is not touched or restarted.
# Cron line "# earlypaper" (every 5 minutes) is kept as it is. Off: state/earlypaper_cfg.json {"on": false}. Safe at any hour.
# Self-tests first; the old file is put back if anything fails.
set -e
REF=${1:-main}
cd ~/deltabot
[ -f earlypaper.py ] || { echo "earlypaper.py is not installed - nothing done"; exit 1; }
cp -p earlypaper.py earlypaper.py.bak1226f4
back() { cp -p earlypaper.py.bak1226f4 earlypaper.py; rm -f earlypaper.py.new selftest_earlypaper.py.new selftest_earlypaper_f4.py.new; echo "OLD FILE PUT BACK - nothing changed"; exit 1; }
for f in earlypaper.py selftest_earlypaper.py selftest_earlypaper_f4.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f.new || back; done
[ "$(md5sum earlypaper.py.new | cut -c1-8)" = "d36be3aa" ] || { echo "earlypaper.py differs from the tested copy"; back; }
[ "$(md5sum selftest_earlypaper_f4.py.new | cut -c1-8)" = "767198e5" ] || { echo "selftest_earlypaper_f4.py differs from the tested copy"; back; }
mv earlypaper.py.new earlypaper.py; mv selftest_earlypaper.py.new selftest_earlypaper.py; mv selftest_earlypaper_f4.py.new selftest_earlypaper_f4.py
./venv/bin/python -m py_compile earlypaper.py || back
for t in selftest_earlypaper selftest_earlypaper_f4; do
  ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { tail -n 12 logs/$t.txt; echo "SELF-TEST $t FAILED"; back; }
  tail -n 1 logs/$t.txt
done
./venv/bin/python - <<'PY' || back
import json, os
p = 'state/earlypaper_cfg.json'
try: c = json.load(open(p))
except Exception: c = {}
c['rule'] = 'f4'
json.dump(c, open(p + '.tmp', 'w')); os.replace(p + '.tmp', p); print('earlypaper_cfg.json', open(p).read())
PY
echo "--- look now (read only, nothing saved):"
OUT=$(./venv/bin/python earlypaper.py --show 2>&1 | cut -c1-300 | tail -n 6); echo "$OUT"
echo "$OUT" | grep -q "earlypaper error" && { echo "THE LOOK FAILED"; back; }
echo "cron lines: $(crontab -l | grep -c '# earlypaper')"
echo "EARLYPAPER F4 INSTALL DONE"
