#!/bin/bash
# 12-Dec-2026 (Sudip 20:22 "Go"): READ-ONLY diagnosis of the 10 old self-tests that failed in check1211. Changes NOTHING.
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
for t in caution hedgerule letterbox livefl topup topup0230 topupside wing wingretry pair; do
  echo "=================== selftest_$t.py (last changed $(date -r selftest_$t.py +%d-%b 2>/dev/null))"
  timeout 240 ./venv/bin/python selftest_$t.py > logs/diag_$t.txt 2>&1; rc=$?
  echo "rc=$rc  checks passed: $(grep -c -i -E '^ok|PASS' logs/diag_$t.txt)"
  grep -n -i -E "FAIL|Error|assert|not ok|Traceback" logs/diag_$t.txt | head -n 6
  tail -n 14 logs/diag_$t.txt | cut -c1-220
done
echo "== file dates"; for f in nightlogic.py nightlive.py nightv7.py wingmix.py letterbox.py; do echo "$f $(md5sum $f | cut -c1-8) $(date -r $f '+%d-%b %H:%M')"; done
echo "TESTDIAG DONE (nothing changed)"
