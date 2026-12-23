#!/bin/bash
# 23-Dec-2026 (Sudip 04:41 "Built it. Agreed."): STAGE 58 - an order counts as finished only when Delta says so.
#  Repairs the double protection buy of 22-Dec: a failed cancel is retried and logged; an order that cannot be confirmed is kept, watched and
#  booked if it fills later; meanwhile no new order of the same kind. Lost replies are looked up by tag. Changes nightlive.py only. No trading rule changes.
#  Self-tests first; restores everything on any failure.  Refuses 22:30-02:45 IST or with an open night position.
#  Undo (read for every order, no restart): state/night_s58.json "on": false
#  Also sets state/night_oppfirst.json "fit_lo": 0.01 (was 0.02). Undo: put 0.02 back, no restart.
set -e
REF=${1:-main}
cd ~/deltabot
HM=$((10#$(TZ=Asia/Kolkata date +%H%M)))
if [ "$HM" -ge 2230 ] || [ "$HM" -lt 245 ]; then echo "REFUSED: not between 22:30 and 02:45 IST"; exit 1; fi
OPEN=$(./venv/bin/python -c "import json;d=json.load(open('state/night_nlive.json'));print(sum(1 for l in d.get('legs',[]) if not l.get('closed')))" 2>/dev/null || echo unknown)
if [ "$OPEN" != "0" ]; then echo "REFUSED: the live seller has $OPEN open leg(s)"; exit 1; fi
m() { md5sum $1 | cut -c1-8; }
for f in nightlive.py estop_live.py s57.py oppfirst.py state/night_oppfirst.json selftest_estop.py selftest_v7.py; do [ -f $f ] || { echo "REFUSED: $f not found"; exit 1; }; done
grep -q "import s57 as" nightlive.py || { echo "REFUSED: stage 57 is not installed"; exit 1; }
if grep -q "import s58 as" nightlive.py; then echo "already installed: $(cat state/night_s58.json)"; exit 0; fi
[ "$(m nightlive.py)" = "58f82f2c" ] && [ "$(m estop_live.py)" = "6101d7d0" ] || { echo "REFUSED: nightlive.py or estop_live.py is not the copy this stage was tested on"; exit 1; }
echo "now: nightlive $(m nightlive.py) estop_live $(m estop_live.py)"
echo "--- read-only check: can the bot look up its own orders by tag?"
./venv/bin/python - <<'PY' || { echo "REFUSED: order look-up does not work on Delta - nothing changed"; exit 1; }
import json, liveorders as LO
a = json.load(open('state/night_live_cfg.json')).get('acct', 'serverbot')
cl = LO.Live(a)
o = cl._p("GET", "/v2/orders", {"states": "open,pending"}).get("result") or []
h = cl._p("GET", "/v2/orders/history", {"page_size": 50}).get("result") or []
t = [r for r in h if str(r.get("client_order_id") or "").startswith("nl")]
print("open orders %d, history %d, with our tag %d" % (len(o), len(h), len(t)))
assert h and t, "history has no tagged order"
r = t[0]; n = LO.norm(r)
print("sample:", r.get("product_symbol"), r.get("side"), n["state"], "size", n["size"], "filled", n["filled"], "avg", n["avg"], "tag", r.get("client_order_id"))
assert r.get("product_symbol") and r.get("side") in ("buy", "sell") and n["size"] > 0 and n["state"]
x = cl.order(n["id"]); print("same order read by number:", x["state"], x["filled"])
assert x["filled"] == n["filled"]
PY
for f in nightlive.py state/night_oppfirst.json; do cp -p $f $f.bak1223s58; done
restore() {
  for f in nightlive.py state/night_oppfirst.json; do cp -p $f.bak1223s58 $f; done
  sudo systemctl restart nightlive nightv6; echo "RESTORED the old files - nothing changed"; exit 1; }
for f in s58.py s58_patch.py selftest_s58.py; do curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/$REF/server/$f -o $f || restore; done
[ "$(m s58.py)" = "e76584c3" ] || { echo "s58.py differs from the tested copy"; restore; }
[ "$(m s58_patch.py)" = "cb8d11a4" ] || { echo "s58_patch.py differs from the tested copy"; restore; }
[ "$(m selftest_s58.py)" = "ed7f9bb9" ] || { echo "selftest_s58.py differs from the tested copy"; restore; }
./venv/bin/python s58_patch.py ~/deltabot || { echo "PATCH REFUSED"; restore; }
./venv/bin/python -m py_compile nightlive.py s58.py || restore
for t in selftest_s58 selftest_s57 selftest_estop selftest_s56 selftest_s55 selftest_v7 selftest_s53 selftest_s52 selftest_s51 selftest_tail selftest_smart selftest_oppfirst selftest_npair selftest_estop selftest_killv7 selftest_nosale selftest_exitgate selftest_exitcheap; do
  if [ -f $t.py ]; then ./venv/bin/python $t.py > logs/$t.txt 2>&1 || { echo "FAILED $t"; grep FAIL logs/$t.txt | head -5; tail -n 5 logs/$t.txt; restore; }; echo "$t: $(tail -n 1 logs/$t.txt | cut -c1-80)"; fi
done
./venv/bin/python - <<'PY' || restore
import json, os
p = 'state/night_s58.json'
json.dump(dict(on=True, tries=5, every_s=15, lost_looks=2, blind_s=600, drop_h=20), open(p + '.tmp', 'w')); os.replace(p + '.tmp', p); print('night_s58.json', open(p).read())
# 23-Dec 07:46 (Sudip "Ok built"): kept protection of the opposite leg fits from 1 % beyond the sale (was 2 %); nothing else in the file changes
p = 'state/night_oppfirst.json'
v = json.load(open(p)); v['fit_lo'] = 0.01
json.dump(v, open(p + '.tmp', 'w')); os.replace(p + '.tmp', p)
import oppfirst as OF
c = OF.ocfg(); assert c['fit_lo'] == 0.01 and c['on'] and c['keep'] and c['pair'], c
print('night_oppfirst in use', c)
PY
sudo systemctl restart nightlive nightv6
sleep 8
echo "nightlive: $(systemctl is-active nightlive)  nightv6: $(systemctl is-active nightv6)"
[ "$(systemctl is-active nightlive)" = "active" ] || restore
echo "now: nightlive $(m nightlive.py) estop_live $(m estop_live.py)"
echo "S58 INSTALL DONE"
