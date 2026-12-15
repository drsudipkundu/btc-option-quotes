"""15-Dec-2026 STAGE 53-net-A (Sudip 19:35: "There is no harm in that rule so build"). Delta API health gate for the 23:30 sale.
Extra layer only: it can SKIP a night sale, never place, change or close anything.

Every minute (cron) it does the same READ the watchman does (private positions + wallet + public BTC ticker,
nightwatch.read_account) and keeps a 2-hour ok/fail history in state/apiwatch.json.
Rule (night sell, SID nlive):
  between 22:30 and 23:28 IST, if the bot is "running", no night legs are open and Delta was NOT stable -
  5 or more failed minutes in the last 30 minutes, or the latest 2 reads in a row failed - the bot is set to "paused"
  (the same switch as /pause), tonight's sale is skipped, Sudip is told on Telegram.
  It resumes by itself at 00:00 IST (after the sale time), ONLY if the pause was its own and the maintenance
  watcher is not holding its own pause. A /pause by Sudip is never undone. /resume overrides at any time.
Run: python3 apiwatch.py [--dry]
"""
import os, sys, json, time, datetime as dt

HOME = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HOME)
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
ST_F = os.path.join(HOME, "state", "apiwatch.json")
SID = "nlive"
LOOK_S = 30 * 60
MIN_FAILS = 5            # failed minutes in the last 30 (Sudip 19:39: raise from 2); override in state/apiwatch_cfg.json {"min_fails": N}
LAST_BAD = 2             # or the latest N reads in a row failed (still failing at sale time)
KEEP_S = 2 * 3600


def load(p, d):
    try:
        return json.load(open(p))
    except Exception:
        return d


def unstable(hist, ts):
    """hist: [[ts, ok(0/1), why]]. True + text if Delta was not stable."""
    recent = [h for h in hist if ts - h[0] <= LOOK_S]
    fails = [h for h in recent if not h[1]]
    mf = int(load(os.path.join(HOME, "state", "apiwatch_cfg.json"), {}).get("min_fails", MIN_FAILS))
    last_bad = len(hist) >= LAST_BAD and all(not h[1] for h in hist[-LAST_BAD:])
    if len(fails) >= mf or last_bad:
        return True, "%d failed minutes in the last 30%s" % (len(fails), " (still failing now)" if last_bad else "")
    return False, "%d failed minutes in the last 30" % len(fails)


def decide(now, hist, state, mine, open_legs, maint_mine):
    acts = []
    ts = now.timestamp()
    hm = now.hour * 100 + now.minute
    if mine and mine.get("until", 0) <= ts:
        if state == "paused" and not maint_mine:
            acts.append(("resume", "Tonight's skipped sale time has passed: night sales allowed again (the bot paused itself for Delta API trouble)."))
        mine = None
    bad, why = unstable(hist, ts)
    if bad and not mine and 2230 <= hm <= 2328 and state == "running" and not open_legs:
        a = dt.datetime(now.year, now.month, now.day, 23, 20, tzinfo=IST)
        until = (a + dt.timedelta(minutes=40)).timestamp()
        mine = dict(night=str(now.date()), until=until, why=why)
        acts.append(("pause", "Delta API not stable before the sale (%s). Tonight's 23:30 sale is SKIPPED automatically (bot paused). "
                     "It resumes by itself at 00:00 IST. /resume overrides if you are sure Delta is fine." % why))
    return acts, mine


def main():
    dry = "--dry" in sys.argv
    now = dt.datetime.now(IST)
    S = load(ST_F, dict(hist=[], mine=None))
    ok, why = 1, ""
    try:
        from nightwatch import read_account
        read_account()
    except Exception as e:
        ok, why = 0, ("%s %s" % (type(e).__name__, str(e)[:60]))
    S["hist"] = [h for h in S.get("hist", []) if now.timestamp() - h[0] <= KEEP_S] + [[now.timestamp(), ok, why]]
    try:
        import control
        state = control.get(SID)["state"]
    except Exception:
        state = "unknown"
    n = load(os.path.join(HOME, "state", "night_%s.json" % SID), {})
    open_legs = any(not l.get("closed") for l in n.get("legs", []))
    maint_mine = load(os.path.join(HOME, "state", "maint.json"), {}).get("mine")
    acts, mine = decide(now, S["hist"], state, S.get("mine"), open_legs, maint_mine)
    if dry:
        print("now", now.strftime("%d-%b %H:%M"), "| read", "OK" if ok else "FAIL " + why, "| state", state,
              "| open legs", open_legs, "|", unstable(S["hist"], now.timestamp())[1], "| would do", acts)
        return
    out = []
    for kind, text in acts:
        import control
        if kind == "pause":
            control.set_state(SID, "paused"); out.append("API GATE PAUSE: " + text)
        elif kind == "resume":
            control.set_state(SID, "running"); out.append("API GATE RESUME: " + text)
    S["mine"] = mine
    json.dump(S, open(ST_F, "w"))
    if out:
        try:
            from nightwatch import tg_send
            for t in out:
                tg_send(t)
        except Exception as e:
            print("telegram failed:", type(e).__name__)
    print(now.strftime("%d-%b %H:%M"), "read", ok, "state", state, "actions", [a for a, _ in acts])


if __name__ == "__main__":
    main()
