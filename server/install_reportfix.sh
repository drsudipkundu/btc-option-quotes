#!/bin/bash
# 19-Dec-2026 (Sudip 05:43 "Ok do it"): report text fix, reports.py only. No trading code, no restart. Restores the old file on any failure.
set -e
REF=${1:-main}
cd ~/deltabot
m() { md5sum $1 | cut -c1-8; }
if grep -q "report fix 19-Dec" reports.py; then echo "already installed"; exit 0; fi
cp -p reports.py reports.py.bak1219
restore() { cp -p reports.py.bak1219 reports.py; echo "RESTORED the old file - nothing changed"; exit 1; }
for f in reportfix_patch.py selftest_reportfix.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f || restore; done
[ "$(m reportfix_patch.py)" = "fea28697" ] || { echo "patch differs from the tested copy"; restore; }
[ "$(m selftest_reportfix.py)" = "5c98912c" ] || { echo "test differs from the tested copy"; restore; }
./venv/bin/python reportfix_patch.py ~/deltabot || restore
for t in selftest_reportfix selftest_reports; do ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; tail -n 5 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt)"; done
echo "--- the real plan report now (not sent):"; ./venv/bin/python reports.py show plan | grep -E "Rules tonight|not available|SIZE CALC" || true
echo "REPORT FIX INSTALL DONE"
