#!/usr/bin/env python3
"""v15_funds_patch.py - ladder live wrapper: funds-aware BUY pause (1-Dec-2026). python3 v15_funds_patch.py test | apply
When Delta rejects a BUY order (for example not enough margin): buys pause for 5 minutes, ONE Telegram + log line,
then one new try; when a buy is accepted again -> one 'buys resumed' Telegram. SELLS are never blocked.
Only the live ladder wrapper (LiveBot) is touched; all live ladders are armed:false now, paper bots are unchanged."""
import os, re, sys, shutil, tempfile, py_compile, time, types, logging
D = os.environ.get("DELTABOT_DIR", os.path.expanduser("~/deltabot"))
PAUSE_S = 300
def patch(s):
    m = re.search(r'^([ \t]*)o = \{"id": self\.next_oid, "side": side,', s, re.M)
    assert m and len(re.findall(r'^[ \t]*o = \{"id": self\.next_oid, "side": side,', s, re.M)) == 1, "anchor o={...}"
    ind = m.group(1)
    gate = (ind + 'if side == "buy" and time.time() < getattr(self, "buy_pause_until", 0):\n'
            + ind + '    return None  # v15: buys paused after a rejected buy (funds)\n')
    s = s[:m.start()] + gate + s[m.start():]
    e = re.search(r'^([ \t]*)except Exception as e:\n[ \t]*log\.warning\("%s place %s %d @ %\.1f failed: %s", self\.live_key, side, c, price, e\)\n', s, re.M)
    assert e and len(re.findall(r'log\.warning\("%s place %s %d @ %\.1f failed: %s"', s)) == 1, "anchor except"
    i2 = e.group(1) + "    "
    add = (i2 + 'if side == "buy":\n'
           + i2 + '    self.buy_pause_until = time.time() + %d\n' % PAUSE_S
           + i2 + '    if not getattr(self, "buy_paused", False):\n'
           + i2 + '        self.buy_paused = True\n'
           + i2 + '        try:\n'
           + i2 + '            self.n.send("LIVE %s BUYS PAUSED" % self.live_key, "Delta rejected a buy (%s). Buys wait 5 minutes then try again; sells are not blocked. One message only." % str(e)[:150])\n'
           + i2 + '        except Exception:\n'
           + i2 + '            pass\n')
    s = s[:e.end()] + add + s[e.end():]
    o = re.search(r'^([ \t]*)o\["xid"\] = r\["id"\]\n', s, re.M)
    assert o and len(re.findall(r'^[ \t]*o\["xid"\] = r\["id"\]\n', s, re.M)) == 1, "anchor xid"
    i3 = o.group(1)
    res = (i3 + 'if side == "buy" and getattr(self, "buy_paused", False):\n'
           + i3 + '    self.buy_paused = False\n'
           + i3 + '    try:\n'
           + i3 + '        self.n.send("LIVE %s BUYS RESUMED" % self.live_key, "Delta accepted a buy again.")\n'
           + i3 + '    except Exception:\n'
           + i3 + '        pass\n')
    return s[:o.start()] + res + s[o.start():]
def selftest(src_new):
    """run the real patched place() body with a fake exchange: reject buys, sells still go, pause, one Telegram, resume."""
    m = re.search(r'^([ \t]*)def place\(self, side, price, c, tag, \*\*extra\):\n(.*?)(?=^\1def |\Z)', src_new, re.M | re.S)
    assert m, "place() not found"
    body = m.group(2); lines = body.split("\n")
    ind = len(lines[0]) - len(lines[0].lstrip())
    code = "def place(self, side, price, c, tag, **extra):\n" + "\n".join(l[ind - 4:] if l.strip() else l for l in lines)
    import json
    log = logging.getLogger("t"); sent = []
    class N:
        def send(self, a, b=""): sent.append(a)
    class Cl:
        def __init__(s): s.reject = True; s.calls = []
        def place(s, sym, side, c, price, ro, cid, post_only=True):
            s.calls.append(side)
            if side == "buy" and s.reject: raise RuntimeError("insufficient_margin")
            return {"id": 7, "state": "open"}
    class L:
        live_key = "lv15"; next_oid = 1; orders = {}; cfg = {"max_order_btc": 1.0}
        def __init__(s): s.cl = Cl(); s.n = N()
        def clock(s): return 0
        def max_hold_c(s): return 999
        ladder = types.SimpleNamespace(held=lambda: 0)
    ns = dict(time=time, log=log, SYM="BTCUSD", C=0.001, Halt=Exception); exec(code, ns); place = ns["place"]
    b = L()
    assert place(b, "buy", 60000, 1, "x") is None and sent == ["LIVE lv15 BUYS PAUSED"], sent
    n = len(b.cl.calls); assert place(b, "buy", 59000, 1, "x") is None and len(b.cl.calls) == n, "paused: no new exchange call"
    assert place(b, "sell", 61000, 1, "x") is not None, "sell must never be blocked"
    assert len(sent) == 1, "one Telegram only"
    b.buy_pause_until = 0; b.cl.reject = False
    assert place(b, "buy", 59000, 1, "x") is not None and sent[-1] == "LIVE lv15 BUYS RESUMED" and len(sent) == 2, sent
    b.cl.reject = True; assert place(b, "sell", 61000, 1, "x") is not None
    print("SELFTEST OK: reject -> pause + one Telegram, no repeat calls while paused, sells never blocked, retry after pause, resumed message once")
def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "test"
    p0 = os.path.join(D, "ladderlive.py"); S = open(p0).read(); S2 = patch(S)
    t = os.path.join(tempfile.mkdtemp(), "ladderlive.py"); open(t, "w").write(S2); py_compile.compile(t, doraise=True)
    selftest(S2)
    if mode != "apply": print("test only; nothing changed"); return
    ts = time.strftime("%m%d%H%M"); shutil.copy(p0, p0 + ".bak" + ts); open(p0, "w").write(S2); py_compile.compile(p0, doraise=True)
    print("APPLIED. backup ladderlive.py.bak%s. No ladder is armed live, so no restart is needed until one is." % ts)
main()
