#!/bin/bash
# 23-Dec-2026 (Sudip 09:05 "Yes built"): STAGE 59 - a halt (record and Delta differ) no longer stops the TAIL BUY. It still stops every new sale.
#  In a halt the tail is sized on the smaller of (record, Delta); Delta must show a sold option on that side. Changes nighttail.py only.
#  Self-tests first; restores everything on any failure.  Refuses 22:30-02:45 IST or with an open night position.
#  Undo (read every time, no restart): state/night_s59.json "on": false
set -e
REF=${1:-main}
cd ~/deltabot
HM=$((10#$(TZ=Asia/Kolkata date +%H%M)))
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 245 ]; then echo "REFUSED: not between 22:30 and 02:45 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo unknown)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
m() { md5sum $1 | cut -c1-8; }
for f in nightlive.py nighttail.py s58.py selftest_tail.py; do [ -f $f ] || { echo "REFUSED: $f not found"; exit 1; }; done
if grep -q "import s59 as" nighttail.py; then echo "already installed: $(cat state/night_s59.json)"; exit 0; fi
[ "$(m nighttail.py)" = "a46423d1" ] && [ "$(m nightlive.py)" = "144acb2a" ] || { echo "REFUSED: nighttail.py ($(m nighttail.py)) or nightlive.py ($(m nightlive.py)) is not the copy this stage was tested on"; exit 1; }
cp -p nighttail.py nighttail.py.bak1223s59
restore() {
  cp -p nighttail.py.bak1223s59 nighttail.py
  sudo systemctl restart nightlive nightv6; echo "RESTORED the old file - nothing changed"; exit 1; }
for f in s59.py s59_patch.py selftest_s59.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f || restore; done
[ "$(m s59.py)" = "9f129848" ] || { echo "s59.py differs from the tested copy"; restore; }
[ "$(m s59_patch.py)" = "2ec9fa79" ] || { echo "s59_patch.py differs from the tested copy"; restore; }
[ "$(m selftest_s59.py)" = "ba1c9fde" ] || { echo "selftest_s59.py differs from the tested copy"; restore; }
./venv/bin/python s59_patch.py ~/deltabot || { echo "PATCH REFUSED"; restore; }
./venv/bin/python -m py_compile nighttail.py s59.py || restore
for t in selftest_s59 selftest_tail selftest_smart selftest_touch selftest_s58 selftest_s57 selftest_s56 selftest_s55 selftest_v7 selftest_s53 selftest_s52 selftest_s51 selftest_netfix selftest_npair selftest_estop selftest_killv7; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; grep FAIL logs/$t.txt | head -5; tail -n 5 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
./venv/bin/python - <<'PY' || restore
import json, os
p = 'state/night_s59.json'
json.dump(dict(on=True, every_s=20), open(p + '.tmp', 'w')); os.replace(p + '.tmp', p); print('night_s59.json', open(p).read())
PY
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
[ "$(systemctl is-active nightlive)" = "active" ] || restore
echo "now: nighttail $(m nighttail.py) nightlive $(m nightlive.py)"
echo "S59 INSTALL DONE"
