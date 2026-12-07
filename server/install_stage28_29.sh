#!/bin/bash
# 7-Dec-2026 (Sudip OK 17:23): stage 28 far strike 0.125 -> 0.15 (state/night_far.json k) and
# stage 29 split step 1.5% -> 2.0% (state/night_v7.json trigger), live seller + v6 paper (v6 carries all v7 upgrades).
# Settings only, no code change. Refuses 22:30-01:00 IST or with an open night position. Backups kept; self-test first.
set -e
cd ~/deltabot
HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 100 ]; then echo "REFUSED: not between 22:30 and 01:00 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo 0)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
V6=~/deltabot_v6
echo "before far:   $(cat state/night_far.json)"
echo "before v7:    $(cat state/night_v7.json 2>/dev/null || echo '(defaults)')"
[ -d $V6/state ] && echo "before v6 v7: $(cat $V6/state/night_v7.json 2>/dev/null || echo '(defaults)')"
cp state/night_far.json state/night_far.json.bak1207s28
[ -f state/night_v7.json ] && cp state/night_v7.json state/night_v7.json.bak1207s29
[ -f $V6/state/night_v7.json ] && cp $V6/state/night_v7.json $V6/state/night_v7.json.bak1207s29
./venv/bin/python - <<'PY'
import json, os
def upd(p, **kw):
    try: c = json.load(open(p))
    except Exception: c = {}
    c.update(kw); json.dump(c, open(p + '.tmp', 'w')); os.replace(p + '.tmp', p)
upd('state/night_far.json', k=0.15)
upd('state/night_v7.json', trigger=0.02)
v6 = os.path.expanduser('~/deltabot_v6/state')
if os.path.isdir(v6): upd(v6 + '/night_v7.json', trigger=0.02)
PY
echo "after far:    $(cat state/night_far.json)"
echo "after v7:     $(cat state/night_v7.json)"
[ -d $V6/state ] && echo "after v6 v7:  $(cat $V6/state/night_v7.json)"
./venv/bin/python selftest_v7.py > logs/selftest_v7.txt 2>&1 || { echo "selftest_v7 FAILED - restoring"; tail -n 8 logs/selftest_v7.txt
  cp state/night_far.json.bak1207s28 state/night_far.json; [ -f state/night_v7.json.bak1207s29 ] && cp state/night_v7.json.bak1207s29 state/night_v7.json
  [ -f $V6/state/night_v7.json.bak1207s29 ] && cp $V6/state/night_v7.json.bak1207s29 $V6/state/night_v7.json; exit 1; }
echo "selftest_v7: $(tail -n 1 logs/selftest_v7.txt)"
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
echo "STAGE28_29 INSTALL DONE"
