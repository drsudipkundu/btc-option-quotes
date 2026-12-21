#!/bin/bash
# 21-Dec-2026 (Sudip 10:01 "Built"): STAGE 57 - exchange-stop fills are never missed (rehearsal faults 1 and 2 of 19-Dec).
#  Stops are read at the top of every step; a stop whose state cannot be read is kept and read again; settlement and the 17:20 exit
#  wait (max 3 h after expiry) while Delta cannot be read. Changes nightlive.py and estop_live.py only. No trading rule changes.
#  Self-tests first; restores everything on any failure.  Refuses 22:30-02:45 IST or with an open night position.
#  Undo (read every step, no restart): state/night_s57.json "on": false
set -e
REF=${1:-main}
cd ~/deltabot
HM=$((10#$(TZ=Asia/Kolkata date +%H%M)))
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 245 ]; then echo "REFUSED: not between 22:30 and 02:45 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo unknown)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
m() { md5sum $1 | cut -c1-8; }
for f in nightlive.py estop_live.py selftest_estop.py selftest_v7.py; do [ -f $f ] || { echo "REFUSED: $f not found"; exit 1; }; done
grep -q "import s56 as" nightlive.py || { echo "REFUSED: stage 56 is not installed"; exit 1; }
if grep -q "import s57 as" nightlive.py; then echo "already installed: $(cat state/night_s57.json)"; exit 0; fi
[ "$(m nightlive.py)" = "a628765b" ] && [ "$(m estop_live.py)" = "db6026a8" ] || { echo "REFUSED: nightlive.py or estop_live.py is not the copy this stage was tested on"; exit 1; }
echo "now: nightlive $(m nightlive.py) estop_live $(m estop_live.py)"
for f in nightlive.py estop_live.py; do cp -p $f $f.bak1221s57; done
restore() {
  for f in nightlive.py estop_live.py; do cp -p $f.bak1221s57 $f; done
  sudo systemctl restart nightlive nightv6; echo "RESTORED the old files - nothing changed"; exit 1; }
for f in s57.py s57_patch.py selftest_s57.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f || restore; done
[ "$(m s57.py)" = "2377ff7f" ] || { echo "s57.py differs from the tested copy"; restore; }
[ "$(m s57_patch.py)" = "463c03cc" ] || { echo "s57_patch.py differs from the tested copy"; restore; }
[ "$(m selftest_s57.py)" = "01e5eeb5" ] || { echo "selftest_s57.py differs from the tested copy"; restore; }
./venv/bin/python s57_patch.py ~/deltabot || { echo "PATCH REFUSED"; restore; }
./venv/bin/python -m py_compile nightlive.py estop_live.py s57.py || restore
for t in selftest_s57 selftest_estop selftest_s56 selftest_s55 selftest_v7 selftest_s53 selftest_s52 selftest_s51 selftest_tail selftest_smart selftest_oppfirst selftest_npair selftest_estop selftest_killv7 selftest_nosale selftest_exitgate selftest_exitcheap; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; grep FAIL logs/$t.txt | head -5; tail -n 5 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
./venv/bin/python - <<'PY' || restore
import json, os
p = 'state/night_s57.json'
json.dump(dict(on=True, every_s=15, hold_h=3), open(p + '.tmp', 'w')); os.replace(p + '.tmp', p); print('night_s57.json', open(p).read())
PY
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
[ "$(systemctl is-active nightlive)" = "active" ] || restore
echo "now: nightlive $(m nightlive.py) estop_live $(m estop_live.py)"
echo "S57 INSTALL DONE"
