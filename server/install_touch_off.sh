#!/bin/bash
# 10-Dec-2026 stage 38: touch strangle OFF (state/night_touch.json "on": false) and third leg kept OFF (state/night_l3.json mode off).
# Reason: re-walk on the agreed engine (Delta expiry + Delta price level) - touch strangle raises worst night -4,425 -> -5,831 per 0.01,
# capital +33 %, no profit gain; third leg no gain. Both switches are read every tick: no restart needed. Size and other settings kept,
# so install_touch_on.sh brings it back exactly as it was.
cd ~/deltabot
python3 - <<'PY'
import json,os
def setk(p, k, v):
    try: c=json.load(open(p))
    except Exception: c={}
    c[k]=v; json.dump(c,open(p+'.tmp','w')); os.replace(p+'.tmp',p)
    print(p, 'now:', json.load(open(p)))
setk('state/night_touch.json', 'on', False)
setk('state/night_l3.json', 'mode', 'off')
PY
echo "TOUCH STRANGLE off, THIRD LEG off DONE"
