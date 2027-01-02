#!/bin/bash
# 2-Jan-2027 (Sudip 10:41 "final touch chance logic 0.5 try whole night ... built live"): STAGE 73. A sold option refused an extra hedge because
#  the first protection was too dear is looked at again every minute: the same far option is bought when its ask is 20 % of the sale price or less
#  AND the chance of BTC touching the sold strike is 0.5 % or more. No time limit.
#  Replaces s61.py and adds "recheck": true, "min_pt": 0.005 to state/night_s61.json. Self-tests first; restores both on any failure.
#  Refuses 22:30-02:45 IST or with an open night position.
#  Undo (no restart): in state/night_s61.json set "recheck": false.
set -e
REF=${1:-main}
cd ~/deltabot
HM=$((10#$(TZ=Asia/Kolkata date +%H%M)))
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 245 ]; then echo "REFUSED: not between 22:30 and 02:45 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo unknown)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
m() { md5sum $1 | cut -c1-8; }
[ "$(m s61.py)" = "6ac16b77" ] || [ "$(m s61.py)" = "3bbccb51" ] || { echo "REFUSED: installed s61.py is not the expected copy: $(m s61.py)"; exit 1; }
for f in s61.py selftest_s73.py; do curl -fsSL --max-time 60 https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f.new || { echo "download failed"; exit 1; }; done
[ "$(m s61.py.new)" = "3bbccb51" ] && [ "$(m selftest_s73.py.new)" = "7afeca57" ] || { echo "a downloaded file differs from the tested copy"; rm -f s61.py.new selftest_s73.py.new; exit 1; }
mkdir -p state/bak_s73 logs; [ -f state/bak_s73/s61.py ] || cp -p s61.py state/night_s61.json state/bak_s73/
restore() { cp -p state/bak_s73/s61.py s61.py; cp -p state/bak_s73/night_s61.json state/night_s61.json; sudo systemctl restart nightlive nightv6; echo "RESTORED the old files - nothing changed"; exit 1; }
mv s61.py.new s61.py; mv selftest_s73.py.new selftest_s73.py
./venv/bin/python -m py_compile s61.py || restore
for t in selftest_s73 selftest_s61 selftest_s71 selftest_estop selftest_s70 selftest_s68 selftest_s67 selftest_s66 selftest_s64 selftest_s60 selftest_s58 selftest_v7; do
  if [ -f $t.py ]; then timeout 300 ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; grep -a FAIL logs/$t.txt | head -5; tail -n 5 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
./venv/bin/python - <<'P' || restore
import json, os
p = 'state/night_s61.json'; c = json.load(open(p)); c.update(recheck=True, min_pt=0.005); c.pop('until_hm', None)
json.dump(c, open(p + '.tmp', 'w')); os.replace(p + '.tmp', p); print('night_s61.json', open(p).read())
P
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
[ "$(systemctl is-active nightlive)" = "active" ] || restore
echo "S73 INSTALL DONE"
