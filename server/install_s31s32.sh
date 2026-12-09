#!/bin/bash
# 9-Dec-2026 (Sudip): one request for STAGE 31 (third leg, switch off), STAGE 32 (exit instead of protect, on) and
# STAGE 33 (night behaviour monitor, report + alarm only). Each stage checks, tests and restores itself; a stage runs even if
# the one before refuses, and the result of each is printed.
REF=${1:-main}
cd ~/deltabot
for s in install_l3.sh install_exitcheap.sh install_behmon.sh; do
  echo "===== $s"
  curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$s -o /tmp/$s && bash /tmp/$s $REF 2>&1 | tail -n 25
done
echo "===== edge gauge log (read only, last 4 nights)"
tail -n 5 logs/edge_gauge.csv 2>/dev/null | cut -c1-260
echo "S31+S32+S33 FINISHED"
