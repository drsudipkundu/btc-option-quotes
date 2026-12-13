#!/bin/bash
# 13-Dec-2026: READ-ONLY inventory part 3 - who uses the daily loss limit, and how the 30% sold-per-night cap is worked out. Changes NOTHING.
cd ~/deltabot
echo "== guard.py lines 55-75"; sed -n 55,75p guard.py | cut -c1-160
echo "== callers of the daily-loss check"
grep -n -E "daily_loss|guard\.(daily|loss|halt)|def daily" *.py | grep -v "^selftest" | cut -c1-170 | head -n 12
echo "== cap30 / 30% rule"
grep -n -E "cap30|30 ?%|0\.30|0\.3\b" *.py | grep -v "^selftest" | grep -i -E "sold|cap|limit|rule" | cut -c1-170 | head -n 14
echo "INV3 DONE (nothing changed)"
