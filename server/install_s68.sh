#!/bin/bash
# 31-Dec-2026 (Sudip 14:32 "Paper plus half size live"): STAGE 68.
#  1. LIVE, HALF SIZE: the TREND LEG. When BTC is at or beyond a strike sold by tonight's night sale, the bot sells one more option on that side,
#     1.5 x the expected move away (farther than everything sold, never one of our hedge strikes, bid 10 USD or more), HALF the open quantity of
#     that side, only with its own hedge on offer (50 % limit, the stage 67 way), once per side per night, tried every 5 minutes while BTC stays there.
#     Not in a halt / pause / loss-brake block / after a /cut / after emergency protection / in the last 20 minutes. Switch state/night_tleg.json.
#  2. PAPER + ALERT (trendpaper.py, read-only, cron every 5 minutes): Telegram alert when the chance of touching a sold strike reaches 25 %, 50 % and
#     at the touch; paper trend legs at FULL size (T = at the touch, E = at a 10 % chance, 2.5 x the move away). The old earlypaper watcher is switched off.
#  Self-tests first; restores everything on any failure. Refuses 22:30-02:45 IST or with an open night position.
#  Undo live part (read every tick, no restart): state/night_tleg.json {"on": false}.  Paper off: crontab -l | grep -v "# trendpaper" | crontab -
set -e
REF=${1:-main}
cd ~/deltabot
HM=$((10#$(TZ=Asia/Kolkata date +%H%M)))
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 245 ]; then echo "REFUSED: not between 22:30 and 02:45 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo unknown)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
m() { md5sum $1 | cut -c1-8; }
for f in nightlive.py wingmix.py s67.py s56.py; do [ -f $f ] || { echo "REFUSED: $f not found"; exit 1; }; done
if grep -q "stage 68" nightlive.py; then echo "already installed"; exit 0; fi
[ "$(m nightlive.py)" = "ab44df52" ] && [ "$(m s67.py)" = "37f7aaf0" ] || { echo "REFUSED: files are not the copies this stage was tested on: nightlive $(m nightlive.py) s67 $(m s67.py)"; exit 1; }
echo "before: nightlive $(m nightlive.py) wingmix $(m wingmix.py)"
for f in nightlive.py wingmix.py; do cp -p $f $f.bak1231s68; done
restore() {
  for f in nightlive.py wingmix.py; do cp -p $f.bak1231s68 $f; done
  rm -f state/night_tleg.json
  sudo systemctl restart nightlive nightv6; echo "RESTORED the old files - nothing changed"; exit 1; }
for f in s68.py s68_patch.py selftest_s68.py trendpaper.py selftest_trendpaper.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f.new || restore; done
[ "$(m s68.py.new)" = "ab499a80" ] && [ "$(m s68_patch.py.new)" = "7e7bb81a" ] && [ "$(m selftest_s68.py.new)" = "44bc9a10" ] && [ "$(m trendpaper.py.new)" = "4954d9f0" ] && [ "$(m selftest_trendpaper.py.new)" = "37a16f87" ] || { echo "a downloaded file differs from the tested copy"; restore; }
for f in s68.py s68_patch.py selftest_s68.py trendpaper.py selftest_trendpaper.py; do mv $f.new $f; done
./venv/bin/python s68_patch.py ~/deltabot || { echo "PATCH REFUSED"; restore; }
[ "$(m nightlive.py)" = "be1cfd09" ] || { echo "patched nightlive.py differs from the tested copy"; restore; }
./venv/bin/python -m py_compile nightlive.py wingmix.py s68.py trendpaper.py || restore
for t in selftest_s68 selftest_trendpaper selftest_s67 selftest_s66 selftest_s65 selftest_s63 selftest_s61 selftest_s60 selftest_s59 selftest_tail selftest_smart selftest_touch selftest_s58 selftest_s57 selftest_s56 selftest_s55 selftest_v7 selftest_npair selftest_oppfirst selftest_wingmix selftest_estop selftest_exitcheap selftest_killv7; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; grep FAIL logs/$t.txt | head -5; tail -n 5 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
./venv/bin/python - <<'PY' || restore
import json, os
def put(p, d):
    json.dump(d, open(p + '.tmp', 'w')); os.replace(p + '.tmp', p); print(p, open(p).read())
put('state/night_tleg.json', {"on": True, "k": 1.5, "f": 0.5})
p = 'state/earlypaper_cfg.json'
try: c = json.load(open(p))
except Exception: c = {}
c['on'] = False; put(p, c)
PY
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
[ "$(systemctl is-active nightlive)" = "active" ] || restore
OUT=$(./venv/bin/python trendpaper.py --show 2>&1 | cut -c1-300 | tail -n 4); echo "paper look: $OUT"
if echo "$OUT" | grep -q "trendpaper error"; then echo "PAPER WATCHER NOT SCHEDULED (its look failed) - the live part is installed"; else
  L="*/5 * * * * cd $HOME/deltabot && $HOME/deltabot/venv/bin/python trendpaper.py >> logs/trendpaper.log 2>&1 # trendpaper"
  { crontab -l 2>/dev/null | grep -v "# trendpaper" || true; echo "$L"; } | crontab -
  echo "cron lines: $(crontab -l | grep -c '# trendpaper')"; fi
echo "now: nightlive $(m nightlive.py) wingmix $(m wingmix.py)"
echo "S68 INSTALL DONE"
