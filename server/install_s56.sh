#!/bin/bash
# 19-Dec-2026 (Sudip 11:17 "This gap needs to be closed now in next stage"): STAGE 56 - no put of the trend leg is sold unless its
#  protection is on offer within the normal limit (first sale, later parts and leftover). First sale tries every minute until 02:30.
#  Calls, opposite leg, sizes, strikes unchanged. Live seller only.
#  Self-tests first; restores everything on any failure.  Refuses 22:30-02:45 IST or with an open night position.
#  Undo (read every tick, no restart): state/night_putgap.json "on": false
set -e
REF=${1:-main}
cd ~/deltabot
HM=$((10#$(TZ=Asia/Kolkata date +%H%M)))
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 245 ]; then echo "REFUSED: not between 22:30 and 02:45 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo unknown)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
m() { md5sum $1 | cut -c1-8; }
for f in nightlive.py nightv7.py nightlogic.py selftest_v7.py state/night_v7.json; do [ -f $f ] || { echo "REFUSED: $f not found"; exit 1; }; done
grep -q "import s55 as" nightlive.py || { echo "REFUSED: stage 55 is not installed"; exit 1; }
if grep -q "import s56 as" nightlive.py; then echo "already installed: $(cat state/night_putgap.json)"; exit 0; fi
[ "$(m nightlive.py)" = "92391b88" ] && [ "$(m nightv7.py)" = "cd93d546" ] || { echo "REFUSED: nightlive.py or nightv7.py is not the copy this stage was tested on"; exit 1; }
echo "now: nightlive $(m nightlive.py) nightv7 $(m nightv7.py) | $(cat state/night_v7.json)"
for f in nightlive.py nightv7.py; do cp -p $f $f.bak1219s56; done
restore() {
  for f in nightlive.py nightv7.py; do cp -p $f.bak1219s56 $f; done
  sudo systemctl restart nightlive nightv6; echo "RESTORED the old files - nothing changed"; exit 1; }
for f in s56.py s56_patch.py selftest_s56.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f || restore; done
[ "$(m s56.py)" = "cd77be6b" ] || { echo "s56.py differs from the tested copy"; restore; }
[ "$(m s56_patch.py)" = "33b6515a" ] || { echo "s56_patch.py differs from the tested copy"; restore; }
[ "$(m selftest_s56.py)" = "8ce6a7c9" ] || { echo "selftest_s56.py differs from the tested copy"; restore; }
./venv/bin/python s56_patch.py ~/deltabot || { echo "PATCH REFUSED"; restore; }
./venv/bin/python -m py_compile nightlive.py nightv7.py s56.py || restore
for t in selftest_s56 selftest_s55 selftest_v7 selftest_s53 selftest_s52 selftest_s51 selftest_tail selftest_smart selftest_oppfirst selftest_npair selftest_estop selftest_killv7 selftest_nosale selftest_exitgate selftest_exitcheap; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; grep FAIL logs/$t.txt | head -5; tail -n 5 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
./venv/bin/python - <<'PY' || restore
import json, os
p = 'state/night_putgap.json'
json.dump(dict(on=True, until_hm=230, retry_s=60, procs=['nightlive.py']), open(p + '.tmp', 'w')); os.replace(p + '.tmp', p); print('night_putgap.json', open(p).read())
PY
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
[ "$(systemctl is-active nightlive)" = "active" ] || restore
echo "now: nightlive $(m nightlive.py) nightv7 $(m nightv7.py)"
echo "S56 INSTALL DONE"
