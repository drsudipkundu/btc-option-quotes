#!/bin/bash
# 21-Dec-2026 (Sudip 09:31 "Yes"): five recorder / paper services were installed with a blank user name, so they run as root and use
# /root/deltabot instead of ~/deltabot. This gives them the right user, brings their data over (merge, nothing overwritten, root's copy is
# left in place), corrects the Binance liquidation address, and adds their folders to the daily Drive copy.
# Only these five are restarted. No live bot, no order, no key touched.  Refuses 22:30-02:45 IST.  Safe to run twice.
set -eo pipefail
ME=$(id -un); REF=${1:-main}; cd ~/deltabot; PY=$HOME/deltabot/venv/bin/python; U=/etc/systemd/system
S="entry-shadow netpaper signalliq slope-shadow strikelog"
HM=$((10#$(TZ=Asia/Kolkata date +%H%M)))
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 245 ]; then echo "REFUSED: not between 22:30 and 02:45 IST"; exit 1; fi
[ "$ME" != root ] || { echo "REFUSED: running as root"; exit 1; }
T=$(mktemp -d)
for f in rootfix_merge.py signal_liq.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $T/$f; done
[ "$(md5sum $T/rootfix_merge.py | cut -c1-8)" = "4492d24b" ] && [ "$(md5sum $T/signal_liq.py | cut -c1-8)" = "ff3f89bb" ] || { echo "REFUSED: files differ from the tested copy"; exit 1; }
for s in $S; do [ -f $U/$s.service ] || { echo "REFUSED: $s.service not found"; exit 1; }; done
cp -p signal_liq.py signal_liq.py.bak1221; cp -p drivesync.sh drivesync.sh.bak1221
for s in $S; do sudo cp -pn $U/$s.service $U/$s.service.bak1221 2>/dev/null || true; done
undo() { trap - ERR; echo "FAILED - putting everything back"; for s in $S; do sudo cp -p $U/$s.service.bak1221 $U/$s.service; done
  cp -p signal_liq.py.bak1221 signal_liq.py; cp -p drivesync.sh.bak1221 drivesync.sh; sudo systemctl daemon-reload; sudo systemctl restart $S; exit 1; }
trap undo ERR
sudo systemctl stop $S
echo "data:"
for d in entry_shadow slope_shadow strikelog logs/signal; do
  sudo test -d /root/deltabot/$d || { echo "  $d: nothing under root"; continue; }
  mkdir -p $T/$d; sudo cp -r /root/deltabot/$d/. $T/$d/; sudo chown -R "$ME" $T/$d
  sudo chown -R "$ME" ~/deltabot/$d 2>/dev/null || true
  $PY $T/rootfix_merge.py $T/$d ~/deltabot/$d
done
cp $T/signal_liq.py signal_liq.py; $PY -m py_compile signal_liq.py
sed -i 's#logs/netpaper_track.csv logs/signal; do#logs/netpaper_track.csv logs/signal entry_shadow strikelog slope_shadow; do#' drivesync.sh; bash -n drivesync.sh
for s in $S; do sudo sed -i "s/^User=[[:space:]]*\$/User=$ME/" $U/$s.service; done
sudo systemctl daemon-reload; sudo systemctl start $S
sleep 100
trap - ERR
BAD=0
for s in $S; do
  a=$(systemctl is-active $s || true); u=$(systemctl show -p User --value $s); n=$(systemctl show -p NRestarts --value $s)
  echo "$s: $a, user $u, restarts $n"; [ "$a" = active ] && [ "$u" = "$ME" ] && [ "$n" = 0 ] || BAD=1
done
echo "newest files:"; for d in entry_shadow slope_shadow strikelog logs/signal; do echo "  $d: $(find $d -type f -printf '%TH:%TM %f %s\n' 2>/dev/null | sort -r | head -2 | tr '\n' ';')"; done
echo "  netpaper state: $(ls -la --time-style=+%d-%b_%H:%M state/netpaper_state.json 2>/dev/null | awk '{print $6}' || true)"
echo "liquidations by exchange so far: $(cut -d, -f2 logs/signal/liquidations.csv 2>/dev/null | sort | uniq -c | tr '\n' ' ' || true)"
echo "switched off by Telegram: $(cat state/bots_off.json 2>/dev/null || echo none)"
for s in $S; do sudo journalctl -u $s --since "-95 s" --no-pager -o cat 2>/dev/null | grep -iE 'error|fail|Traceback|denied' | tail -2 | sed "s/^/  $s log: /" || true; done
echo "drivesync covers the folders: $(grep -c 'entry_shadow strikelog slope_shadow' drivesync.sh || true) | nightlive: $(systemctl is-active nightlive) | crashbook: $(systemctl is-active crashbook-recorder) | bnbook: $(systemctl is-active bnbook-recorder)"
[ $BAD = 0 ] && echo "ROOT FIX OK" || { echo "ROOT FIX: something above needs a look (nothing was deleted)"; exit 1; }
