#!/bin/bash
# 13-Dec-2026 (Sudip 13:19 "Yes correct these multiplier"): STAGE 47b - limits sized for the FULL rules, not only the backtest peak.
#  Worst full night by the rules: trend 4.5 + opposite 1 + smart strangle 1 9 + smart strangle 2 9 = 23.5 x base sold, ~24.2 x bought.
#  autosize.py only: sold/night 18 -> 24 x base, bought/night 24 -> 26 x base, open at once 40 -> 50 x base, one order stays 6 x base.
#  From the 23:22 run. Backup + restore on failure. Refuses 22:30-01:00 IST.
set -e
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
M=$(md5sum autosize.py | cut -c1-8)
if [ "$M" != "64a1a8fa" ]; then echo "REFUSED: autosize.py is $M, not the stage 47 copy 64a1a8fa - nothing changed"; exit 1; fi
cp autosize.py autosize.py.bak1213s47b
restore() { cp autosize.py.bak1213s47b autosize.py; echo "RESTORED autosize.py - nothing changed"; exit 1; }
./venv/bin/python - <<'PY' || restore
import re
p = "autosize.py"; s = open(p).read()
def one(pat, rep, n_min=1):
    global s
    s2, n = re.subn(pat, rep, s)
    assert n >= n_min, ("anchor not found", pat, n)
    s = s2
one(r'a, b = \(6, 40\) if fm in \("f", "h"\) else \(3, 8\)', 'a, b = (6, 50) if fm in ("f", "h") else (3, 8)')
one(r'max_bought_night_btc=round\(24 \* base, 3\)', 'max_bought_night_btc=round(26 * base, 3)')
one(r'dflt = round\(18 \* max\(', 'dflt = round(24 * max(')
one(r'18 x base', '24 x base', 2)
open(p, "w").write(s); print("patched")
PY
./venv/bin/python -m py_compile autosize.py || restore
./venv/bin/python - <<'PY' || restore
import autosize as A
L = A.limits_for(0.04); print("limits_for(0.04):", L)
assert abs(L["max_order_btc"] - 0.24) < 1e-9 and abs(L["max_open_btc"] - 2.0) < 1e-9 and abs(L["max_bought_night_btc"] - 1.04) < 1e-9
r = A.capwrite(3859.0, 48000.0, 0.04, 0.04, True); print("capwrite(show):", r); assert "0.960" in r
print("STAGE 47b CHECKS OK")
PY
for t in selftest_size selftest_v7 selftest_qtycap; do
  [ -f $t.py ] && { ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; tail -n 8 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; }
done
echo "what 23:22 would do now:"; ./venv/bin/python autosize.py --show 2>&1 | tail -n 4 | cut -c1-220
md5sum autosize.py | cut -c1-12
echo "S47b LIMITS INSTALL DONE"
