#!/bin/bash
# 14-Dec-2026 (Sudip 17:23 idea, 17:35 "building this as 50? then ok"): STAGE 50 - exit-instead-of-protect (stage 32) only when BTC is
#  running at the unprotected sold strike FAST (>= 1.5 x its normal move since that leg's sale, same score as the tail buy) or is
#  already within 2 % of it. Otherwise the bot keeps retrying the protection. Real-Delta backtest: +153/yr, losing nights 23 -> 13, worst same.
#  Only exitcheap.py changes (+ "gate": true, "z": 1.5, "near": 0.02 in night_exitcheap.json). Self-tests first; restores on failure.
#  Refuses 22:30-01:00 IST or with an open night position.  Undo: set "gate": false in state/night_exitcheap.json (no restart needed after next import... restart nightlive when flat).
set -e
REF=${1:-main}
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo 0)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
m() { md5sum $1 | cut -c1-8; }
echo "now: exitcheap $(m exitcheap.py) nightlive $(m nightlive.py)"
if [ "$(m exitcheap.py)" = "7846cf5c" ]; then echo "already installed - switch: $(cat state/night_exitcheap.json 2>/dev/null)"; exit 0; fi
if [ "$(m exitcheap.py)" != "5c3ce3c2" ]; then echo "REFUSED: exitcheap.py on the server differs from the tested copy - nothing changed"; exit 1; fi
cp exitcheap.py exitcheap.py.bak1214s50; cp state/night_exitcheap.json state/night_exitcheap.json.bak1214s50 2>/dev/null || true
restore() { cp exitcheap.py.bak1214s50 exitcheap.py; [ -f state/night_exitcheap.json.bak1214s50 ] && cp state/night_exitcheap.json.bak1214s50 state/night_exitcheap.json; sudo systemctl restart nightlive nightv6; echo "RESTORED the old files - nothing changed"; exit 1; }
for f in exitcheap.py selftest_exitgate.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f || restore; done
[ "$(m exitcheap.py)" = "7846cf5c" ] || { echo "downloaded file differs from the tested copy"; restore; }
./venv/bin/python -m py_compile exitcheap.py || restore
for t in selftest_exitgate selftest_exitcheap selftest_tail selftest_smart selftest_v7 selftest_reports selftest_nosale; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; tail -n 12 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
./venv/bin/python - <<'PY'
import json
p='state/night_exitcheap.json'
try: c=json.load(open(p))
except Exception: c={"on": True, "ratio": 1.0}
c.update(gate=True, z=1.5, near=0.02); json.dump(c, open(p,'w')); print('night_exitcheap.json', c)
PY
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
echo "S50 EXIT GATE INSTALL DONE"
