"""13-Dec-2026 stage 46: offline checks for maintwatch.py (no network, no state files touched)."""
import datetime as dt
import maintwatch as M

IST = M.IST
ok = 0


def check(c, name):
    global ok
    if not c:
        raise AssertionError(name)
    ok += 1
    print("PASS", name)


def t(d, h, m):
    return dt.datetime(2026, 12, d, h, m, tzinfo=IST)


W = [(t(14, 1, 0).timestamp(), t(14, 2, 0).timestamp(), "Delta")]
# feed parsing
msgs = [{"type": "system_status", "status": "live", "event": "maintenance_scheduled",
         "maintenance_start_time": int(W[0][0] * 1e6), "maintenance_finish_time": int(W[0][1] * 1e6)}]
wins, st, new = M.merge({}, msgs)
check(st == "live" and len(new) == 1 and abs(list(wins.values())[0]["start"] - W[0][0]) < 1, "scheduled event is stored as a window")
wins, st, new = M.merge(wins, msgs)
check(new == [], "same window is not announced twice")
import copy
w2, _, _ = M.merge(copy.deepcopy(wins), [dict(msgs[0], event="maintenance_cancelled")])
check(M.active_windows(w2, {}, t(13, 12, 0).timestamp()) == [], "cancelled window is dropped")
check(len(M.active_windows(wins, {}, t(13, 12, 0).timestamp())) == 1, "scheduled window is active")
man = {"windows": [["2026-12-20T03:00+05:30", "2026-12-20T04:00+05:30"]]}
check(len(M.active_windows({}, man, t(19, 12, 0).timestamp())) == 1, "manual window is read")
# decisions
a, mine = M.decide(t(13, 20, 55), W, "running", None, False)
check(a == [] and mine is None, "20:55: nothing yet")
a, mine = M.decide(t(13, 21, 0), W, "running", None, False)
check(a and a[0][0] == "pause" and mine["night"] == "2026-12-13", "21:00: tonight's sale paused (window 01:00-02:00 inside the night)")
a2, mine2 = M.decide(t(13, 21, 5), W, "paused", mine, False)
check(a2 == [] and mine2 == mine, "already paused by itself: nothing more")
a3, m3 = M.decide(t(14, 2, 25), W, "paused", mine, False)
check(a3 == [], "02:25: still paused (window + 30 min not over)")
a4, m4 = M.decide(t(14, 2, 31), W, "paused", mine, False)
check(a4 and a4[0][0] == "resume" and m4 is None, "02:31: resumes by itself")
a5, m5 = M.decide(t(14, 2, 31), W, "running", mine, False)
check(a5 == [] and m5 is None, "Sudip already resumed: nothing done")
a6, m6 = M.decide(t(13, 21, 0), W, "paused", None, False)
check(a6 == [] and m6 is None, "Sudip's own /pause: never touched, never resumed by the watcher")
a7, _ = M.decide(t(14, 21, 0), W, "running", None, False)
check(a7 == [], "next night (14-Dec 23:30) is clear: no pause")
Wday = [(t(14, 10, 0).timestamp(), t(14, 11, 0).timestamp(), "Delta")]
a8, _ = M.decide(t(13, 22, 0), Wday, "running", None, False)
check(a8 and a8[0][0] == "pause", "a daytime window before the 17:30 expiry also skips the night")
Wlate = [(t(14, 18, 30).timestamp(), t(14, 19, 0).timestamp(), "Delta")]
a9, _ = M.decide(t(13, 22, 0), Wlate, "running", None, False)
check(a9 == [], "a window after the 17:30 expiry does not skip the night")
a10, _ = M.decide(t(13, 21, 0), W, "running", None, True)
check([k for k, _ in a10] == ["warn"], "open position: only a warning, no pause, no orders")
a11, _ = M.decide(t(13, 23, 35), W, "running", None, False)
check(a11 == [], "after 23:28 no late pause (sale time handled by the bot)")
print("ALL %d MAINT CHECKS PASSED" % ok)
