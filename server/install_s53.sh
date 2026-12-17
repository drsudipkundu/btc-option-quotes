#!/bin/bash
# 17-Dec-2026 (Sudip 09:43 "Please proceed"): STAGE 53 - two protections for thin-premium / calm nights, each with its own switch.
#  A. pmin 20: when the option being sold bids below 20 USD, the x1.5 flag boost is not applied and the extra boost sale is not made
#     (state/night_pmin.json {"on": true, "pmin": 20}).  Never cuts below the planned size.
#  B. calm-night tail: when HV14 < 0.35 the tail option's cost cap is x4 (night_tail.json calm_h 0.35, calm_k 4).
#  Backtest stage 52 -> both (Rs/0.01): real Delta 4,622 -> 4,254/yr, worst night -938 -> -434 (every protection level);
#  stress open loss -4,963 -> -3,394, stress drawdown 9,468 -> 5,664, stress profit 4,265 -> 4,198.
#  Sizing figure (4,963) is NOT changed here.  Self-tests first; restores everything on any failure.
#  Refuses 22:30-01:00 IST or with an open night position.
#  Undo (read every tick, no restart): night_pmin.json {"on": false}; night_tail.json "calm_h": 0.
set -e
REF=${1:-6d2cfdc}
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo 0)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
m() { md5sum $1 | cut -c1-8; }
for f in nightlive.py nighttail.py s51.py; do [ -f $f ] || { echo "REFUSED: $f not found"; exit 1; }; done
if grep -q "import s53 as" nightlive.py; then echo "already installed: $(cat state/night_pmin.json 2>/dev/null) | $(cat state/night_tail.json)"; exit 0; fi
echo "now: nightlive $(m nightlive.py) nighttail $(m nighttail.py)"
for f in nightlive.py nighttail.py; do cp -p $f $f.bak1217s53; done
cp -p state/night_tail.json state/night_tail.json.bak1217s53
restore() {
  for f in nightlive.py nighttail.py; do cp -p $f.bak1217s53 $f; done
  cp -p state/night_tail.json.bak1217s53 state/night_tail.json; rm -f state/night_pmin.json
  sudo systemctl restart nightlive nightv6; echo "RESTORED the old files - nothing changed"; exit 1; }
for f in s53.py s53_patch.py selftest_s53.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f || restore; done
[ "$(m s53.py)" = "2b9751d3" ] || { echo "s53.py differs from the tested copy"; restore; }
[ "$(m s53_patch.py)" = "e6fba52d" ] || { echo "s53_patch.py differs from the tested copy"; restore; }
./venv/bin/python selftest_s53.py > logs/selftest_s53.txt 2>&1 || { echo "FAILED selftest_s53"; tail -n 8 logs/selftest_s53.txt; restore; }
echo "selftest_s53: $(tail -n 1 logs/selftest_s53.txt)"
./venv/bin/python s53_patch.py ~/deltabot || { echo "PATCH REFUSED"; restore; }
./venv/bin/python -m py_compile nightlive.py nighttail.py s53.py || restore
for t in selftest_s51 selftest_s52 selftest_tail selftest_smart selftest_v7 selftest_reports selftest_nosale selftest_exitgate selftest_exitcheap; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; tail -n 12 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
echo '{"on": true, "pmin": 20}' > state/night_pmin.json
./venv/bin/python - <<'PY'
import json
p='state/night_tail.json'
c=json.load(open(p)); c.update(calm_h=0.35, calm_k=4)
json.dump(c, open(p,'w')); print('night_tail.json', c)
PY
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
echo "now: nightlive $(m nightlive.py) nighttail $(m nighttail.py) | pmin $(cat state/night_pmin.json)"
echo "S53 INSTALL DONE"
