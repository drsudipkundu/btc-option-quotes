#!/bin/bash
# 10-Dec-2026: touch strangle back ON (state/night_touch.json "on": true), size unchanged (half size since 7-Dec unless changed).
# Third leg is NOT switched on by this (its own switch state/night_l3.json stays as it is). Read every tick: no restart needed.
cd ~/deltabot
python3 - <<'PY'
import json,os
p='state/night_touch.json'
try: c=json.load(open(p))
except Exception: c={}
c['on']=True
json.dump(c,open(p+'.tmp','w')); os.replace(p+'.tmp',p)
print(p, 'now:', json.load(open(p)))
PY
echo "TOUCH STRANGLE on DONE"
