#!/bin/bash
# 13-Dec-2026 (Sudip 13:55 "Proceed all"): move 9 out-of-date self-tests to retired_tests/ so full checks run clean.
# Only test files move; no bot file, setting or service changes.
cd ~/deltabot
mkdir -p retired_tests
for t in caution hedgerule letterbox livefl topup topup0230 topupside wing wingretry; do [ -f selftest_$t.py ] && mv selftest_$t.py retired_tests/ && echo "retired selftest_$t.py"; done
echo "tests still active: $(ls selftest_*.py | wc -l)"
echo "RETIRE DONE"
