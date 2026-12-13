#!/bin/bash
# 13-Dec-2026 (Sudip 13:37 "Ok"): STAGE 48 - account ceiling for today's strategy. Money the account must hold per 0.01 BTC of base =
#  margin of the full strategy (24 x base sold x 4.5 USD = 108 USD) + synthetic 2-year death-spiral drawdown (Rs 24,291 per 0.01 at
#  BTC 60,500 = 285.8 USD), scaled with the BTC price (about Rs 28,550 at BTC 48,200). Replaces the old v4 safe-balance figure.
#  The loss rule (Rs 25,000) is unchanged; base = the smaller of the two. autosize.py only. Backup + restore on failure. Refuses 22:30-01:00.
set -e
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
M=$(md5sum autosize.py | cut -c1-8)
if [ "$M" != "3da07e6a" ]; then echo "REFUSED: autosize.py is $M, not the stage 47b copy 3da07e6a - nothing changed"; exit 1; fi
cp autosize.py autosize.py.bak1213s48
restore() { cp autosize.py.bak1213s48 autosize.py; echo "RESTORED autosize.py - nothing changed"; exit 1; }
./venv/bin/python - <<'PY' || restore
import re
p = "autosize.py"; s = open(p).read()
s, n = re.subn(r'^(\s*)safe, safe_big = _sb\["safe"\], _sb\.get\("safe_big", _sb\["safe"\]\)\s*$',
               r'\1safe = safe_big = _s48(spot)  # 13-Dec-2026 stage 48: new account ceiling (old v4 figure was _sb["safe"])', s, flags=re.M)
assert n == 1, ("anchor safe line", n)
fn = '''def _s48(spot):
    """13-Dec-2026 stage 48 (Sudip): account ceiling money per 0.01 BTC of base = margin of the full strategy
    (24 x base sold x 4.5 USD = 108 USD) + synthetic death-spiral drawdown (Rs 24,291 per 0.01 at BTC 60,500 = 285.8 USD),
    scaled with the BTC price. Editable in state/ceiling_s48.json."""
    c = dict(margin_usd=108.0, loss_usd_ref=285.8, ref_spot=60500.0)
    try:
        c.update(json.load(open(os.path.join(HOME, "state", "ceiling_s48.json"))))
    except Exception:
        pass
    return float(c["margin_usd"]) + float(c["loss_usd_ref"]) * float(spot) / float(c["ref_spot"])


'''
s, n = re.subn(r'^def decide\(', fn + 'def decide(', s, count=1, flags=re.M)
assert n == 1, ("anchor decide", n)
open(p, "w").write(s); print("patched")
PY
./venv/bin/python -m py_compile autosize.py || restore
./venv/bin/python -c "
import autosize as A
v = A._s48(48198.0); print('needs per 0.01 at 48,198: %.1f USD = Rs %.0f' % (v, v * 85)); assert 330 < v < 341
print('ceiling at balance 3859 USD: %.2f BTC' % (3859 / v * 0.01))" || restore
for t in selftest_size selftest_v7 selftest_qtycap; do
  [ -f $t.py ] && { ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; tail -n 8 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; }
done
OUT=$(./venv/bin/python autosize.py --show 2>&1 | tail -n 4 | cut -c1-230); echo "what 23:22 would do now:"; echo "$OUT"
echo "$OUT" | grep -q "needs Rs 2[0-9],[0-9][0-9][0-9] per 0.01" || { echo "the new figure is not in use"; restore; }
md5sum autosize.py | cut -c1-12
echo "S48 CEILING INSTALL DONE"
