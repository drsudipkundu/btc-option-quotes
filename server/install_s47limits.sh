#!/bin/bash
# 13-Dec-2026 (Sudip 12:31 + 12:48 "(a)"): STAGE 47 - limits re-tied to the base for the FULL stack (smart strangles 1+2 + tail option).
#  autosize.py only (3 lines): one order 5 -> 6 x base, open at once 32 -> 40 x base (bought/night stays 24 x base),
#  sold per night = 18 x base and the 30% balance rule no longer limits it (still shown for information).
#  Basis: stage 44 history max sold 6.78 x, synthetic max 14.5 x base (+25 % headroom). Takes effect at the 23:22 autosize run.
#  Backup + restore on any failure. Refuses 22:30-01:00 IST.
set -e
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
M=$(md5sum autosize.py | cut -c1-8)
if [ "$M" != "3ac9ae47" ]; then echo "REFUSED: autosize.py is $M, not the checked 3ac9ae47 - nothing changed"; exit 1; fi
cp autosize.py autosize.py.bak1213s47
restore() { cp autosize.py.bak1213s47 autosize.py; echo "RESTORED autosize.py - nothing changed"; exit 1; }
./venv/bin/python - <<'PY' || restore
import re
p = "autosize.py"; s = open(p).read()
def one(pat, rep):
    global s
    s2, n = re.subn(pat, rep, s)
    assert n == 1, ("anchor not found once", pat, n)
    s = s2
one(r'a, b = \(5, 32\) if fm in \("f", "h"\) else \(3, 8\)', 'a, b = (6, 40) if fm in ("f", "h") else (3, 8)  # 13-Dec-2026 stage 47: full stack (smart strangles + tail)')
one(r'dflt = round\(16 \* max\(float\(base_eff\), float\(big or 0\)\), 3\)', 'dflt = round(18 * max(float(base_eff), float(big or 0)), 3)  # 13-Dec-2026 stage 47: 18 x base')
one(r'cap = max\(0\.01, min\(dflt, c30\)\)', 'cap = max(0.01, dflt)  # 13-Dec-2026 stage 47 (Sudip "a"): 18 x base replaces the 30% rule; c30 shown only')
one(r'\(30%% rule %\.3f, default %\.3f\)', '(18 x base; old 30%% rule would be %.3f; 18 x base = %.3f)')
open(p, "w").write(s)
print("patched")
PY
./venv/bin/python -m py_compile autosize.py || restore
./venv/bin/python - <<'PY' || restore
import autosize as A
L = A.limits_for(0.05)
print("limits_for(0.05):", L)
assert abs(L["max_order_btc"] - 0.30) < 1e-9 and abs(L["max_open_btc"] - 2.0) < 1e-9 and abs(L["max_bought_night_btc"] - 1.2) < 1e-9
r = A.capwrite(3859.0, 48000.0, 0.05, 0.05, True)
print("capwrite(show):", r)
assert "0.900" in r
r2 = A.capwrite(3859.0, 48000.0, 0.10, 0.10, True)
print("capwrite base 0.10:", r2); assert "1.800" in r2
print("STAGE 47 CHECKS OK")
PY
for t in selftest_size selftest_v7 selftest_qtycap; do
  [ -f $t.py ] && { ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; tail -n 8 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; }
done
echo "what 23:22 would do now:"; ./venv/bin/python autosize.py --show 2>&1 | tail -n 5 | cut -c1-220
md5sum autosize.py | cut -c1-12
echo "S47 LIMITS INSTALL DONE"
