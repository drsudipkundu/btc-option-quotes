#!/bin/bash
# 23-Dec-2026 (Sudip 04:22 "exact cause of double buying? Not assumption"): READ-ONLY. Lists Delta's own record of every order of
# the night on the 50400 call (id, our own tag with its creation time, price, size, state, times) and which order each fill belongs to.
# Places, changes and cancels nothing. Restarts nothing.
cd ~/deltabot || exit 1
timeout 120 ./venv/bin/python - <<'PY'
import datetime as D, time, liveorders as LO, json
IST = D.timezone(D.timedelta(hours=5, minutes=30))
def t(x):
    try:
        if isinstance(x, (int, float)) or str(x).isdigit():
            x = float(x); x = x / 1e6 if x > 1e14 else (x / 1e3 if x > 1e11 else x)
            return D.datetime.fromtimestamp(x, IST).strftime("%H:%M:%S.%f")[:-3]
        return D.datetime.fromisoformat(str(x).replace("Z", "+00:00")).astimezone(IST).strftime("%H:%M:%S.%f")[:-3]
    except Exception: return str(x)
c = LO.Live("serverbot"); S = "C-BTC-50400-231226"; pid = c.product(S)["id"]
def cid(x):
    try:
        n = int("".join(ch for ch in x[2:] if ch.isdigit())); now = int(time.time() * 10); k = now - (now % 10 ** 10) + n
        return "tag made " + D.datetime.fromtimestamp((k if k <= now else k - 10 ** 10) / 10.0, IST).strftime("%H:%M:%S.%f")[:-5]
    except Exception: return ""
seen = {}
for path, q in (("/v2/orders/history", {"product_ids": pid, "page_size": 50}), ("/v2/orders", {"product_ids": pid, "states": "open,pending"})):
    try:
        for o in c._p("GET", path, q).get("result") or []: seen[o.get("id")] = o
    except Exception as e: print(path, "failed:", str(e)[:150])
F = []
try: F = [f for f in (c._p("GET", "/v2/fills", {"product_ids": pid, "page_size": 50}).get("result") or [])]
except Exception as e: print("fills failed:", str(e)[:150])
for f in F:
    if f.get("order_id") and str(f["order_id"]) not in [str(k) for k in seen]:
        try: o = c._p("GET", "/v2/orders/%s" % f["order_id"])["result"]; seen[o.get("id")] = o
        except Exception as e: print("order", f["order_id"], "failed:", str(e)[:100])
print("ORDERS on", S)
for o in sorted(seen.values(), key=lambda o: str(o.get("created_at"))):
    print("#%s %s %s x%s left %s @ %s | %s %s | created %s last change %s | %s %s" % (o.get("id"), o.get("side"), o.get("order_type"), o.get("size"), o.get("unfilled_size"),
        o.get("limit_price"), o.get("state"), o.get("cancellation_reason") or "", t(o.get("created_at")), t(o.get("updated_at")), o.get("client_order_id"), cid(str(o.get("client_order_id") or ""))))
print("FILLS")
for f in F: print("%s %s x%s @ %s %s order #%s" % (t(f.get("created_at")), f.get("side"), f.get("size"), f.get("price"), f.get("role"), f.get("order_id")))
print("POSITION now", c.positions().get(S))
PY
echo "== bot log 02:34 to 02:44"; grep -hE '^2026-12-23 02:(3[4-9]|4[0-4])' logs/nightlive.log | grep -iE 'error|fail|429|401|timeout|50400|retry|HALT' | cut -c1-230 | tail -14
echo "== account reads refused or failed in any log, 02:30 to 02:45"; grep -HE '2026-12-23 02:(3[0-9]|4[0-5])' logs/*.log 2>/dev/null | grep -iE 'HTTP [45]|timed out|timeout|Connection' | cut -c1-170 | tail -10
echo "ORDERPROOF DONE (read-only)"
