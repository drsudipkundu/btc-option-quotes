#!/bin/bash
# v7 install (night sell: split + 1% shift entry, drawdown based sizing). Run in ~/deltabot ONLY with Sudip's go-ahead, daytime, account flat.
# Usage: bash install_v7.sh <folder with the v7 files>      Revert: bash install_v7.sh --revert
set -e
cd ~/deltabot
PY=venv/bin/python
if [ "$1" = "--revert" ]; then
  for f in nightlive.py autosize.py; do cp -p $f.bak1202 $f; done
  $PY -c "import json;p='state/night_v7.json';d=json.load(open(p));d['on']=False;json.dump(d,open(p,'w'))" 2>/dev/null || true
  $PY autosize.py --mode capital 2>/dev/null || true
  sudo systemctl restart nightlive && sleep 4 && systemctl is-active nightlive
  echo "REVERTED to the 2-Dec files (v7 off, capital based sizing)"; exit 0
fi
SRC="$1"; [ -d "$SRC" ] || { echo "give the folder with the v7 files"; exit 1; }
# 1. safety checks: nothing open, expected files
$PY - <<'PYEOF'
import json,hashlib,sys
d=json.load(open('state/night_nlive.json'))
assert not [l for l in d.get('legs',[]) if not l.get('closed')], 'a night position is OPEN - stop'
for f,m in (('nightlive.py','0c810988'),('autosize.py','bae2fc93')):
    h=hashlib.md5(open(f,'rb').read()).hexdigest()
    assert h.startswith(m), '%s changed since 2-Dec 07:12 (md5 %s) - stop'%(f,h)
print('checks OK: flat, files as expected; nlive state =',json.load(open('state/control.json')).get('nlive',{}).get('state'))
PYEOF
# 2. backups
for f in nightlive.py nightlogic.py autosize.py; do cp -p $f $f.bak1202; done
mkdir -p state/bak1202 && cp -p state/*.json state/bak1202/
cp -p autosize.py autosize_capital.py            # the named copy: "capital based auto sizing"
# 3. new files + patches
cp "$SRC"/nightv7.py "$SRC"/sizing_v7.py "$SRC"/selftest_v7.py .
$PY "$SRC"/v7_patch.py nightlive.py
$PY "$SRC"/autosize_v7_patch.py autosize.py
[ -f state/night_v7.json ] || echo '{"on": true, "split": true, "first": 0.5, "steps": 4, "trigger": 0.015, "leftover_hm": 230, "shift": true, "shift_pct": 0.01}' > state/night_v7.json
[ -f state/sizing_v7.json ] || echo '{"mode": "drawdown", "basis": "open", "accepted_dd_inr": 25000, "step_profit_inr": 25000, "share": 0.5, "safety": 2.0}' > state/sizing_v7.json
# 4. self-test (fake exchange, temp folder, no orders) - on failure put the old files back
if ! $PY selftest_v7.py > /tmp/v7_selftest.txt 2>&1; then
  tail -5 /tmp/v7_selftest.txt; for f in nightlive.py autosize.py; do cp -p $f.bak1202 $f; done
  echo "SELF-TEST FAILED - old files restored, nothing restarted"; exit 1
fi
tail -1 /tmp/v7_selftest.txt
# 5. show what the sizing will do tonight (prints only), then restart the night bot (it stays PAUSED until /resume)
$PY autosize.py --show
sudo systemctl restart nightlive && sleep 4 && systemctl is-active nightlive
echo "v7 INSTALLED. nlive is still paused: Sudip sends /resume in Telegram when he wants tonight's sale."
