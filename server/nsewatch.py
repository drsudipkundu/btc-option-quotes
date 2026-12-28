#!/usr/bin/env python3
"""nsewatch (28-Dec-2026, Sudip: "Yes") - looks from this server at the OTHER server's public "I am alive" page and tells Sudip on Telegram when it is silent.
READ ONLY: one web page, nothing else. It never reads or touches a BTC bot, an order, a key of the exchange or a setting. Standard library only.
Cron, every 2 minutes; works only on weekdays 08:30-15:35 IST, otherwise it ends at once.
  page silent 3 looks in a row (about 6 min)            -> one message, a reminder every hour, one message when it is back
  page says the Nifty paper bot stopped / quiet 5 looks -> one message (its own watchdog has had time to restart it), one when it runs again
The address is private and is NOT in this repository: state/nsewatch_url.txt, taken once from the small Drive file that the installer creates.
  --dry   look once, print, send nothing"""
import datetime as dt, json, os, re, subprocess, sys, urllib.parse, urllib.request
H = os.path.dirname(os.path.abspath(__file__)); IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
ST_F, URL_F, ENV = (os.path.join(H, "state", x) for x in ("nsewatch.json", "nsewatch_url.txt", "telegram.env"))
REMOTE = "gdrive:delta_bot_server/nse_watch/address.txt"
SILENT, BOT_BAD, REMIND_MIN = 3, 5, 60
BOT_FROM = "2026-12-29"                                       # the Nifty bot stays off on 28-Dec


def good_url(t):
    t = (t or "").strip()
    return t if re.fullmatch(r"https://[a-z0-9-]{3,60}\.sslip\.io/health-check", t) else None


def address(now):
    try: u = good_url(open(URL_F).read())
    except OSError: u = None
    if u or now.minute % 10 > 1: return u
    try: u = good_url(subprocess.run(["rclone", "cat", REMOTE], capture_output=True, text=True, timeout=30).stdout)
    except Exception: u = None
    if u:
        with open(URL_F, "w") as f: f.write(u + "\n")
        os.chmod(URL_F, 0o600)
    return u


def look(url):
    """None = no good answer, else the page's small dictionary"""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "nsewatch"}), timeout=12) as r: j = json.loads(r.read(2000).decode())
        return j if isinstance(j, dict) and j.get("ok") is True else None
    except Exception: return None


def decide(st, now, page):
    """returns [(message, change to the state once the message is sent)]"""
    day = now.strftime("%Y-%m-%d"); t = now.strftime("%H:%M"); mins = now.timestamp() / 60; out = []
    if st.get("day") != day: st.update(day=day, silent=0, bot=0)
    if page is None:
        st["silent"] += 1
        if st["silent"] >= SILENT and (not st.get("down") or mins - st.get("told", 0) >= REMIND_MIN):
            out.append(("NSE server: %s at %s (%d checks in a row failed). The paper bots there may be down. If it does not come back in 10 minutes: Lightsail page -> nse-bot -> Reboot. "
                        "This is the NSE server only, not the BTC server." % ("STILL not answering" if st.get("down") else "NOT answering", t, st["silent"]), dict(down=True, told=mins)))
        return out
    st["silent"] = 0
    if st.get("down"): out.append(("NSE server: answering again at %s." % t, dict(down=False)))
    n = page.get("nifty")
    if n in ("stopped", "quiet") and day >= BOT_FROM:
        st["bot"] += 1
        if st["bot"] >= BOT_BAD and st.get("bot_day") != day:
            out.append(("NSE server is up, but the Nifty paper bot %s at %s and has not recovered by itself. Paper only. Please tell Claude." % ("is not running" if n == "stopped" else "is running but has saved nothing new", t), dict(bot_day=day, bot_down=True)))
    else:
        st["bot"] = 0
        if st.get("bot_down"): out.append(("NSE server: the Nifty paper bot is working again at %s." % t if n == "running" else None, dict(bot_down=False)))
    return out


def tg_send(text):
    try:
        c = dict(l.strip().split("=", 1) for l in open(ENV) if "=" in l)
        urllib.request.urlopen("https://api.telegram.org/bot%s/sendMessage" % c["TG_TOKEN"], urllib.parse.urlencode({"chat_id": c["TG_CHAT"], "text": text}).encode(), timeout=15).read()
        return True
    except Exception as e:
        print("telegram send failed:", type(e).__name__); return False          # never print the address: it holds the token


def main(now=None, page=look, send=tg_send):
    now = now or dt.datetime.now(IST); dry = "--dry" in sys.argv; hm = now.hour * 100 + now.minute
    if not dry and (now.weekday() > 4 or not 830 <= hm <= 1535): return "outside hours"
    u = address(now)
    if not u: return "no address yet"
    p = page(u)
    if dry: return "page: %s" % ("no answer" if p is None else p)
    try: st = json.load(open(ST_F))
    except (OSError, ValueError): st = {}
    for text, change in decide(st, now, p):
        if text is None or send(text): st.update(change)                         # not sent = tried again at the next look
    with open(ST_F + ".tmp", "w") as f: json.dump(st, f)
    os.replace(ST_F + ".tmp", ST_F); return "ok" if p else "silent"


if __name__ == "__main__":
    r = main()
    if r not in ("ok", "outside hours", "no address yet") or "--dry" in sys.argv: print(dt.datetime.now(IST).strftime("%Y-%m-%d %H:%M"), r)
