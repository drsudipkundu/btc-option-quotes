#!/bin/bash
# 12-Dec-2026: READ-ONLY diagnosis part 2 (short output). Changes NOTHING.
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
echo "== wingretry night 1, put legs by hour (wing qty, sold qty, legs)"
sed -e 's/        hist.append(wings("PE"))/        hist.append((wings("PE"), sold("PE"), [(l["kind"], l["qty"], bool(l.get("closed"))) for l in n.S["legs"] if l["side"] == "PE"]))/' selftest_wingretry.py > diag_wr.py
timeout 200 ./venv/bin/python diag_wr.py 2>&1 | grep -E "put hedge by hour|AssertionError" | head -3 | cut -c1-900
rm -f diag_wr.py
for t in caution hedgerule letterbox livefl topup; do
  echo "== selftest_$t.py (changed $(date -r selftest_$t.py +%d-%b))"
  timeout 200 ./venv/bin/python selftest_$t.py > logs/diag_$t.txt 2>&1
  grep -E "Error|assert" logs/diag_$t.txt | tail -n 3 | cut -c1-300
  grep -B2 -E "^(AssertionError|NameError|FileNotFoundError|KeyError|TypeError)" logs/diag_$t.txt | grep -v Traceback | head -4 | cut -c1-300
done
echo "TESTDIAG2 DONE (nothing changed)"
