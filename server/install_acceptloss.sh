#!/bin/bash
# 15-Dec-2026 (Sudip 12:15): Telegram /acceptloss + stress figure update.
#  1. New Telegram command /acceptloss: show / change the accepted loss of the automatic base (Rs 10,000-60,000, confirm with /acceptloss yes in 3 min).
#     The base is still worked out by autosize.py at 23:22 (cuts after losses, BTC-price scaling, ceiling unchanged).
#  2. state/sizing_v7.json worst_open_per001_inr 5,137 -> 4,963 (stage-52 synthetic real-like stress, 15-Dec). accepted_dd_inr unchanged.
#  No trading file changed, no bot restarted (the watchman picks the command up on its next run). Restores on failure.
set -e
REF=${1:-main}
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
m() { md5sum $1 | cut -c1-8; }
if grep -q "/acceptloss" letterbox.py; then echo "already installed"; exit 0; fi
cp -p letterbox.py letterbox.py.bak1215al; cp -p state/sizing_v7.json state/sizing_v7.json.bak1215al
restore() { cp -p letterbox.py.bak1215al letterbox.py; cp -p state/sizing_v7.json.bak1215al state/sizing_v7.json; echo "RESTORED - nothing changed"; exit 1; }
for f in acceptloss.py s53al_patch.py selftest_acceptloss.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f || restore; done
[ "$(m acceptloss.py)" = "0939e6e8" ] || { echo "acceptloss.py differs from the tested copy"; restore; }
[ "$(m s53al_patch.py)" = "3e342db2" ] || { echo "s53al_patch.py differs from the tested copy"; restore; }
./venv/bin/python selftest_acceptloss.py > logs/selftest_acceptloss.txt 2>&1 || { tail -5 logs/selftest_acceptloss.txt; restore; }
echo "$(tail -n 1 logs/selftest_acceptloss.txt)"
./venv/bin/python s53al_patch.py ~/deltabot || restore
./venv/bin/python -m py_compile letterbox.py acceptloss.py || restore
./venv/bin/python - <<'PY'
import json
p='state/sizing_v7.json'; c=json.load(open(p)); old=c.get('worst_open_per001_inr'); c['worst_open_per001_inr']=4963.0
json.dump(c, open(p,'w')); print('sizing_v7.json worst_open_per001_inr', old, '-> 4963; accepted_dd_inr', c.get('accepted_dd_inr'))
PY
for t in selftest_size selftest_lbfix selftest_reports; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; tail -n 8 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
./venv/bin/python autosize.py --show 2>&1 | tail -n 4
echo "ACCEPTLOSS INSTALL DONE - try /acceptloss on Telegram"
