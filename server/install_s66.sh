#!/bin/bash
# 31-Dec-2026 (Sudip 07:46 "Built"): STAGE 66 - strikes under auction, and emergency protection that also looks inward.
#  1. No new order is sent to a strike that Delta has listed but not opened yet (trading_status disrupted..., or bids above asks).
#  2. Emergency protection (crash guard): wanted strike, farther ones, then NEARER ones up to the sold strike; rest of the quantity goes on to the next strike.
#  3. A message at once if emergency protection is not complete; the stop on Delta stays for the unprotected part.
#  Changes nightlive.py and estop_live.py, adds s66.py. Price limits, sizes and sale rules are not changed. Closing orders are never blocked.
#  Self-tests first; restores everything on any failure. Refuses 22:30-02:45 IST or with an open night position.
#  Switch off without reinstalling: state/s66.json {"on": false}. Undo: cp -p nightlive.py.bak1231s66 nightlive.py; cp -p estop_live.py.bak1231s66 estop_live.py ; sudo systemctl restart nightlive nightv6
set -e
REF=${1:-main}
cd ~/deltabot
HM=$((10#$(TZ=Asia/Kolkata date +%H%M)))
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 245 ]; then echo "REFUSED: not between 22:30 and 02:45 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo unknown)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
m() { md5sum $1 | cut -c1-8; }
for f in nightlive.py nightlogic.py estop_live.py s58.py; do [ -f $f ] || { echo "REFUSED: $f not found"; exit 1; }; done
if grep -q "stage 66" nightlive.py; then echo "already installed"; exit 0; fi
[ "$(m nightlive.py)" = "b3c07914" ] || { echo "REFUSED: nightlive.py ($(m nightlive.py)) is not the copy this stage was tested on (stage 65)"; exit 1; }
[ "$(m estop_live.py)" = "6101d7d0" ] || { echo "REFUSED: estop_live.py ($(m estop_live.py)) is not the copy this stage was tested on"; exit 1; }
cp -p nightlive.py nightlive.py.bak1231s66; cp -p estop_live.py estop_live.py.bak1231s66
restore() {
  cp -p nightlive.py.bak1231s66 nightlive.py; cp -p estop_live.py.bak1231s66 estop_live.py
  sudo systemctl restart nightlive nightv6; echo "RESTORED the old file - nothing changed"; exit 1; }
for f in s66.py s66_patch.py selftest_s66.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f || restore; done
[ "$(m s66.py)" = "c9ce466f" ] || { echo "s66.py differs from the tested copy"; restore; }
[ "$(m s66_patch.py)" = "78433531" ] || { echo "s66_patch.py differs from the tested copy"; restore; }
[ "$(m selftest_s66.py)" = "ac1f4dde" ] || { echo "selftest_s66.py differs from the tested copy"; restore; }
./venv/bin/python s66_patch.py ~/deltabot || { echo "PATCH REFUSED"; restore; }
[ "$(m nightlive.py)" = "85c4868a" ] || { echo "patched nightlive.py ($(m nightlive.py)) differs from the tested copy"; restore; }
[ "$(m estop_live.py)" = "8414be4e" ] || { echo "patched estop_live.py differs from the tested copy"; restore; }
./venv/bin/python -m py_compile nightlive.py estop_live.py s66.py || restore
for t in selftest_s66 selftest_s65 selftest_s63 selftest_s61 selftest_s60 selftest_s59 selftest_tail selftest_smart selftest_touch selftest_s58 selftest_s57 selftest_s56 selftest_s55 selftest_v7 selftest_npair selftest_estop selftest_exitcheap selftest_killv7; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; grep FAIL logs/$t.txt | head -5; tail -n 5 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
[ "$(systemctl is-active nightlive)" = "active" ] || restore
echo "now: nightlive $(m nightlive.py) estop_live $(m estop_live.py)"
echo "S66 INSTALL DONE"
