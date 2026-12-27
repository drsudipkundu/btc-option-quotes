#!/bin/bash
# 27-Dec-2026 (Sudip 13:16 "Built 64"): STAGE 64 - MIX protection cost limit 25 % -> 20 % of the sale price, the same limit as the extra protection.
#  Changes ONE number in state/night_wingmix.json (budget 0.25 -> 0.20). No program file is changed, no restart needed (read every time).
#  Self-tests first; refuses 22:30-02:45 IST or with an open night position. Undo: "budget": 0.25 in the same file.
set -e
REF=${1:-main}
cd ~/deltabot
HM=$((10#$(TZ=Asia/Kolkata date +%H%M)))
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 245 ]; then echo "REFUSED: not between 22:30 and 02:45 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo unknown)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
m() { md5sum $1 | cut -c1-8; }
F=state/night_wingmix.json
for f in $F wingmix.py selftest_wingmix.py; do [ -f $f ] || { echo "REFUSED: $f not found"; exit 1; }; done
[ "$(m wingmix.py)" = "e769eb89" ] || { echo "REFUSED: wingmix.py ($(m wingmix.py)) is not the copy this stage was tested on"; exit 1; }
CUR=$(./venv/bin/python -c "import json;d=json.load(open('$F'));print(d.get('on'), d.get('budget'), d.get('moved_cap'))")
if [ "$CUR" = "True 0.2 0.025" ]; then echo "already installed: $(cat $F)"; exit 0; fi
[ "$CUR" = "True 0.25 0.025" ] || { echo "REFUSED: the switch is not as expected: $CUR"; exit 1; }
cp -p $F $F.bak1227s64
restore() { cp -p $F.bak1227s64 $F; echo "RESTORED the old limit - nothing changed"; exit 1; }
curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/selftest_s64.py -o selftest_s64.py || restore
[ "$(m selftest_s64.py)" = "3c0db7d7" ] || { echo "selftest_s64.py differs from the tested copy"; restore; }
for t in selftest_s64 selftest_wingmix selftest_s61; do
  ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; tail -n 5 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"
done
./venv/bin/python - <<'PY' || restore
import json, os
p = 'state/night_wingmix.json'
d = json.load(open(p)); d['budget'] = 0.20
json.dump(d, open(p + '.tmp', 'w')); os.replace(p + '.tmp', p); print('night_wingmix.json', open(p).read())
PY
echo "nightlive: $(systemctl is-active nightlive)"
echo "S64 INSTALL DONE"
