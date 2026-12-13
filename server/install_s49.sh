#!/bin/bash
# 13-Dec-2026 (Sudip 14:54 "I want it live from today"): STAGE 49 - tail option SPEED trigger: the extra option is also bought when a
#  sold 23:30 strike (main or opposite) is reached within 6 h of the sale (backtest: return 216 -> 228 %, synthetic better in all regimes).
#  Only nighttail.py changes (+ "spd_h": 6 in night_tail.json). Self-tests first; restores on failure. Refuses 22:30-01:00 IST or with an open night position.
set -e
REF=${1:-main}
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo 0)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
m() { md5sum $1 | cut -c1-8; }
echo "now: nighttail $(m nighttail.py) nightsmart $(m nightsmart.py)"
if [ "$(m nighttail.py)" = "c67b4e4d" ]; then echo "already installed - switch: $(cat state/night_tail.json)"; exit 0; fi
if [ "$(m nighttail.py)" != "bbf40333" ] || [ "$(m nightsmart.py)" != "5785efa1" ]; then echo "REFUSED: files on the server differ from the tested copies - nothing changed"; exit 1; fi
cp nighttail.py nighttail.py.bak1213s49; cp selftest_tail.py selftest_tail.py.bak1213s49; cp state/night_tail.json state/night_tail.json.bak1213s49
restore() { cp nighttail.py.bak1213s49 nighttail.py; cp selftest_tail.py.bak1213s49 selftest_tail.py; cp state/night_tail.json.bak1213s49 state/night_tail.json; sudo systemctl restart nightlive nightv6; echo "RESTORED the old files - nothing changed"; exit 1; }
for f in nighttail.py selftest_tail.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f || restore; done
[ "$(m nighttail.py)" = "c67b4e4d" ] || { echo "downloaded file differs from the tested copy"; restore; }
./venv/bin/python -m py_compile nighttail.py || restore
for t in selftest_tail selftest_smart selftest_touch selftest_supervisor selftest_v7 selftest_reports selftest_nosale; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; tail -n 12 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
./venv/bin/python - <<'PY'
import json
p='state/night_tail.json'
try: c=json.load(open(p))
except Exception: c={"on": True, "cap": 0.5, "min_left_s": 3600, "trig_a": True, "trig_b": True}
c.update(spd_h=6); json.dump(c, open(p,'w')); print('night_tail.json', c)
PY
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
md5sum nighttail.py | cut -c1-12
echo "S49 TAIL SPEED INSTALL DONE"
