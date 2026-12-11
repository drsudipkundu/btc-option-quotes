#!/bin/bash
# 11-Dec-2026 (Sudip 19:21 "recheck everything"): READ-ONLY full check. Changes NOTHING.
#  1) every .py file on the server vs the GitHub copy (same / DIFFERENT / only on server)
#  2) every night switch file  3) services  4) all self-tests
REF=${1:-main}
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
m() { md5sum "$1" | cut -c1-8; }
echo "== KEY FILES"
for f in nightlive.py nighttouch.py nightsmart.py nighttail.py wingmix.py supervisor.py nightwatch.py letterbox.py; do [ -f $f ] && echo "$f $(m $f)"; done
echo "== SERVER vs GITHUB ($REF)"
T=$(mktemp -d); SAME=0; DIFF=""
for f in *.py; do
  if curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $T/$f 2>/dev/null; then
    if [ "$(m $f)" = "$(m $T/$f)" ]; then SAME=$((SAME+1)); else DIFF="$DIFF $f"; fi
  fi
done
rm -rf $T
echo "same as GitHub: $SAME files"; echo "DIFFERENT:${DIFF:- none}"
echo "== SWITCHES"
for f in night_live_cfg night_touch night_smart night_smart3 night_tail night_wingmix night_brake night_edge limits autosize supervisor_cfg; do
  [ -f state/$f.json ] && echo "$f: $(head -c 400 state/$f.json)"
done
echo "== SERVICES"
for s in nightlive nightv6 nightwatch supervisor; do echo "$s: $(systemctl is-active $s 2>/dev/null)"; done
systemctl list-units --type=service --state=running --no-legend 2>/dev/null | awk '{print $1}' | grep -i -E 'night|super|letter|ladder|sweep|paper|shadow' | tr '\n' ' '; echo
echo "== SELF-TESTS"
for t in selftest_*.py; do timeout 120 ./venv/bin/python $t > logs/chk_$t.txt 2>&1; echo "$t: rc=$? $(tail -n 1 logs/chk_$t.txt | cut -c1-70)"; done
echo "CHECK1211 DONE (nothing changed)"
