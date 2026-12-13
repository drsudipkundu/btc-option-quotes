"""13-Dec-2026 STAGE 46 (Sudip 09:41): Delta maintenance watcher - automatic pause of the night sale.

Every 5 minutes (cron) it reads Delta India's public `system_status` websocket channel
(wss://socket.india.delta.exchange, channel system_status; events maintenance_scheduled / _started /
_finished / _cancelled, times in microseconds) and keeps the known maintenance windows in
state/maint.json. Sudip can also add a window by hand in state/maint_manual.json
({"windows": [["2026-12-14T01:00+05:30", "2026-12-14T02:00+05:30"]]}) - and /pause in Telegram always works.

Rule (night sell, SID nlive): a night that is sold at 23:30 is open until 17:30 the next day.
If a window (with 30 min margin each side) touches that time, the 23:30 sale is skipped:
from 21:00 the watcher sets the bot state to "paused" (the same switch as /pause) and tells Sudip on Telegram.
It sets the state back to "running" itself once the skipped sale time has passed and the window
(+30 min) is over - but ONLY if the pause was its own (a /pause by Sudip is never undone).
If a position is open when a window is announced, it only warns (no orders, ever).
Windows are kept in state/maint.json so the v15 ladder can use the same rule when it goes live.
No orders, no account access. Run: python3 maintwatch.py [--dry]
"""
import os, sys, json, time, datetime as dt

HOME = os.path.dirname(os.path.abspath(__file__))
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
ST_F = os.path.join(HOME, "state", "maint.json")
MAN_F = os.path.join(HOME, "state", "maint_manual.json")
WS_URL = "wss://socket.india.delta.exchange"
MARGIN = 1800          # 30 min each side
SID = "nlive"


def now_ist():
    return dt.datetime.now(IST)


def read_feed(seconds=8):
    """messages from the system_status channel (snapshot + anything within `seconds`)"""
    sub = json.dumps({"type": "subscribe", "payload": {"channels": [{"name": "system_status"}]}})
    out = []
    try:
        import websocket                              # websocket-client
        ws = websocket.create_connection(WS_URL, timeout=10)
        ws.send(sub)
        t_end = time.time() + seconds
        ws.settimeout(2)
        while time.time() < t_end:
            try:
                m = ws.recv()
            except Exception:
                continue
            try:
                out.append(json.loads(m))
            except Exception:
                pass
        ws.close()
        return out
    except ImportError:
        pass
    import asyncio, websockets                         # fallback: websockets (asyncio)

    async def go():
        async with websockets.connect(WS_URL, ping_interval=20) as ws:
            await ws.send(sub)
            t_end = time.time() + seconds
            while time.time() < t_end:
                try:
                    m = await asyncio.wait_for(ws.recv(), timeout=2)
                    out.append(json.loads(m))
                except asyncio.TimeoutError:
                    continue
    asyncio.run(go())
    return out


def merge(windows, msgs):
    """windows: {start_us: dict(start, end, event, seen)}; returns (windows, status, new_keys)"""
    status, new = None, []
    for m in msgs:
        if not isinstance(m, dict):
            continue
        if m.get("type") not in (None, "system_status"):
            continue
        status = m.get("status", status)
        st, fin, ev = m.get("maintenance_start_time"), m.get("maintenance_finish_time"), m.get("event", "")
        if not st or not fin:
            continue
        k = str(int(st))
        if ev in ("maintenance_cancelled", "maintenance_finished"):
            if k in windows:
                windows[k]["event"] = ev
            else:
                windows[k] = dict(start=int(st) / 1e6, end=int(fin) / 1e6, event=ev, seen=time.time())
            continue
        if k not in windows:
            new.append(k)
            windows[k] = dict(start=int(st) / 1e6, end=int(fin) / 1e6, event=ev or "snapshot", seen=time.time())
        else:
            windows[k].update(end=max(windows[k]["end"], int(fin) / 1e6), event=ev or windows[k]["event"])
    return windows, status, new


def active_windows(windows, manual, now_ts):
    """list of (start, end, source) still relevant (not cancelled, end not long past)"""
    out = []
    for k, w in windows.items():
        if w.get("event") == "maintenance_cancelled":
            continue
        if w["end"] + 86400 < now_ts:
            continue
        out.append((w["start"], w["end"], "Delta"))
    for a, b in (manual or {}).get("windows", []):
        s = dt.datetime.fromisoformat(a).timestamp(); e = dt.datetime.fromisoformat(b).timestamp()
        if e + 86400 >= now_ts:
            out.append((s, e, "manual"))
    return out


def night_span(day):
    """the night sold at 23:30 IST on `day` (date) is open from 23:20 to 17:40 the next day (IST timestamps)"""
    a = dt.datetime(day.year, day.month, day.day, 23, 20, tzinfo=IST)
    b = a + dt.timedelta(hours=18, minutes=20)
    return a.timestamp(), b.timestamp()


def decide(now, wins, state, mine, open_legs):
    """pure decision. now: aware IST datetime; wins: [(start, end, src)]; state: control state; mine: dict or None.
    Returns (actions, mine). actions: list of ("pause"|"resume"|"warn", text)."""
    acts = []
    ts = now.timestamp()
    hm = now.hour * 100 + now.minute
    tonight = now.date()
    a, b = night_span(tonight)
    hit = [w for w in wins if w[0] - MARGIN < b and w[1] + MARGIN > a]
    if mine and mine.get("until", 0) <= ts:
        if state == "paused":
            acts.append(("resume", "Delta maintenance is over: night sales allowed again (the bot paused itself for it)."))
        mine = None
    if hit and not mine and 2100 <= hm <= 2328 and state == "running" and not open_legs:
        w = min(hit)
        until = max(w[1] + MARGIN, a + 40 * 60)
        mine = dict(night=str(tonight), until=until, start=w[0], end=w[1], src=w[2])
        acts.append(("pause", "Delta maintenance %s - %s IST (%s) falls inside tonight's night trade (23:30 to 17:30). "
                     "Tonight's sale is SKIPPED automatically (bot paused). It resumes by itself after %s IST. /resume overrides."
                     % (fmt(w[0]), fmt(w[1]), w[2], fmt(until))))
    if open_legs:
        soon = [w for w in wins if ts - 600 < w[0] < ts + 6 * 3600]
        if soon:
            w = min(soon)
            acts.append(("warn", "Delta maintenance %s - %s IST starts while the night position is OPEN. "
                         "No orders can be placed or changed in that hour. Nothing is done automatically - check the position." % (fmt(w[0]), fmt(w[1]))))
    return acts, mine


def fmt(ts):
    return dt.datetime.fromtimestamp(ts, IST).strftime("%d-%b %H:%M")


def load(p, d):
    try:
        return json.load(open(p))
    except Exception:
        return d


def main():
    dry = "--dry" in sys.argv
    now = now_ist()
    S = load(ST_F, dict(windows={}, told=[], warned=[], mine=None, fails=0))
    try:
        msgs = read_feed()
        S["windows"], status, new = merge(S.get("windows", {}), msgs)
        S["status"] = status; S["read_ok"] = time.time(); S["fails"] = 0
    except Exception as e:
        msgs, new = [], []
        S["fails"] = S.get("fails", 0) + 1
        print(now.isoformat(), "feed read failed:", type(e).__name__, e)
    wins = active_windows(S["windows"], load(MAN_F, {}), now.timestamp())
    sys.path.insert(0, HOME)
    try:
        import control
        state = control.get(SID)["state"]
    except Exception as e:
        state = "unknown"
    try:
        n = load(os.path.join(HOME, "state", "night_%s.json" % SID), {})
        open_legs = any(not l.get("closed") for l in n.get("legs", []))
    except Exception:
        open_legs = False
    acts, mine = decide(now, wins, state, S.get("mine"), open_legs)
    msgs_out = []
    for k in new:
        w = S["windows"][k]
        if k not in S["told"] and w["end"] > now.timestamp():
            msgs_out.append("DELTA MAINTENANCE announced: %s - %s IST. The night sale will be skipped automatically if it falls inside a night trade." % (fmt(w["start"]), fmt(w["end"])))
            S["told"].append(k)
    if dry:
        print("now", now.isoformat(), "| state", state, "| open legs", open_legs, "| feed status", S.get("status"))
        print("raw messages:", json.dumps(msgs)[:1500])
        print("windows:", [(fmt(a), fmt(b), s) for a, b, s in wins])
        print("would do:", acts, "| told:", msgs_out)
        return
    for kind, text in acts:
        if kind == "pause":
            import control
            control.set_state(SID, "paused")
            S["mine"] = mine
            msgs_out.append("MAINTENANCE PAUSE: " + text)
        elif kind == "resume":
            import control
            control.set_state(SID, "running")
            msgs_out.append("MAINTENANCE RESUME: " + text)
        elif kind == "warn":
            key = text[:60]
            if key not in S["warned"]:
                S["warned"].append(key); msgs_out.append("MAINTENANCE WARNING: " + text)
    if not any(k == "pause" for k, _ in acts):
        S["mine"] = mine
    if S.get("fails", 0) == 6:
        msgs_out.append("Maintenance watcher could not read Delta's system_status feed for 30 minutes. Night sales are not affected; check Delta's app for maintenance notices.")
    S["told"] = S["told"][-50:]; S["warned"] = S["warned"][-50:]
    json.dump(S, open(ST_F, "w"), indent=1)
    if msgs_out:
        try:
            from nightwatch import tg_send
            for t in msgs_out:
                tg_send(t)
        except Exception as e:
            print("telegram failed:", type(e).__name__)
    print(now.strftime("%d-%b %H:%M"), "state", state, "windows", len(wins), "actions", [a for a, _ in acts])


if __name__ == "__main__":
    main()
