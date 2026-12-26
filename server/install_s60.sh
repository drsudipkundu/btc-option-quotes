#!/bin/bash
# 26-Dec-2026 (Sudip 13:21 "stage 60 run"): STAGE 60 - a leftover far option (protection whose sold option is already bought back) that would
#  fetch no more than 1 USD at base 0.05 BTC (scaled with the base) is KEPT till expiry instead of being sold; it is sold as before once worth more.
#  Changes nightlive.py only (one skipped sale; no new order type). Self-tests first; restores everything on any failure.
#  Refuses 22:30-02:45 IST or with an open night position.
#  Undo (read every time, no restart): state/night_s60.json "on": false
set -e
REF=${1:-main}
cd ~/deltabot
HM=$((10#$(TZ=Asia/Kolkata date +%H%M)))
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 245 ]; then echo "REFUSED: not between 22:30 and 02:45 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo unknown)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
m() { md5sum $1 | cut -c1-8; }
for f in nightlive.py nighttail.py s58.py s59.py; do [ -f $f ] || { echo "REFUSED: $f not found"; exit 1; }; done
if grep -q "import s60 as" nightlive.py; then echo "already installed: $(cat state/night_s60.json)"; exit 0; fi
[ "$(m nightlive.py)" = "144acb2a" ] || { echo "REFUSED: nightlive.py ($(m nightlive.py)) is not the copy this stage was tested on"; exit 1; }
cp -p nightlive.py nightlive.py.bak1226s60
restore() {
  cp -p nightlive.py.bak1226s60 nightlive.py
  sudo systemctl restart nightlive nightv6; echo "RESTORED the old file - nothing changed"; exit 1; }
for f in s60.py s60_patch.py selftest_s60.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f || restore; done
[ "$(m s60.py)" = "fd390340" ] || { echo "s60.py differs from the tested copy"; restore; }
[ "$(m s60_patch.py)" = "f2b8fb00" ] || { echo "s60_patch.py differs from the tested copy"; restore; }
[ "$(m selftest_s60.py)" = "9b27508a" ] || { echo "selftest_s60.py differs from the tested copy"; restore; }
./venv/bin/python s60_patch.py ~/deltabot || { echo "PATCH REFUSED"; restore; }
[ "$(m nightlive.py)" = "424e7a68" ] || { echo "patched nightlive.py ($(m nightlive.py)) differs from the tested copy"; restore; }
./venv/bin/python -m py_compile nightlive.py s60.py || restore
for t in selftest_s60 selftest_s59 selftest_tail selftest_smart selftest_touch selftest_s58 selftest_s57 selftest_s56 selftest_s55 selftest_v7 selftest_s53 selftest_s52 selftest_s51 selftest_netfix selftest_npair selftest_estop selftest_exitcheap selftest_killv7; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; grep FAIL logs/$t.txt | head -5; tail -n 5 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
grep -q "20 live: two leftovers" logs/selftest_s60.txt || { echo "the live part of selftest_s60 did not run"; restore; }
./venv/bin/python - <<'PY' || restore
import json, os
p = 'state/night_s60.json'
json.dump(dict(on=True, usd_at_005=1.0), open(p + '.tmp', 'w')); os.replace(p + '.tmp', p); print('night_s60.json', open(p).read())
PY
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
[ "$(systemctl is-active nightlive)" = "active" ] || restore
echo "now: nightlive $(m nightlive.py) nighttail $(m nighttail.py)"
echo "S60 INSTALL DONE"
