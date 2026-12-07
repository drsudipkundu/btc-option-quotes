"""7-Dec-2026: /killv7 kill switch + fast Telegram listener. Patches nightlive.py (wake + kill) and nightwatch.py (queue, fallback, help)."""
import hashlib, sys
md5 = lambda s: hashlib.md5(s.encode()).hexdigest()
n = open('nightlive.py').read(); w = open('nightwatch.py').read()
if 'KILLF' in n:
    print('already patched'); sys.exit(0)
assert md5(n).startswith('4fa073b8'), 'nightlive.py differs from the tested copy (%s)' % md5(n)[:8]
# ---- nightlive
a = 'STOPF = os.path.join(HOME, "STOP")\n'
assert n.count(a) == 1
n = n.replace(a, a + 'KILLF = os.path.join(HOME, "state", "kill_now")      # 7-Dec-2026 /killv7 (written by tgfast.py)\n')
b = '            if not (in_window or n.open_legs()):\n'
assert n.count(b) == 1
n = n.replace(b, '''            if os.path.exists(KILLF):                 # 7-Dec-2026 /killv7: buy back everything now, sales already stopped
                try:
                    os.remove(KILLF)
                except Exception:
                    pass
                if n.open_legs():
                    n.cfg = cfg()
                    n.squareoff(now, feed.spot(), feed.chain(n.S["exp"] or next_expiry_ts(now_ts)))
                left = n.open_legs()
                notify("%s KILLV7 done" % n.lab, ("everything is closed" if not left else "%d leg(s) still open - the bot keeps buying back every few seconds" % len(left))
                       + ". Sales stay OFF until /resume.")
''' + b)
c = '        time.sleep(wait)\n'
assert n.count(c) == 1
n = n.replace(c, '''        _t_end = time.time() + wait                  # 7-Dec-2026: wake at once for /killv7
        while time.time() < _t_end and not os.path.exists(KILLF):
            time.sleep(0.5)
''')
# ---- nightwatch
d = '''    tok, chat = tg_cfg()
    if not tok:
        return []
    try:
        u = "https://api.telegram.org/bot%s/getUpdates?offset=%d&timeout=0"'''
assert w.count(d) == 1
w = w.replace(d, '''    try:                                          # 7-Dec-2026: tgfast.py listens; take its queue (fresh items only)
        if time.time() - os.path.getmtime(os.path.join(H, "state", "tgfast_alive")) < 90:
            q = os.path.join(H, "state", "tg_queue.jsonl")
            if not os.path.exists(q):
                return []
            os.replace(q, q + ".take")
            return [x["text"] for x in (json.loads(y) for y in open(q + ".take") if y.strip()) if time.time() - x["t"] < 150]
    except Exception:
        pass
''' + d)
e = '''        elif c == "/result":'''
assert w.count(e) == 1
w = w.replace(e, '''        elif c.split() and c.split()[0] == "/killv7":   # fallback when tgfast is not running
            try:
                import tgfast
                tgfast.kill(tg_send)
            except Exception as ex:
                tg_send("KILLV7 failed (%s) - send /exit then /exit yes" % type(ex).__name__)
''' + e)
f = '''"/exit = buy back everything now (asks to confirm) | '''
assert w.count(f) == 1
w = w.replace(f, '''"/killv7 = KILL SWITCH: stop sales and buy back everything at once (no confirm) | /exit = buy back everything now (asks to confirm) | ''')
open('nightlive.py', 'w').write(n); open('nightwatch.py', 'w').write(w)
print('patched nightlive ->', md5(n)[:8], ' nightwatch ->', md5(w)[:8])
