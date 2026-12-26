#!/bin/bash
# 26-Dec-2026 (Sudip 17:20 "split that extra qty: half as stage 61, rest half dynamic"; 19:44 "Ok built"):
# STAGE 62 - the stage-61 extra protection in two halves. First half whenever the protection cost 20 % or less of the sale price;
#  second half only when the chance of BTC touching the sold strike is 0.5 % or more (worked out once, when the extra is decided).
#  Replaces s61.py only (nightlive.py is not changed). Self-tests first; restores the old file on any failure.
#  Refuses 22:30-02:45 IST or with an open night position.
#  Back to stage 61 (read every time, no restart): state/night_s61.json "pt": 0   |   all extra off: "on": false
set -e
REF=${1:-main}
cd ~/deltabot
HM=$((10#$(TZ=Asia/Kolkata date +%H%M)))
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 245 ]; then echo "REFUSED: not between 22:30 and 02:45 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo unknown)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
m() { md5sum $1 | cut -c1-8; }
for f in nightlive.py s61.py selftest_s61.py selftest_estop.py state/night_s61.json; do [ -f $f ] || { echo "REFUSED: $f not found (stage 61 must be installed)"; exit 1; }; done
grep -q "import s61 as" nightlive.py || { echo "REFUSED: stage 61 is not installed"; exit 1; }
if [ "$(m s61.py)" = "6ac16b77" ]; then echo "already installed: $(cat state/night_s61.json)"; exit 0; fi
[ "$(m s61.py)" = "2bd17278" ] && [ "$(m nightlive.py)" = "da3f2ba5" ] || { echo "REFUSED: s61.py ($(m s61.py)) or nightlive.py ($(m nightlive.py)) is not the copy this stage was tested on"; exit 1; }
for f in s61.py selftest_s61.py state/night_s61.json; do cp -p $f $f.bak1226s62; done
restore() {
  for f in s61.py selftest_s61.py state/night_s61.json; do cp -p $f.bak1226s62 $f; done
  sudo systemctl restart nightlive nightv6; echo "RESTORED the old files - nothing changed"; exit 1; }
for f in s61.py selftest_s61.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f || restore; done
[ "$(m s61.py)" = "6ac16b77" ] || { echo "s61.py differs from the tested copy"; restore; }
[ "$(m selftest_s61.py)" = "8744fabc" ] || { echo "selftest_s61.py differs from the tested copy"; restore; }
./venv/bin/python -m py_compile s61.py || restore
for t in selftest_s61 selftest_s60 selftest_s59 selftest_tail selftest_s58 selftest_s57 selftest_v7 selftest_estop; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; grep FAIL logs/$t.txt | head -5; tail -n 5 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
grep -q "33 BTC right at the sold strike" logs/selftest_s61.txt || { echo "the stage-62 part of selftest_s61 did not run"; restore; }
./venv/bin/python - <<'PY' || restore
import json, os
p = 'state/night_s61.json'
json.dump(dict(on=True, rel=0.2, mult=2, every_s=60, split=0.5, pt=0.005), open(p + '.tmp', 'w')); os.replace(p + '.tmp', p); print('night_s61.json', open(p).read())
PY
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
[ "$(systemctl is-active nightlive)" = "active" ] || restore
echo "now: s61 $(m s61.py) nightlive $(m nightlive.py)"
echo "S62 INSTALL DONE"
