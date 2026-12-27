#!/bin/bash
# 27-Dec-2026 (Sudip 26-Dec: "On those days main moto should be getting out with as minimum loss as possible"):
# STAGE 63 - GET-OUT EXIT. Only while BTC is beyond a sold strike: closes the whole night when the result (real order book, fees included)
#  reaches the target (net premium with 8 h or more left, falling to zero at 4 h), and in the last 4 hours when the loss is small
#  (up to 15 % of the worst still possible, growing with time). Changes nightlive.py only (one added call, one word in the price limit).
#  Self-tests first; restores everything on any failure. Refuses 22:30-02:45 IST or with an open night position.
#  Undo (read every time, no restart): state/night_s63.json "on": false      paper only: "paper": true
set -e
REF=${1:-main}
PAPER=True
cd ~/deltabot
HM=$((10#$(TZ=Asia/Kolkata date +%H%M)))
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 245 ]; then echo "REFUSED: not between 22:30 and 02:45 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo unknown)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
m() { md5sum $1 | cut -c1-8; }
for f in nightlive.py s61.py s58.py s56.py s55.py selftest_estop.py; do [ -f $f ] || { echo "REFUSED: $f not found"; exit 1; }; done
if grep -q "import s63 as" nightlive.py; then echo "already installed: $(cat state/night_s63.json)"; exit 0; fi
[ "$(m nightlive.py)" = "da3f2ba5" ] && [ "$(m s61.py)" = "6ac16b77" ] || { echo "REFUSED: nightlive.py ($(m nightlive.py)) or s61.py ($(m s61.py)) is not the copy this stage was tested on (stage 62)"; exit 1; }
cp -p nightlive.py nightlive.py.bak1227s63
restore() {
  cp -p nightlive.py.bak1227s63 nightlive.py
  sudo systemctl restart nightlive nightv6; echo "RESTORED the old file - nothing changed"; exit 1; }
for f in s63.py s63_patch.py selftest_s63.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f || restore; done
[ "$(m s63.py)" = "27c92f73" ] || { echo "s63.py differs from the tested copy"; restore; }
[ "$(m s63_patch.py)" = "5b49a63d" ] || { echo "s63_patch.py differs from the tested copy"; restore; }
[ "$(m selftest_s63.py)" = "c1d9d265" ] || { echo "selftest_s63.py differs from the tested copy"; restore; }
./venv/bin/python s63_patch.py ~/deltabot || { echo "PATCH REFUSED"; restore; }
[ "$(m nightlive.py)" = "78520172" ] || { echo "patched nightlive.py ($(m nightlive.py)) differs from the tested copy"; restore; }
./venv/bin/python -m py_compile nightlive.py s63.py || restore
for t in selftest_s63 selftest_s61 selftest_s60 selftest_s59 selftest_tail selftest_smart selftest_touch selftest_s58 selftest_s57 selftest_s56 selftest_s55 selftest_v7 selftest_npair selftest_estop selftest_exitcheap selftest_killv7; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; grep FAIL logs/$t.txt | head -5; tail -n 5 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
grep -q "PASS 25 inside the live minute loop" logs/selftest_s63.txt || { echo "the live part of selftest_s63 did not run"; restore; }
PAPER=$PAPER ./venv/bin/python - <<'PY' || restore
import json, os
p = 'state/night_s63.json'
json.dump(dict(on=True, paper=os.environ['PAPER'] == 'True', a=1.0, h1=8, h0=4, lam=0.15, every_s=60), open(p + '.tmp', 'w')); os.replace(p + '.tmp', p); print('night_s63.json', open(p).read())
PY
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
[ "$(systemctl is-active nightlive)" = "active" ] || restore
echo "now: nightlive $(m nightlive.py) s63 $(m s63.py)"
echo "S63 INSTALL DONE"
