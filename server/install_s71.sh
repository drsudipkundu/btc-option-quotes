#!/bin/bash
# 1-Jan-2027 (Sudip 14:16 "Logic clear. Built it"): STAGE 71. The stop order on Delta is placed AT ONCE after every sale, before the hedge is
#  bought, and taken off (or made smaller) at once when the hedge is there. Until now it was placed at the bot's next one-minute look, so for
#  the ~30 seconds of the polite hedge buy there was no stop on Delta.
#   - all sold legs (main, opposite, smart strangles, third leg, trend leg) go through the same place in nightlive.py;
#   - a smart-strangle / third-leg / trend-leg option is sold when BTC is already past the main strike: its stop sits at ITS OWN strike +/- 0.5 %;
#     main and opposite legs keep the old rule (nearest sold strike of the side +/- 0.5 %);
#   - Delta refuses the stop, or the stop code fails: the sale stands and the hedge is bought all the same (message / log only).
#  Patches nightlive.py and estop_live.py (anchored, checked against the tested copies). Self-tests first; restores both files on any failure.
#  Refuses 22:30-02:45 IST or with an open night position. Needs stage 70 first (nightlive.py be1cfd09).
#  Undo: cp nightlive.py.bak0101s71 nightlive.py; cp estop_live.py.bak0101s71 estop_live.py; sudo systemctl restart nightlive nightv6
set -e
REF=${1:-main}
cd ~/deltabot
HM=$((10#$(TZ=Asia/Kolkata date +%H%M)))
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 245 ]; then echo "REFUSED: not between 22:30 and 02:45 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo unknown)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
m() { md5sum $1 | cut -c1-8; }
if [ "$(m nightlive.py)" = "34a902f8" ] && [ "$(m estop_live.py)" = "41519add" ]; then echo "already installed"; exit 0; fi
[ "$(m nightlive.py)" = "be1cfd09" ] && [ "$(m estop_live.py)" = "8414be4e" ] || { echo "REFUSED: files are not the copies this stage was tested on: nightlive $(m nightlive.py) estop_live $(m estop_live.py)"; exit 1; }
for f in nightlive.py estop_live.py; do cp -p $f $f.bak0101s71; done
restore() {
  for f in nightlive.py estop_live.py; do cp -p $f.bak0101s71 $f; done
  sudo systemctl restart nightlive nightv6; echo "RESTORED the old files - nothing changed"; exit 1; }
for f in s71_patch.py selftest_s71.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f.new || restore; done
[ "$(m s71_patch.py.new)" = "eb6a40a1" ] && [ "$(m selftest_s71.py.new)" = "45c5971b" ] || { echo "a downloaded file differs from the tested copy"; rm -f s71_patch.py.new selftest_s71.py.new; restore; }
for f in s71_patch.py selftest_s71.py; do mv $f.new $f; done
./venv/bin/python s71_patch.py ~/deltabot || { echo "PATCH REFUSED"; restore; }
[ "$(m nightlive.py)" = "34a902f8" ] && [ "$(m estop_live.py)" = "41519add" ] || { echo "patched files differ from the tested copies: nightlive $(m nightlive.py) estop_live $(m estop_live.py)"; restore; }
./venv/bin/python -m py_compile nightlive.py estop_live.py || restore
for t in selftest_s71 selftest_estop selftest_s70 selftest_s68 selftest_s67 selftest_s66 selftest_s58 selftest_s56 selftest_v7 selftest_smart selftest_touch selftest_l3 selftest_tail selftest_oppfirst selftest_npair selftest_wingmix; do
  if [ -f $t.py ]; then timeout 300 ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; grep -a FAIL logs/$t.txt | head -5; tail -n 5 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
[ "$(systemctl is-active nightlive)" = "active" ] || restore
echo "now: nightlive $(m nightlive.py) estop_live $(m estop_live.py)"
echo "S71 INSTALL DONE"
