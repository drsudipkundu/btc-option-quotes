#!/bin/bash
# 11-Dec-2026 (Sudip 20:37 "Accepted"): STAGE 45 - SIZING SETTINGS ONLY (no code change).
#  state/sizing_v7.json: worst open loss per 0.01 BTC 4,425 -> 5,137 (stage 44 on synthetic real-like data), x 1.25 kept;
#  profit step Rs 25,000 x half -> every Rs 12,500 of profit adds the FULL Rs 12,500 to the accepted drawdown. Start Rs 25,000 kept.
#  Profit counter (pnl0) kept. Read by autosize.py at 23:22. Backup + restore on failure.
set -e
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
F=state/sizing_v7.json
[ -f $F ] && cp $F $F.bak1211s45
echo "before: $(cat $F 2>/dev/null)"
./venv/bin/python - <<'PY' || { [ -f state/sizing_v7.json.bak1211s45 ] && cp state/sizing_v7.json.bak1211s45 state/sizing_v7.json; echo "RESTORED - nothing changed"; exit 1; }
import json, sizing_v7 as SZ
c = SZ.load()
assert c.get("mode") == "drawdown" and c.get("basis") == "open", c
c.update(worst_open_per001_inr=5137.0, open_mult=1.25, step_profit_inr=12500.0, share=1.0, accepted_dd_inr=25000.0)
SZ.save(c)
c2 = SZ.load()
d = SZ.dd_base(c2, 60500, 0, 85); d1 = SZ.dd_base(c2, 60500, 12500 / 85.0 + 0.01, 85); d2 = SZ.dd_base(c2, 60500, 25000 / 85.0 + 0.01, 85)
print("check at BTC 60,500: profit 0 -> %.2f, 12,500 -> %.2f (accepted %d), 25,000 -> %.2f (accepted %d)" % (d["base"], d1["base"], d1["accepted"], d2["base"], d2["accepted"]))
assert d["accepted"] == 25000 and d1["accepted"] == 37500 and d2["accepted"] == 50000
print("after:", json.dumps(c2))
PY
./venv/bin/python selftest_v7.py > logs/selftest_v7.txt 2>&1 || { cp $F.bak1211s45 $F; echo "selftest_v7 FAILED - RESTORED"; tail -5 logs/selftest_v7.txt; exit 1; }
echo "selftest_v7: $(tail -n 1 logs/selftest_v7.txt)"
echo "what 23:22 would do now:"; ./venv/bin/python autosize.py --show 2>&1 | tail -4
echo "S45 SIZING INSTALL DONE"
