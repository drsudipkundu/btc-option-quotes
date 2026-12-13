#!/bin/bash
# 13-Dec-2026: READ-ONLY inventory part 2 - where base-tied numbers are SET in the server code. Changes NOTHING.
cd ~/deltabot
for f in guard.py autosize.py sizecalc.py control.py nightv7.py nightlogic.py sweep.py sweep_plus.py emergency.py estop.py supervisor.py; do
  [ -f $f ] || continue
  echo "== $f $(md5sum $f | cut -c1-8)"
  grep -n -i -E "max_order|max_open|max_sold|max_bought|daily_loss|cap30|ceiling|max_base|safe_usd|reserve|x base|\* *base|base *\*|mult|per_001|0\.3 \*|30 ?%" $f | grep -v "^\s*#" | cut -c1-150 | head -n 14
done
echo "INV2 DONE (nothing changed)"
