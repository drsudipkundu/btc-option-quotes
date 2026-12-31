#!/bin/bash
# 31-Dec-2026 (Sudip 09:37 "Plan it install tonight"): STAGE 67 - no CALL of the trend leg is sold unless its protection is on offer within the
#  present limit (50 % of the sale price), same as stage 56 does for puts: first sale looks again every minute until 02:30; the 02:30 half until 02:40.
#  Smart sell of the trend leg: before EVERY sell order the hedge for that very strike is looked up; what is sold is hedged at once, before the next order;
#  if a hedge is not complete, no more is sold in that round (s67.py).
#  A hedge for a part is enough to start (5 contracts or more): that part is sold and hedged, the rest is tried every minute until 02:30 ("part": false = whole hedge needed).
#  02:30-02:40: second half in the same way; nothing sold at all by 02:30 = the night quantity may still be sold until 02:40, never nearer than at 23:30.
#  While it waits, the strike may move farther but never nearer than the 23:30 choice (calls and puts).
#  A strike under auction does not count as protection. Limits, sizes, strikes and the opposite leg are not changed. Live seller only.
#  Self-tests first; restores everything on any failure. Refuses 22:30-02:45 IST or with an open night position.
#  Undo (read every tick, no restart): remove "CE" from "sides" in state/night_putgap.json
set -e
REF=${1:-main}
cd ~/deltabot
HM=$((10#$(TZ=Asia/Kolkata date +%H%M)))
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 245 ]; then echo "REFUSED: not between 22:30 and 02:45 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo unknown)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
m() { md5sum $1 | cut -c1-8; }
for f in nightlive.py nightv7.py s56.py oppfirst.py s66.py state/night_putgap.json; do [ -f $f ] || { echo "REFUSED: $f not found"; exit 1; }; done
if grep -q "stage 67" s56.py; then echo "already installed"; exit 0; fi
[ "$(m nightlive.py)" = "85c4868a" ] && [ "$(m nightv7.py)" = "9b12229b" ] && [ "$(m s56.py)" = "cd77be6b" ] && [ "$(m oppfirst.py)" = "b570a277" ] && [ "$(m s66.py)" = "c9ce466f" ] || { echo "REFUSED: files are not the copies this stage was tested on: nightv7 $(m nightv7.py) nightlive $(m nightlive.py) s56 $(m s56.py) oppfirst $(m oppfirst.py) s66 $(m s66.py)"; exit 1; }
for f in nightlive.py nightv7.py s56.py oppfirst.py state/night_putgap.json; do cp -p $f $f.bak1231s67; done
restore() {
  for f in nightlive.py nightv7.py s56.py oppfirst.py state/night_putgap.json; do cp -p $f.bak1231s67 $f; done
  sudo systemctl restart nightlive nightv6; echo "RESTORED the old files - nothing changed"; exit 1; }
for f in s67.py s67_patch.py selftest_s67.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f || restore; done
[ "$(m s67.py)" = "37f7aaf0" ] || { echo "s67.py differs from the tested copy"; restore; }
[ "$(m s67_patch.py)" = "462c01c9" ] || { echo "s67_patch.py differs from the tested copy"; restore; }
[ "$(m selftest_s67.py)" = "c4bb2832" ] || { echo "selftest_s67.py differs from the tested copy"; restore; }
./venv/bin/python s67_patch.py ~/deltabot || { echo "PATCH REFUSED"; restore; }
[ "$(m nightlive.py)" = "ab44df52" ] && [ "$(m nightv7.py)" = "35814f6e" ] && [ "$(m s56.py)" = "33b062e0" ] && [ "$(m oppfirst.py)" = "556fb761" ] || { echo "patched files differ from the tested copy"; restore; }
./venv/bin/python -m py_compile nightlive.py nightv7.py s56.py oppfirst.py s67.py || restore
for t in selftest_s67 selftest_s66 selftest_s65 selftest_s63 selftest_s61 selftest_s60 selftest_s59 selftest_tail selftest_smart selftest_touch selftest_s58 selftest_s57 selftest_s56 selftest_s55 selftest_v7 selftest_npair selftest_oppfirst selftest_estop selftest_exitcheap selftest_killv7; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; grep FAIL logs/$t.txt | head -5; tail -n 5 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
./venv/bin/python - <<'PY' || restore
import json, os
p = 'state/night_putgap.json'; d = json.load(open(p)); d['sides'] = ['PE', 'CE']; d['part'] = True; d['part_min'] = 5; d['until_hm'] = 240; assert d.get('on') is True, d
json.dump(d, open(p + '.tmp', 'w')); os.replace(p + '.tmp', p); print('night_putgap.json', open(p).read())
PY
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
[ "$(systemctl is-active nightlive)" = "active" ] || restore
echo "now: nightlive $(m nightlive.py) s56 $(m s56.py) oppfirst $(m oppfirst.py)"
echo "S67 INSTALL DONE"
