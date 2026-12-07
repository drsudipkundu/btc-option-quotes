#!/bin/bash
# 7-Dec-2026: edge hook FIX (still switched off): size-up now MULTIPLIES the night's own size by 1.5, capped at 1.5, exactly as
# backtested (version e): unflagged 0.5 -> 0.75, flagged-unhedged 1.0 -> 1.5, flagged 1.5 stays. Replaces edgehook.py only.
set -e
REF=${1:-main}
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo 0)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
cp edgehook.py edgehook.py.bak1207f; cp selftest_edgehook.py selftest_edgehook.py.bak1207f
restore() { cp edgehook.py.bak1207f edgehook.py; cp selftest_edgehook.py.bak1207f selftest_edgehook.py; echo "RESTORED - nothing changed"; exit 1; }
for f in edgehook.py selftest_edgehook.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f || restore; done
./venv/bin/python -m py_compile edgehook.py || restore
for t in selftest_edgehook selftest_v7; do ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; tail -n 12 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt)"; done
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)  switch: $(cat state/night_edge.json)"
md5sum edgehook.py | cut -c1-12
echo "EDGEHOOK2 INSTALL DONE"
