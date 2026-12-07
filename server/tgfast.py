#!/usr/bin/env python3
"""tgfast.py (7-Dec-2026, Sudip) - fast Telegram listener + /killv7 kill switch for the live night sell (nightlive, serverbot).
 - Long-polls Telegram (answers within about 1 s). Only Sudip's own chat is read.
 - /killv7 (one step, no confirm): new sales STOP at once (same state as /exit yes) and state/kill_now is written; the night bot
   wakes within a second and buys back every sold option at the market's offers (up to 3 x the ask), then sells the protection.
   Sales stay OFF until /resume. /exit is unchanged.
 - Every other message is handed to nightwatch exactly as before (queue file state/tg_queue.jsonl, read each minute).
 - If this listener stops, nightwatch reads Telegram itself again (it checks state/tgfast_alive), so nothing is lost.
Service: tgfast.service (Restart=always).   python tgfast.py --test : offline self-test."""
import os, sys, json, time, urllib.request, urllib.parse

H = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
ST = os.path.join(H, "state")
ENV = os.path.join(ST, "telegram.env")
ALIVE = os.path.join(ST, "tgfast_alive")
QUEUE = os.path.join(ST, "tg_queue.jsonl")
OFFS = os.path.join(ST, "tgfast.json")
KILLF = os.path.join(ST, "kill_now")
NIGHT = os.path.join(ST, "night_nlive.json")
KILL_WORDS = ("/killv7",)


def cfg():
    c = {}
    try:
        for ln in open(ENV):
            if "=" in ln:
                k, v = ln.strip().split("=", 1)
                c[k] = v
    except OSError:
        pass
    return c.get("TG_TOKEN") or c.get("TOKEN") or c.get("BOT_TOKEN"), c.get("TG_CHAT") or c.get("CHAT_ID") or c.get("CHAT")


def send(text, http=None):
    tok, chat = cfg()
    if not tok or not chat:
        return False
    try:
        data = urllib.parse.urlencode({"chat_id": chat, "text": text[:3800]}).encode()
        (http or urllib.request.urlopen)("https://api.telegram.org/bot%s/sendMessage" % tok, data, timeout=15).read()
        return True
    except Exception as e:
        print("send failed:", type(e).__name__, flush=True)        # never print the URL (it holds the token)
        return False


def open_legs():
    try:
        return [l for l in json.load(open(NIGHT)).get("legs", []) if not l.get("closed")]
    except Exception:
        return []


def kill(sender=send, setter=None):
    """the kill switch itself: stop sales + wake the night bot to buy back everything. returns the reply text"""
    t0 = time.time()
    try:
        if setter is None:
            sys.path.insert(0, H)
            import control
            setter = control.set_state
        setter("nlive", "stopped")
        ok = "sales STOPPED"
    except Exception as e:
        ok = "could NOT set the stop state (%s) - send /exit as well" % type(e).__name__
    tmp = KILLF + ".tmp"
    json.dump({"t": t0}, open(tmp, "w")); os.replace(tmp, KILLF)
    legs = open_legs()
    sold = [l for l in legs if l.get("dir") == "S"]
    txt = ("KILLV7 received %s IST: %s; the night bot now buys back %d sold option(s) at the market's offers (up to 3 x the ask), "
           "then sells the protection. You get a message for each fill and a KILLV7 done message. Sales stay OFF until /resume."
           % (time.strftime("%H:%M:%S", time.gmtime(t0 + 19800)), ok, len(sold))) if legs else (
           "KILLV7 received: %s. Nothing is open now, so nothing to buy back. Send /resume to allow sales again." % ok)
    sender(txt)
    return txt


def qput(text):
    with open(QUEUE, "a") as f:
        f.write(json.dumps({"t": time.time(), "text": text}) + "\n")


def handle(texts, sender=send, setter=None):
    for t in texts:
        if t.split()[0] in KILL_WORDS if t.split() else False:
            kill(sender, setter)
        else:
            qput(t)


def poll(offset, http=None):
    tok, chat = cfg()
    if not tok:
        time.sleep(30)
        return offset, []
    u = "https://api.telegram.org/bot%s/getUpdates?offset=%d&timeout=25" % (tok, offset)
    res = json.load((http or urllib.request.urlopen)(u, timeout=40)).get("result", [])
    out = []
    for r in res:
        offset = r["update_id"] + 1
        m = r.get("message") or {}
        if str((m.get("chat") or {}).get("id")) == str(chat) and m.get("text"):
            out.append(str(m["text"]).strip().lower().split("@")[0])
    return offset, out


def main():
    try:
        off = int(json.load(open(OFFS)).get("offset", 0))
    except Exception:
        off = 0
    fails = 0
    while True:
        open(ALIVE, "w").write(str(time.time()))
        try:
            off, texts = poll(off)
            json.dump({"offset": off}, open(OFFS + ".tmp", "w")); os.replace(OFFS + ".tmp", OFFS)
            handle(texts)
            fails = 0
        except Exception as e:
            fails += 1
            print(time.strftime("%Y-%m-%d %H:%M:%S"), "poll failed:", type(e).__name__, flush=True)
            time.sleep(min(30, 2 * fails))


def selftest():
    import tempfile
    global H, ST, ENV, ALIVE, QUEUE, OFFS, KILLF, NIGHT
    d = tempfile.mkdtemp(); H = d; ST = d
    ENV, ALIVE, QUEUE, OFFS, KILLF, NIGHT = [os.path.join(d, x) for x in ("telegram.env", "a", "q.jsonl", "o.json", "kill_now", "n.json")]
    open(ENV, "w").write("TG_TOKEN=x\nTG_CHAT=42\n")
    sent, states = [], []
    json.dump({"legs": [dict(dir="S", closed=False), dict(dir="B", closed=False), dict(dir="S", closed=True)]}, open(NIGHT, "w"))

    class R:
        def __init__(s, b): s.b = b
        def read(s): return s.b
    upd = {"result": [{"update_id": 7, "message": {"chat": {"id": 42}, "text": "/KillV7"}},
                      {"update_id": 8, "message": {"chat": {"id": 99}, "text": "/killv7"}},
                      {"update_id": 9, "message": {"chat": {"id": 42}, "text": "/status"}}]}
    import io
    off, texts = poll(5, http=lambda u, timeout=0: io.BytesIO(json.dumps(upd).encode()))
    assert off == 10 and texts == ["/killv7", "/status"], (off, texts)       # stranger's message ignored
    handle(texts, sender=sent.append, setter=lambda n, s: states.append((n, s)))
    assert states == [("nlive", "stopped")], states
    assert os.path.exists(KILLF) and "buys back 1 sold option" in sent[0], sent
    q = [json.loads(x)["text"] for x in open(QUEUE)]
    assert q == ["/status"], q                                                  # everything else goes to nightwatch
    os.remove(KILLF); json.dump({"legs": []}, open(NIGHT, "w")); sent.clear()
    handle(["/killv7"], sender=sent.append, setter=lambda n, s: None)
    assert "Nothing is open" in sent[0] and os.path.exists(KILLF)
    sent.clear()
    handle(["/killv7"], sender=sent.append, setter=lambda n, s: 1 / 0)
    assert "could NOT set the stop state" in sent[0] and "/exit" in sent[0]
    handle(["/exit"], sender=sent.append); assert [json.loads(x)["text"] for x in open(QUEUE)][-1] == "/exit"
    print("TGFAST SELFTEST OK (8 checks)")


if __name__ == "__main__":
    selftest() if "--test" in sys.argv else main()
