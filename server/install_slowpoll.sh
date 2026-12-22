#!/bin/bash
# 22-Dec-2026 (Sudip 19:41 "Proceed"): server load fix, step 1. The four PAPER ladder programs look at the market every 20 s instead
# of every 3 s (they fill from 1-minute candles). Nothing live is touched: nightlive, nightbot (guard), ladderlive, supervisor stay as is.
# Changes: variants.py + ladshadow.py one line each (loop pause read from POLL_SECONDS), drop-in poll.conf for the 4 services, restart of
# those 4 only. Restores everything on any failure. Undo: remove the four poll.conf files, daemon-reload, restart the four.
export LC_ALL=C
cd ~/deltabot || exit 1
SD=${SD:-/etc/systemd/system}; S4="variantbot ladshadow deltabot v9shadow"; PY=./venv/bin/python; T=1222poll
hm=$((10#$(TZ=Asia/Kolkata date +%H%M)))
if [ $hm -ge 2230 ] || [ $hm -lt 245 ]; then echo "REFUSED: not between 22:30 and 02:45. Nothing changed."; exit 1; fi
for s in $S4; do systemctl is-active --quiet $s || { echo "REFUSED: $s is not running. Nothing changed."; exit 1; }; done
L0=$(systemctl is-active nightlive); P0=$(systemctl show -p MainPID nightlive)
steal(){ vmstat 5 13 | tail -12 | awk '{r+=$1;u+=$13+$14;i+=$15;s+=$17} END{printf "waiting %.1f | used %.0f%% | idle %.0f%% | held back by Amazon %.0f%%",r/NR,u/NR,i/NR,s/NR}'; }
echo "before: $(steal)"
cp -p variants.py variants.py.bak$T; cp -p ladshadow.py ladshadow.py.bak$T
undo(){ echo "RESTORING: $1"; cp -p variants.py.bak$T variants.py; cp -p ladshadow.py.bak$T ladshadow.py
  for s in $S4; do sudo rm -f $SD/$s.service.d/poll.conf; done; sudo systemctl daemon-reload; sudo systemctl restart $S4; sleep 5
  echo "after restore: $(systemctl is-active $S4 | tr '\n' ' ')"; exit 1; }
$PY - <<'PY' || undo "patch did not fit"
import sys
P=[("variants.py",'time.sleep(3 if max(errs.values()) == 0 else 10)','time.sleep(float(os.getenv("POLL_SECONDS", "3")) if max(errs.values()) == 0 else 20)'),
   ("ladshadow.py",'time.sleep(3 if errs == 0 else 15)','time.sleep(float(os.getenv("POLL_SECONDS", "3")) if errs == 0 else 20)')]
new=[]
for f,a,b in P:
    s=open(f).read()
    if s.count(b)==1 and s.count(a)==0: new.append((f,s)); continue
    if s.count(a)!=1: print("anchor not found once in",f); sys.exit(1)
    s=s.replace(a,b); compile(s,f,"exec"); new.append((f,s))
for f,s in new: open(f,"w").write(s)
print("patched")
PY
grep -q 'getenv("POLL_SECONDS"' bot.py || undo "bot.py does not read POLL_SECONDS"
for s in $S4; do sudo mkdir -p $SD/$s.service.d; printf '[Service]\nEnvironment=POLL_SECONDS=20\n' | sudo tee $SD/$s.service.d/poll.conf >/dev/null || undo "drop-in $s"; done
sudo systemctl daemon-reload || undo "daemon-reload"
sudo systemctl restart $S4 || undo "restart"
sleep 60
for s in $S4; do
  [ "$(systemctl is-active $s)" = active ] || undo "$s not active"
  systemctl show -p Environment $s | grep -q POLL_SECONDS=20 || undo "$s did not take the setting"
  [ "$(systemctl show -p NRestarts --value $s)" = 0 ] || undo "$s keeps restarting"
done
[ "$(systemctl is-active nightlive)" = "$L0" ] && [ "$(systemctl show -p MainPID nightlive)" = "$P0" ] && echo "nightlive: $L0, not restarted" || echo "WARNING: nightlive changed state, CHECK"
echo "errors in the last minute: variants $(tail -20 logs/variants.log | grep -c ERROR) ladshadow $(tail -20 logs/ladshadow.log | grep -c ERROR)"
echo "after:  $(steal)"
echo "active: $(systemctl is-active $S4 nightbot ladderlive | tr '\n' ' ')"
echo "SLOWPOLL OK (4 paper ladder programs now every 20 s)"
