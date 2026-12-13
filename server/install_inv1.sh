#!/bin/bash
# 13-Dec-2026: READ-ONLY inventory part 1 - every limit / cap / ceiling / brake VALUE on the server (state files). Changes NOTHING.
cd ~/deltabot
for f in limits night_brake autosize sizing_v7 night_smart night_smart3 night_tail night_touch night_wingmix supervisor_cfg sweep sweep_cfg emergency_cfg estop control; do
  [ -f state/$f.json ] && echo "$f: $(head -c 330 state/$f.json | tr '\n' ' ')"
done
ls state/*.json | sed 's#state/##' | tr '\n' ' ' | cut -c1-900; echo
echo "INV1 DONE (nothing changed)"
