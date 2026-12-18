#!/bin/bash
# 18-Dec-2026 (Sudip 15:35 "Build"): STAGE 55 - second half of the split independent of the first half (live seller only).
#  First half filled at 23:30 -> second half goes on as planned (1/4 at each 2% adverse gap, whole rest at 02:30) even if the first
#  half is partly or fully squared off.  First half never filled -> no second half.  Last try 02:40 (was 06:00).
#  Self-tests first; restores everything on any failure.  Refuses 22:30-02:45 IST or with an open night position.
#  Undo (read every tick, no restart): state/night_v7.json "delink": false
set -e
REF=${1:-479635c4}
cd ~/deltabot
HM=$((10#$(TZ=Asia/Kolkata date +%H%M)))
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 245 ]; then echo "REFUSED: not between 22:30 and 02:45 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo unknown)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
m() { md5sum $1 | cut -c1-8; }
for f in nightlive.py nightv7.py nightlogic.py selftest_v7.py state/night_v7.json; do [ -f $f ] || { echo "REFUSED: $f not found"; exit 1; }; done
grep -q "_S54" nightlogic.py || { echo "REFUSED: stage 54 is not installed"; exit 1; }
if grep -q "import s55 as" nightlive.py; then echo "already installed: $(cat state/night_v7.json)"; exit 0; fi
echo "now: nightlive $(m nightlive.py) nightv7 $(m nightv7.py) | $(cat state/night_v7.json)"
for f in nightlive.py nightv7.py state/night_v7.json; do cp -p $f $f.bak1218s55; done
restore() {
  for f in nightlive.py nightv7.py state/night_v7.json; do cp -p $f.bak1218s55 $f; done
  sudo systemctl restart nightlive nightv6; echo "RESTORED the old files - nothing changed"; exit 1; }
for f in s55.py s55_patch.py selftest_s55.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f || restore; done
[ "$(m s55.py)" = "a7d3ebe5" ] || { echo "s55.py differs from the tested copy"; restore; }
[ "$(m s55_patch.py)" = "6fb2ca91" ] || { echo "s55_patch.py differs from the tested copy"; restore; }
[ "$(m selftest_s55.py)" = "d8c9d462" ] || { echo "selftest_s55.py differs from the tested copy"; restore; }
./venv/bin/python s55_patch.py ~/deltabot || { echo "PATCH REFUSED"; restore; }
./venv/bin/python -m py_compile nightlive.py nightv7.py s55.py || restore
for t in selftest_s55 selftest_v7 selftest_s53 selftest_s52 selftest_s51 selftest_tail selftest_smart selftest_oppfirst selftest_npair selftest_estop selftest_killv7 selftest_nosale selftest_exitgate selftest_exitcheap; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; grep FAIL logs/$t.txt | head -5; tail -n 5 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
./venv/bin/python - <<'PY' || restore
import json, os
p = 'state/night_v7.json'
c = json.load(open(p)); c.update(delink=True, last_hm=240)
json.dump(c, open(p + '.tmp', 'w')); os.replace(p + '.tmp', p); print('night_v7.json', c)
PY
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
[ "$(systemctl is-active nightlive)" = "active" ] || restore
echo "now: nightlive $(m nightlive.py) nightv7 $(m nightv7.py)"
echo "S55 INSTALL DONE"
