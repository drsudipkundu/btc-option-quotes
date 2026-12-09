#!/bin/bash
# 9-Dec-2026 (Sudip): STAGE 31 - THIRD LEG (nightl3.py, moved side only, hedged), installed with the switch OFF,
#  + STAGE 34 - TOUCH STRANGLE MONEY CHECK (nighttouch.py): each side sells only what the free money in the account covers.
#  When BTC touches the OUTER sold strike of the touch strangle: sell the moving side only, protected, same quantity as the
#  touch strangle, chain-aware pair (protection first, only what the book takes), never on a strike held as protection.
#  Switch state/night_l3.json  mode = off | on | auto (auto = fires at the touch only for what the free money covers then).
# Refuses 22:30-01:00 IST or with an open night position. Self-tests first; restores the old files on any failure.
set -e
REF=${1:-main}
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo 0)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
M=$(md5sum nighttouch.py | cut -c1-8)
echo "nighttouch.py now: $M"
if [ "$M" = "7d2a0e03" ] && [ -f nightl3.py ]; then echo "already installed - switch: $(cat state/night_l3.json 2>/dev/null)"; exit 0; fi
if [ "$M" != "f33efc21" ]; then echo "REFUSED: nighttouch.py on the server differs from the tested copy (f33efc21) - nothing changed"; exit 1; fi
cp nighttouch.py nighttouch.py.bak1209l3
cp selftest_touch.py selftest_touch.py.bak1209l3 2>/dev/null || true
restore() { cp nighttouch.py.bak1209l3 nighttouch.py; [ -f selftest_touch.py.bak1209l3 ] && cp selftest_touch.py.bak1209l3 selftest_touch.py; rm -f nightl3.py selftest_l3.py; echo "RESTORED the old file - nothing changed"; exit 1; }
[ -f state/night_l3.json ] || echo '{"mode": "off"}' > state/night_l3.json
for f in nightl3.py nighttouch.py selftest_l3.py selftest_touch.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f || restore; done
[ "$(md5sum nightl3.py | cut -c1-8)" = "6a3e8536" ] && [ "$(md5sum nighttouch.py | cut -c1-8)" = "7d2a0e03" ] || { echo "downloaded files differ from the tested copies"; restore; }
./venv/bin/python -m py_compile nightl3.py nighttouch.py || restore
for t in selftest_l3 selftest_touch selftest_pair selftest_oppfirst_live selftest_oppfirst selftest_v7 selftest_npair selftest_estop selftest_killv7 selftest_edgehook; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; tail -n 12 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
echo "third leg switch: $(cat state/night_l3.json)"
md5sum nighttouch.py nightl3.py | cut -c1-12
echo "touch strangle settings: $(cat state/night_touch.json 2>/dev/null) (money check on by default)"
echo "L3 + TOUCH MONEY CHECK INSTALL DONE (third leg switch off)"
