#!/bin/bash
# 29-Nov-2026 (Sudip 09:32 "raise the base ceiling from 0.40 to 0.50"): automatic-base ceiling limit and setting 0.40 -> 0.50 BTC. Already applied by hand on the server 29-Nov 09:34; kept so the change is reproducible.
set -e
H=$(TZ=Asia/Kolkata date +%H%M)
if [ "$H" -ge 2230 ] || [ "$H" -lt 100 ]; then echo "REFUSED: 22:30-01:00 IST"; exit 1; fi
cd ~/deltabot
A='        if not (c == 0 or 0.01 <= c <= 0.40):'
B='        if not (c == 0 or 0.01 <= c <= 0.50):'
if grep -qF "$B" autosize.py; then echo "limit already 0.50"; else
  N=$(grep -cF "$A" autosize.py || true)
  if [ "$N" != "1" ]; then echo "STOP: ceiling limit line found $N times - NOTHING CHANGED"; exit 1; fi
  cp autosize.py autosize.py.bak1129c
  ./venv/bin/python - <<'PY'
p="autosize.py"; s=open(p).read()
s=s.replace("        if not (c == 0 or 0.01 <= c <= 0.40):","        if not (c == 0 or 0.01 <= c <= 0.50):").replace("0 (off) or 0.01 to 0.40 BTC","0 (off) or 0.01 to 0.50 BTC")
open(p,"w").write(s)
PY
  ./venv/bin/python -m py_compile autosize.py || { cp autosize.py.bak1129c autosize.py; echo "RESTORED - nothing changed"; exit 1; }
fi
./venv/bin/python autosize.py --ceiling 0.50
./venv/bin/python autosize.py --show | tail -3
echo "CEILING 0.50 INSTALL DONE (used from the 23:22 check)"
