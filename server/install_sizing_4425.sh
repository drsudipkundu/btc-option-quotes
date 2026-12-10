#!/bin/bash
# 10-Dec-2026 (Sudip): drawdown sizing open-loss basis 5,388 -> 4,425 Rs per 0.01 (state/sizing_v7.json worst_open_per001_inr).
# Source: re-walk on the agreed engine (Delta expiry + Delta price level), stage 38 = touch strangle OFF + third leg OFF:
# worst open loss 4,425 per 0.01 at BTC 60,500 (25-Jul-2021). The nightly 23:22 autosize run reads it; no restart needed.
cd ~/deltabot
cp -p state/sizing_v7.json state/sizing_v7.json.bak1210 2>/dev/null && echo "backup state/sizing_v7.json.bak1210"
python3 - <<'PY'
import json,os
p='state/sizing_v7.json'
c=json.load(open(p)); old=c.get('worst_open_per001_inr')
c['worst_open_per001_inr']=4425
json.dump(c,open(p+'.tmp','w')); os.replace(p+'.tmp',p)
print('worst_open_per001_inr', old, '->', json.load(open(p))['worst_open_per001_inr'])
PY
[ -x venv/bin/python ] && venv/bin/python autosize.py --show 2>&1 | tail -5
echo "SIZING BASIS 4425 DONE"
