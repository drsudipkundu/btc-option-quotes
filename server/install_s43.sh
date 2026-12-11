#!/bin/bash
# 11-Dec-2026 (Sudip 18:17): STAGE 43 - TAIL BUY. New nighttail.py + nightsmart.py (calls it; trigger B when money is short for the
#  next smart touch strangle; names "smart touch strangle 1 / 2" in messages). Once per night, >= 1 h to expiry: buy ONE option nearest
#  BTC in the run direction when BTC passes the last open protection on that side (A) or the next smart strangle cannot be paid for (B).
#  Size = locked loss / (expected move - price), cost <= 0.5 x tonight's net premium, within free money. Held to the 17:20 exit.
#  Switch state/night_tail.json {"on": true, "cap": 0.5, "min_left_s": 3600, "trig_a": true, "trig_b": true} - installed ON.
# Refuses 22:30-01:00 IST or with an open night position. Self-tests first; restores on failure.
set -e
REF=${1:-main}
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo 0)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
m() { md5sum $1 | cut -c1-8; }
echo "now: nightsmart $(m nightsmart.py) nighttouch $(m nighttouch.py) nightlive $(m nightlive.py)"
if [ "$(m nightsmart.py)" = "5785efa1" ] && [ -f nighttail.py ]; then echo "already installed - switch: $(cat state/night_tail.json 2>/dev/null)"; exit 0; fi
if [ "$(m nightsmart.py)" != "bacadd21" ] || [ "$(m nighttouch.py)" != "75aca700" ] || [ "$(m nightlive.py)" != "542092d2" ]; then
  echo "REFUSED: files on the server differ from the tested copies - nothing changed"; exit 1; fi
cp nightsmart.py nightsmart.py.bak1211s43; cp selftest_smart.py selftest_smart.py.bak1211s43
restore() { cp nightsmart.py.bak1211s43 nightsmart.py; cp selftest_smart.py.bak1211s43 selftest_smart.py; rm -f nighttail.py selftest_tail.py; echo '{"on": false}' > state/night_tail.json; sudo systemctl restart nightlive nightv6; echo "RESTORED the old files - nothing changed"; exit 1; }
for f in nightsmart.py nighttail.py selftest_smart.py selftest_tail.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f || restore; done
[ "$(m nightsmart.py)" = "5785efa1" ] && [ "$(m nighttail.py)" = "b0bf631d" ] || { echo "downloaded files differ from the tested copies"; restore; }
./venv/bin/python -m py_compile nightsmart.py nighttail.py || restore
for t in selftest_tail selftest_smart selftest_touch selftest_l3 selftest_supervisor selftest_wingmix selftest_pair selftest_oppfirst_live selftest_oppfirst selftest_v7 selftest_npair selftest_reports selftest_nosale; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; tail -n 12 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
echo '{"on": true, "cap": 0.5, "min_left_s": 3600, "trig_a": true, "trig_b": true}' > state/night_tail.json
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
echo "tail buy: $(cat state/night_tail.json)  smart 1: $(cat state/night_smart.json)  smart 2: $(cat state/night_smart3.json)"
md5sum nightsmart.py nighttail.py | cut -c1-12
echo "S43 TAIL BUY INSTALL DONE"
