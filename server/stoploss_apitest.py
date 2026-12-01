#!/usr/bin/env python3
"""stoploss_apitest.py - Delta stop-loss API test on a sub-account (Sudip, 1-Dec-2026).
  python3 stoploss_apitest.py selftest          (offline, fake exchange, no orders)
  python3 stoploss_apitest.py run --acct serverbot --go   (LIVE: 1 contract = 0.001 BTC; Sudip runs it himself)
Steps: A) open 1 contract long -> place far reduce-only stop-market (10% below mark) -> confirm open -> edit trigger -> cancel -> confirm gone.
       B) place tight stop 0.3% below mark; if not fired every 5 min move it to 0.1% below current mark; wait up to 30 min.
          fired -> report trigger/fill/slippage/fees. Not fired by the deadline -> cancel stop, close the position, confirm flat.
Safety: refuses if the account has ANY open position or open order, or after 22:15 IST; on any error or Ctrl-C it cancels the test orders and closes the position."""
import os, sys, time, json, datetime as dt
SYM = "BTCUSD"; SIZE = 1
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
REPORT = []
def say(s):
    line = "%s  %s" % (dt.datetime.now(IST).strftime("%H:%M:%S"), s); print(line, flush=True); REPORT.append(line)
class X:
    """thin wrapper over liveorders.Live (or a fake with the same _p)"""
    def __init__(s, cl): s.cl = cl; s.pid = None
    def product_id(s):
        if s.pid is None:
            r = s.cl._p("GET", "/v2/products/" + SYM)["result"]; s.pid = int(r["id"])
        return s.pid
    def mark(s): return float(s.cl._p("GET", "/v2/tickers/" + SYM)["result"]["mark_price"])
    def book(s):
        t = s.cl._p("GET", "/v2/tickers/" + SYM)["result"]; q = t.get("quotes") or {}
        return float(q.get("best_bid") or t["mark_price"]), float(q.get("best_ask") or t["mark_price"])
    def pos(s):
        for p in s.cl._p("GET", "/v2/positions/margined")["result"] or []:
            if p.get("product_symbol") == SYM: return float(p.get("size") or 0)
        return 0.0
    def any_position(s): return [p for p in (s.cl._p("GET", "/v2/positions/margined")["result"] or []) if float(p.get("size") or 0)]
    def open_orders(s): return s.cl._p("GET", "/v2/orders", params={"states": "open,pending"})["result"] or []
    def order(s, oid):
        return s.cl._p("GET", "/v2/orders/%s" % oid)["result"]
    def place_limit(s, side, px, reduce_only=False):
        b = {"product_symbol": SYM, "size": SIZE, "side": side, "order_type": "limit_order", "limit_price": "%.1f" % px, "reduce_only": "true" if reduce_only else "false", "time_in_force": "gtc"}
        return s.cl._p("POST", "/v2/orders", body=b)["result"]
    def place_stop(s, trigger):
        b = {"product_symbol": SYM, "size": SIZE, "side": "sell", "order_type": "market_order", "stop_order_type": "stop_loss_order",
             "stop_price": "%.1f" % trigger, "stop_trigger_method": "mark_price", "reduce_only": "true"}
        return s.cl._p("POST", "/v2/orders", body=b)["result"]
    def edit_stop(s, oid, trigger):
        return s.cl._p("PUT", "/v2/orders", body={"id": int(oid), "product_id": s.product_id(), "stop_price": "%.1f" % trigger})["result"]
    def cancel(s, oid):
        return s.cl._p("DELETE", "/v2/orders", body={"id": int(oid), "product_id": s.product_id()})
    def cancel_all(s):
        for o in s.open_orders():
            if o.get("product_symbol") == SYM:
                try: s.cancel(o["id"])
                except Exception as e: say("cancel %s failed: %s" % (o.get("id"), e))
def flat_up(x, why):
    """cancel test orders, close any position with a marketable reduce-only limit, confirm flat"""
    say("cleanup (%s)" % why)
    x.cancel_all()
    for _ in range(6):
        p = x.pos()
        if abs(p) < 1e-9: say("flat confirmed"); return True
        bid, ask = x.book()
        x.place_limit("sell" if p > 0 else "buy", bid * 0.998 if p > 0 else ask * 1.002, reduce_only=True)
        time.sleep(5); x.cancel_all()
    say("WARNING: position still open - close it by hand in Delta (BTCUSD, 1 contract)"); return False
def run(x, now=lambda: dt.datetime.now(IST), sleep=time.sleep, max_wait=1800, step=5):
    t = now()
    if t.hour * 100 + t.minute >= 2215 and t.hour < 23: raise SystemExit("too late (after 22:15 IST); the night sale is near")
    if x.any_position(): raise SystemExit("account has an open position - test refused: %s" % x.any_position())
    if x.open_orders(): raise SystemExit("account has open orders - test refused")
    res = {}
    try:
        m = x.mark(); bid, ask = x.book(); say("mark %.1f bid %.1f ask %.1f" % (m, bid, ask))
        o = x.place_limit("buy", ask * 1.001); say("buy limit placed id %s" % o["id"])
        for _ in range(8):
            sleep(3)
            if abs(x.pos()) > 0: break
        if abs(x.pos()) == 0: x.cancel_all(); raise SystemExit("buy not filled; nothing open")
        say("position open: %s contract(s)" % x.pos())
        far = x.mark() * 0.90; s = x.place_stop(far); sid = s["id"]; say("A1 far stop placed id %s trigger %.1f" % (sid, far)); res["place_far"] = "OK"
        sleep(2); ids = [str(q["id"]) for q in x.open_orders()]; res["visible_open"] = str(sid) in ids; say("A2 stop visible in open orders: %s" % res["visible_open"])
        far2 = x.mark() * 0.91; x.edit_stop(sid, far2); sleep(2)
        got = x.order(sid); res["edit"] = abs(float(got.get("stop_price") or 0) - far2) < 1.0; say("A3 trigger edited to %.1f, exchange shows %s -> %s" % (far2, got.get("stop_price"), res["edit"]))
        x.cancel(sid); sleep(2); res["cancel"] = str(sid) not in [str(q["id"]) for q in x.open_orders()]; say("A4 cancel confirmed: %s" % res["cancel"])
        m = x.mark(); trig = m * 0.997; s = x.place_stop(trig); sid = s["id"]; t0 = now(); say("B stop placed id %s trigger %.1f (0.3%% below mark %.1f)" % (sid, trig, m))
        last = 0; fired = False
        while (now() - t0).total_seconds() < max_wait:
            sleep(10); el = (now() - t0).total_seconds()
            if abs(x.pos()) == 0: fired = True; break
            if el - last >= step * 60:
                last = el; m = x.mark(); trig = m * 0.999; x.edit_stop(sid, trig); say("B moved stop to %.1f (0.1%% below mark %.1f)" % (trig, m))
        if fired:
            o = x.order(sid); say("B FIRED. state %s, avg fill %s, trigger %s, paid fees %s" % (o.get("state"), o.get("average_fill_price"), o.get("stop_price"), o.get("paid_commission")))
            res["fired"] = True; res["fill"] = o.get("average_fill_price"); res["trigger"] = o.get("stop_price")
        else:
            res["fired"] = False; say("B did not fire within the time limit")
    finally:
        flat_up(x, "end of test")
    say("RESULT " + json.dumps(res)); return res
def selftest():
    class Fake:
        def __init__(s): s.t = 0; s.mark = 60000.0; s.pos = 0; s.orders = {}; s.n = 100; s.drop_at = 30
        def _p(s, m, path, params=None, body=None):
            if path.startswith("/v2/products/"): return {"result": {"id": 27}}
            if path.startswith("/v2/tickers/"): return {"result": {"mark_price": "%.1f" % s.mark, "quotes": {"best_bid": "%.1f" % (s.mark - 1), "best_ask": "%.1f" % (s.mark + 1)}}}
            if path == "/v2/positions/margined": return {"result": [{"product_symbol": "BTCUSD", "size": s.pos}] if s.pos else []}
            if path == "/v2/orders" and m == "GET": return {"result": [dict(o, id=i) for i, o in s.orders.items() if o["state"] in ("open", "pending")]}
            if path.startswith("/v2/orders/") and m == "GET": return {"result": s.orders[int(path.split("/")[-1])]}
            if path == "/v2/orders" and m == "POST":
                s.n += 1; o = dict(body, state="open", product_symbol="BTCUSD")
                if body["order_type"] == "limit_order":
                    if body["side"] == "buy" and body["reduce_only"] == "false": s.pos += 1; o["state"] = "closed"
                    elif body["reduce_only"] == "true": s.pos = 0; o["state"] = "closed"
                else: o["state"] = "pending"
                s.orders[s.n] = o; return {"result": {"id": s.n}}
            if path == "/v2/orders" and m == "PUT": s.orders[body["id"]]["stop_price"] = body["stop_price"]; return {"result": {}}
            if path == "/v2/orders" and m == "DELETE": s.orders[body["id"]]["state"] = "cancelled"; return {"result": {}}
            raise AssertionError((m, path))
        def tick(s):
            s.t += 1
            if s.t == s.drop_at:
                s.mark *= 0.995
                for i, o in s.orders.items():
                    if o["state"] == "pending" and s.mark <= float(o["stop_price"]): o.update(state="closed", average_fill_price="%.1f" % (s.mark - 2), paid_commission="0.04"); s.pos = 0
    f = Fake(); clock = [dt.datetime(2026, 12, 1, 18, 0, tzinfo=IST)]
    def sleep(sec): clock[0] += dt.timedelta(seconds=sec); f.tick()
    r = run(X(f), now=lambda: clock[0], sleep=sleep, max_wait=1800)
    assert r["place_far"] == "OK" and r["visible_open"] and r["edit"] and r["cancel"] and r["fired"] is True and r["fill"], r
    assert f.pos == 0 and not [o for o in f.orders.values() if o["state"] in ("open", "pending")], "must end flat, no orders"
    f2 = Fake(); f2.drop_at = 10 ** 9; clock[0] = dt.datetime(2026, 12, 1, 18, 0, tzinfo=IST)
    def sleep2(sec): clock[0] += dt.timedelta(seconds=sec); f2.tick()
    r2 = run(X(f2), now=lambda: clock[0], sleep=sleep2, max_wait=1800); assert r2["fired"] is False and f2.pos == 0, r2
    assert not [o for o in f2.orders.values() if o["state"] in ("open", "pending")], "no stray orders after timeout"
    f3 = Fake(); f3.pos = 1
    try: run(X(f3), now=lambda: clock[0], sleep=sleep2); assert False, "should refuse"
    except SystemExit as e: assert "open position" in str(e)
    clock[0] = dt.datetime(2026, 12, 1, 22, 20, tzinfo=IST)
    try: run(X(Fake()), now=lambda: clock[0], sleep=sleep2); assert False, "should refuse late"
    except SystemExit as e: assert "too late" in str(e)
    print("SELFTEST OK: fired case, no-move case (ends flat, no stray orders), refuses open position, refuses after 22:15")
if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "selftest": selftest()
    elif len(sys.argv) > 1 and sys.argv[1] == "run":
        if "--go" not in sys.argv: raise SystemExit("this places REAL orders. add --go to confirm")
        acct = sys.argv[sys.argv.index("--acct") + 1] if "--acct" in sys.argv else "serverbot"
        sys.path.insert(0, os.path.expanduser("~/deltabot")); import liveorders as LO
        x = X(LO.Live(acct))
        try: run(x)
        finally:
            os.makedirs(os.path.expanduser("~/deltabot/logs"), exist_ok=True)
            open(os.path.expanduser("~/deltabot/logs/stoploss_apitest_report.txt"), "a").write("\n".join(REPORT) + "\n\n")
    else: print(__doc__)
