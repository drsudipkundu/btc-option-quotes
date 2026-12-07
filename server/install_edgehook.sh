#!/bin/bash
# 7-Dec-2026: EDGE GAUGE size-up hook in the live seller (v7), INSTALLED SWITCHED OFF (state/night_edge.json on=false).
# Rule: trend leg x1.5 when Deribit gauge > 1.5 AND Delta gauge > 1.3 (Deribit missing: Delta > 1.4; Delta missing / disagree: no).
# Refuses 22:30-01:00 IST or with an open night position. Self-tests first; restores the backup on any failure.
set -e
REF=${1:-main}
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo 0)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
for f in edgehook.py install_edgehook.py selftest_edgehook.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f; done
md5sum nightlive.py | cut -c1-12
cp nightlive.py nightlive.py.bak1207e
restore() { cp nightlive.py.bak1207e nightlive.py; rm -f edgehook.py; echo "RESTORED the backup - nothing changed"; exit 1; }
[ -f state/night_edge.json ] || echo '{"on": false}' > state/night_edge.json
./venv/bin/python install_edgehook.py || restore
./venv/bin/python -m py_compile nightlive.py edgehook.py || restore
for t in selftest_edgehook selftest_v7 selftest_killv7 selftest_estop selftest_npair selftest_touch selftest_oppfirst_live selftest_cut selftest_reports; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; tail -n 12 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
echo "switch: $(cat state/night_edge.json)"
md5sum nightlive.py edgehook.py | cut -c1-12
echo "EDGEHOOK INSTALL DONE"
