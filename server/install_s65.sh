#!/bin/bash
# 30-Dec-2026 (Sudip 17:37 "Bot is sending spam mails", 17:54 "Yes"): STAGE 65 - after 17:30 the bot no longer tries to close options that have expired.
#  Before: a leftover far option without a buyer gave one "close error" mail every 20 seconds from 17:30 to 17:40 (and without end if sales were stopped).
#  Now: it waits quietly and finishes the night at 17:40. No trading rule changes. Changes nightlive.py only (one block).
#  Self-tests first; restores everything on any failure. Refuses 22:30-02:45 IST or with an open night position.
#  Undo: cp -p nightlive.py.bak1230s65 nightlive.py ; sudo systemctl restart nightlive nightv6
set -e
REF=${1:-main}
cd ~/deltabot
HM=$((10#$(TZ=Asia/Kolkata date +%H%M)))
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 245 ]; then echo "REFUSED: not between 22:30 and 02:45 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo unknown)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
m() { md5sum $1 | cut -c1-8; }
for f in nightlive.py nightlogic.py s63.py s61.py; do [ -f $f ] || { echo "REFUSED: $f not found"; exit 1; }; done
if grep -q "stage 65" nightlive.py; then echo "already installed"; exit 0; fi
[ "$(m nightlive.py)" = "78520172" ] || { echo "REFUSED: nightlive.py ($(m nightlive.py)) is not the copy this stage was tested on (stage 63)"; exit 1; }
cp -p nightlive.py nightlive.py.bak1230s65
restore() {
  cp -p nightlive.py.bak1230s65 nightlive.py
  sudo systemctl restart nightlive nightv6; echo "RESTORED the old file - nothing changed"; exit 1; }
for f in s65_patch.py selftest_s65.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f || restore; done
[ "$(m s65_patch.py)" = "c399b478" ] || { echo "s65_patch.py differs from the tested copy"; restore; }
[ "$(m selftest_s65.py)" = "ed33628e" ] || { echo "selftest_s65.py differs from the tested copy"; restore; }
./venv/bin/python s65_patch.py ~/deltabot || { echo "PATCH REFUSED"; restore; }
[ "$(m nightlive.py)" = "b3c07914" ] || { echo "patched nightlive.py ($(m nightlive.py)) differs from the tested copy"; restore; }
./venv/bin/python -m py_compile nightlive.py || restore
for t in selftest_s65 selftest_s63 selftest_s61 selftest_s60 selftest_s59 selftest_tail selftest_smart selftest_touch selftest_s58 selftest_s57 selftest_s56 selftest_s55 selftest_v7 selftest_npair selftest_estop selftest_exitcheap selftest_killv7; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; grep FAIL logs/$t.txt | head -5; tail -n 5 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
[ "$(systemctl is-active nightlive)" = "active" ] || restore
echo "now: nightlive $(m nightlive.py)"
echo "S65 INSTALL DONE"
