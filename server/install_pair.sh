#!/bin/bash
# 8-Dec-2026 (Sudip): STAGE 30 - chain-aware hedge-first pair for the OPPOSITE leg (oppfirst.py only; nightlive untouched).
#  a) look at the order book before buying protection  b) sale strike + protection chosen as one pair, bought only for what the
#  book takes  c) protection whose sale failed is kept for the next 5-min try (handed back at 02:30 or when it no longer fits).
# Refuses 22:30-01:00 IST or with an open night position. Self-tests first; restores the old file on any failure.
set -e
REF=${1:-main}
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo 0)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
M=$(md5sum oppfirst.py | cut -c1-8)
echo "oppfirst.py now: $M"
if [ "$M" = "b570a277" ]; then echo "already installed"; exit 0; fi
if [ "$M" != "5502f00e" ]; then echo "REFUSED: oppfirst.py on the server differs from the tested copy (5502f00e) - nothing changed"; exit 1; fi
cp oppfirst.py oppfirst.py.bak1208pair
cp selftest_oppfirst.py selftest_oppfirst.py.bak1208pair 2>/dev/null || true
restore() { cp oppfirst.py.bak1208pair oppfirst.py; [ -f selftest_oppfirst.py.bak1208pair ] && cp selftest_oppfirst.py.bak1208pair selftest_oppfirst.py; echo "RESTORED the old file - nothing changed"; exit 1; }
for f in oppfirst.py selftest_pair.py selftest_oppfirst.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f || restore; done
./venv/bin/python -m py_compile oppfirst.py || restore
for t in selftest_pair selftest_oppfirst_live selftest_oppfirst selftest_v7 selftest_npair selftest_touch selftest_estop selftest_killv7 selftest_edgehook; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; tail -n 12 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
echo "settings: $(cat state/night_oppfirst.json 2>/dev/null || echo '(defaults: pair on, keep on)')"
md5sum oppfirst.py | cut -c1-12
echo "PAIR INSTALL DONE"
