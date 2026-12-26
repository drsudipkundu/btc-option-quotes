#!/bin/bash
# 26-Dec-2026 (Sudip 16:38 "Built 61 ... keep trying till expiry but the price should be less than entry price"):
# STAGE 61 - EXTRA PROTECTION WHEN IT IS CHEAP. When a sold option's normal far option cost 20 % or less of the sale price, the bot buys
#  the same far option once more (protection held 2 times), only at a price no higher than the normal protection cost. Thin book: it takes
#  what is offered and keeps trying until 15 minutes before expiry. Nothing extra in a halt or above the size limits.
#  Changes nightlive.py only (one added call). Self-tests first; restores everything on any failure.
#  Refuses 22:30-02:45 IST or with an open night position.
#  Undo (read every time, no restart): state/night_s61.json "on": false
set -e
REF=${1:-main}
cd ~/deltabot
HM=$((10#$(TZ=Asia/Kolkata date +%H%M)))
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 245 ]; then echo "REFUSED: not between 22:30 and 02:45 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo unknown)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
m() { md5sum $1 | cut -c1-8; }
for f in nightlive.py nighttail.py s58.py s60.py selftest_estop.py; do [ -f $f ] || { echo "REFUSED: $f not found"; exit 1; }; done
if grep -q "import s61 as" nightlive.py; then echo "already installed: $(cat state/night_s61.json)"; exit 0; fi
[ "$(m nightlive.py)" = "424e7a68" ] || { echo "REFUSED: nightlive.py ($(m nightlive.py)) is not the copy this stage was tested on (stage 60)"; exit 1; }
cp -p nightlive.py nightlive.py.bak1226s61
restore() {
  cp -p nightlive.py.bak1226s61 nightlive.py
  sudo systemctl restart nightlive nightv6; echo "RESTORED the old file - nothing changed"; exit 1; }
for f in s61.py s61_patch.py selftest_s61.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f || restore; done
[ "$(m s61.py)" = "2bd17278" ] || { echo "s61.py differs from the tested copy"; restore; }
[ "$(m s61_patch.py)" = "9df2a862" ] || { echo "s61_patch.py differs from the tested copy"; restore; }
[ "$(m selftest_s61.py)" = "1abdca26" ] || { echo "selftest_s61.py differs from the tested copy"; restore; }
./venv/bin/python s61_patch.py ~/deltabot || { echo "PATCH REFUSED"; restore; }
[ "$(m nightlive.py)" = "da3f2ba5" ] || { echo "patched nightlive.py ($(m nightlive.py)) differs from the tested copy"; restore; }
./venv/bin/python -m py_compile nightlive.py s61.py || restore
for t in selftest_s61 selftest_s60 selftest_s59 selftest_tail selftest_smart selftest_touch selftest_s58 selftest_s57 selftest_s56 selftest_s55 selftest_v7 selftest_s53 selftest_s52 selftest_s51 selftest_netfix selftest_npair selftest_estop selftest_exitcheap selftest_killv7; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; grep FAIL logs/$t.txt | head -5; tail -n 5 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
grep -q "22 live: sold option closed" logs/selftest_s61.txt || { echo "the live part of selftest_s61 did not run"; restore; }
./venv/bin/python - <<'PY' || restore
import json, os
p = 'state/night_s61.json'
json.dump(dict(on=True, rel=0.2, mult=2, every_s=60), open(p + '.tmp', 'w')); os.replace(p + '.tmp', p); print('night_s61.json', open(p).read())
PY
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
[ "$(systemctl is-active nightlive)" = "active" ] || restore
echo "now: nightlive $(m nightlive.py) nighttail $(m nighttail.py)"
echo "S61 INSTALL DONE"
