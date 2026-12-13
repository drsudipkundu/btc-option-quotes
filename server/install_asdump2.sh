#!/bin/bash
# 13-Dec-2026: READ-ONLY - where autosize.py gets the "money needed per 0.01 BTC" (for the new account ceiling). Changes NOTHING.
cd ~/deltabot
grep -n -E "safe|decide\(|needs %s|sizecalc|SC\.|import" autosize.py | sed 's/^/|/' | cut -c1-190 | head -n 30
echo "ASDUMP2 DONE (nothing changed)"
