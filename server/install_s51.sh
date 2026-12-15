#!/bin/bash
# 15-Dec-2026 (Sudip 08:29 "Yes built"): STAGE 51
#  A. Strike distance uses the LOWER of HV14 and the market's own IV at tonight's reference strike (state/night_ivmin.json "on").
#     14-Dec night: HV14 0.94 aimed at call 50,400 (bid 4.3, no sale); market IV 0.74 -> 49,600 (bid 10).
#  B. Tail option: spend cap from the heat gauge (last-2h vol / 14-day vol): cool 0.25, warm 0.5, hot 0.75 x tonight's net premium,
#     and HELD TO EXPIRY (lock 1000 = the trail never fires).  State: night_tail.json heat=true, lock=1000.
#  Backtest real Delta 2024-26: 4,288 -> 4,359/yr, worst -947 -> -938; crash model worst -3,275 -> -1,567, capital 4,093 -> 2,238.
#  Rule 9: better at 4/3/2.5/2 % and MIX.  Self-tests first; restores everything on any failure.
#  Refuses 22:30-01:00 IST or with an open night position.
#  Undo: night_ivmin.json {"on": false}; night_tail.json "heat": false, "lock": 2.0 (read every tick, no restart needed).
set -e
REF=${1:-main}
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo 0)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
m() { md5sum $1 | cut -c1-8; }
for f in nightlive.py nightv7.py nighttail.py; do [ -f $f ] || { echo "REFUSED: $f not found"; exit 1; }; done
if grep -q "import s51 as" nightlive.py; then echo "already installed: $(cat state/night_ivmin.json 2>/dev/null) | $(cat state/night_tail.json)"; exit 0; fi
echo "now: nightlive $(m nightlive.py) nightv7 $(m nightv7.py) nighttail $(m nighttail.py)"
for f in nightlive.py nightv7.py nighttail.py; do cp -p $f $f.bak1215s51; done
cp -p state/night_tail.json state/night_tail.json.bak1215s51
restore() {
  for f in nightlive.py nightv7.py nighttail.py; do cp -p $f.bak1215s51 $f; done
  cp -p state/night_tail.json.bak1215s51 state/night_tail.json; rm -f state/night_ivmin.json
  sudo systemctl restart nightlive nightv6; echo "RESTORED the old files - nothing changed"; exit 1; }
for f in s51.py s51_patch.py selftest_s51.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f || restore; done
[ "$(m s51.py)" = "96d9f114" ] || { echo "s51.py differs from the tested copy"; restore; }
[ "$(m s51_patch.py)" = "d45260ef" ] || { echo "s51_patch.py differs from the tested copy"; restore; }
./venv/bin/python selftest_s51.py > logs/selftest_s51.txt 2>&1 || { echo "FAILED selftest_s51"; tail -n 8 logs/selftest_s51.txt; restore; }
echo "selftest_s51: $(tail -n 1 logs/selftest_s51.txt)"
./venv/bin/python s51_patch.py ~/deltabot || { echo "PATCH REFUSED"; restore; }
./venv/bin/python -m py_compile nightlive.py nightv7.py nighttail.py s51.py || restore
echo '{"on": true}' > state/night_ivmin.json
for t in selftest_tail selftest_smart selftest_v7 selftest_reports selftest_nosale selftest_exitgate selftest_exitcheap; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; tail -n 12 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
./venv/bin/python - <<'PY'
import json
p='state/night_tail.json'
c=json.load(open(p)); c.update(heat=True, lock=1000, heat_h1=1.0, heat_h2=2.0, cap_cool=0.25, cap_warm=0.5, cap_hot=0.75)
json.dump(c, open(p,'w')); print('night_tail.json', c)
PY
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
echo "S51 INSTALL DONE"
