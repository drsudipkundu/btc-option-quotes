#!/bin/bash
# 7-Dec-2026: EDGE GAUGE size-up switch off (state/night_edge.json). Read by the live seller at each night's first sale; no restart needed.
cd ~/deltabot
python3 - <<'PY'
import json,os
p='state/night_edge.json'
try: c=json.load(open(p))
except Exception: c={}
c['on']=False
json.dump(c,open(p+'.tmp','w')); os.replace(p+'.tmp',p)
print('switch now:',json.load(open(p)))
PY
echo "EDGE SWITCH off DONE"
