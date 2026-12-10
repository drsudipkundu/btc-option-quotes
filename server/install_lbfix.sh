#!/bin/bash
# 10-Dec-2026: letterbox fix - read the LAST 10 requests (not the first 10); warn when a new install replaces a waiting one.
# No bot is restarted; no trading file touched. Restores on failure.
set -e
REF=${1:-main}
cd ~/deltabot
A=$(md5sum letterbox.py | cut -c1-8); echo "now: letterbox $A"
if [ "$A" = "a1d4f284" ]; then echo "already installed"; exit 0; fi
[ "$A" = "d4e1685b" ] || { echo "REFUSED: letterbox.py differs from the tested copy - nothing changed"; exit 1; }
cp letterbox.py letterbox.py.bak1210lb
restore() { cp letterbox.py.bak1210lb letterbox.py; echo "RESTORED letterbox.py - nothing changed"; exit 1; }
for f in letterbox.py selftest_lbfix.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f.new || restore; done
[ "$(md5sum letterbox.py.new | cut -c1-8)" = "a1d4f284" ] || { rm -f letterbox.py.new; echo "downloaded file differs"; restore; }
./venv/bin/python -m py_compile letterbox.py.new || restore
mv selftest_lbfix.py.new selftest_lbfix.py
cp letterbox.py.new /tmp/lbtest_letterbox.py
mkdir -p /tmp/lbt && cp letterbox.py.new /tmp/lbt/letterbox.py && cp selftest_lbfix.py /tmp/lbt/ && ./venv/bin/python /tmp/lbt/selftest_lbfix.py > logs/selftest_lbfix.txt 2>&1 || { tail -n 8 logs/selftest_lbfix.txt; rm -f letterbox.py.new; restore; }
tail -n 1 logs/selftest_lbfix.txt
mv letterbox.py.new letterbox.py
md5sum letterbox.py | cut -c1-12
echo "LETTERBOX FIX DONE"
