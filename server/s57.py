"""STAGE 57 (21-Dec-2026, Sudip 10:01 "Built"): exchange-stop fills are never missed.
Found in the crash rehearsal of 19-Dec (4-Dec night, Delta API dead in the crash):
 1. API back after the Delta-side stop had filled: the bot bought protection for the put already closed, then sold it back.
 2. API dead until expiry: the stop's order record was dropped when it could not be read, so the bot booked the put as
    held to expiry (rehearsal: bot -107 USD against -75 USD on Delta). Money on Delta was right, the books were not.
Fix:
 - estop_live: a stop whose final state cannot be read is kept as "pending" and read again until its state is known
   (also across the night change); fills found then are booked as EXIT-EXCHANGE-STOP.
 - nightlive.step: the stops are read at the TOP of every step (every 15 s, at once after a read failure), so a fill is
   booked before any protection retry, universal exit or settlement.
 - Settlement / universal exit wait while a stop's fate is unknown (API down), up to 3 h after expiry; then they go on
   and a message asks to check Delta by hand.
Switch, read every step: state/night_s57.json {"on": true, "every_s": 15, "hold_h": 3}. "on": false = stage 56 behaviour.
"""
import os, json, time

HOME = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
CF = os.path.join(HOME, "state", "night_s57.json")
DEF = dict(on=False, every_s=15, hold_h=3)


def cfg():
    c = dict(DEF)
    try:
        c.update(json.load(open(CF)))
    except Exception:
        pass
    return c


def pre(bot, now):
    """at the top of step(): read the exchange stops. returns (booked_something, hold_settlement)"""
    c = cfg()
    if not c.get("on"):
        return False, False
    import estop_live as ES
    if not ES._live(bot) or not ES.ecfg().get("on", True):
        return False, False
    e = ES._st(bot)
    if not e.get("stops") and not e.get("pend"):
        return False, False
    ts = now.timestamp()
    due = ts - float(e.get("s57_t") or 0) >= float(c["every_s"]) or e.get("unread")
    booked = False
    if due:
        e["s57_t"] = ts
        try:
            booked = bool(ES.sync(bot, now))
        except Exception as x:
            e["unread"] = max(1, int(e.get("unread") or 0))
            bot.log("s57 stop read failed: %s" % x)
    hold = False
    exp = float(bot.S.get("exp") or 0)
    hm = now.hour * 100 + now.minute
    end_due = exp and bot.open_legs() and (ts > exp + 600 or (bot.S.get("night") and now.strftime("%Y-%m-%d") > bot.S["night"] and hm >= 1720))
    if end_due and e.get("unread"):
        if ts < exp + float(c["hold_h"]) * 3600:
            hold = True
            if not e.get("hold_told"):
                e["hold_told"] = True
                bot.notify("%s night not booked yet" % bot.lab, "Delta cannot be read, so it is not known whether the exchange stop filled. "
                           "Settlement and the 17:20 exit wait until Delta answers (at most %g h after expiry)." % float(c["hold_h"]))
                bot.save()
        elif not e.get("hold_gave_up"):
            e["hold_gave_up"] = True
            bot.notify("%s CHECK DELTA BY HAND" % bot.lab, "Delta still cannot be read %g h after expiry. The night is booked without "
                       "knowing whether the exchange stop filled; the running total may be wrong." % float(c["hold_h"]))
            bot.save()
    return booked, hold
