"""STAGE 59 (23-Dec-2026, Sudip 09:05 "Yes built"): the TAIL BUY is not stopped by a halt (a halt = the bot's record and Delta differ).
A halt still stops every new SALE. The tail only buys, once a night, inside its cost limit - but its size comes from the bot's record, so during a halt:
 - Delta itself must show a sold option on that side; if Delta cannot be read nothing is bought and it is tried again (every `every_s` seconds);
 - every sold option counts with the smaller of the two quantities (record, Delta);
 - the net premium behind the cost limit is the smaller of (record, corrected record);
 - the message says that the tail was bought while halted.
The profit lock / trail of a tail already bought also keeps running. Also without a halt: while an earlier buy order on the same side is not yet
settled (stage 58) the tail waits instead of being used up.
Switch (read every time, no restart): state/night_s59.json {"on": true}; off or no file = old behaviour (no tail in a halt)."""
import os, json, time
C = 0.001
WAIT = "wait"


def cfg():
    c = dict(on=False, every_s=20)
    try:
        c.update(json.load(open(os.path.join(os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot")), "state", "night_s59.json"))))
    except Exception:
        pass
    return c


def blocked(bot):
    """True = halted and stage 59 is off: the old behaviour (no tail)"""
    return bool(bot.S.get("halt")) and not cfg().get("on")


def legs_for(bot, side, legs):
    """called when a trigger fired. returns the legs to size with, WAIT (try again later) or None (nothing sold on Delta on that side)"""
    if not cfg().get("on"):
        return legs
    try:
        import s58
        if any(not p["ro"] and p["side"] == "buy" and p["sym"][0] == side[0] for p in (bot.S.get("pend58") or [])):
            return WAIT
    except Exception:
        pass
    if not bot.S.get("halt"):
        return legs
    ts = time.time()
    if ts < getattr(bot, "_t59", 0):
        return WAIT
    bot._t59 = ts + float(cfg()["every_s"])
    try:
        real = bot.real_positions()
    except Exception as e:
        bot.log("s59 tail due while halted, Delta could not be read: %s - trying again" % e)
        return WAIT
    room = {k: max(0, -int(round(float(v)))) for k, v in real.items() if str(k)[0] == side[0]}      # sold contracts on Delta
    out, sold = [], 0
    for l in legs:
        if l.get("dir") == "S" and l["side"] == side and not l.get("closed") and l.get("kind") != "wing":
            n = min(int(round(float(l["qty"]) / C)), room.get(l["sym"], 0))
            room[l["sym"]] = room.get(l["sym"], 0) - n
            sold += n
            if n <= 0:
                continue
            l = dict(l, qty=round(n * C, 3))
        out.append(l)
    if sold <= 0:
        T = bot.S.get("tail") or {}
        if not T.get("told59"):
            T["told59"] = True
            bot.notify("%s tail buy not needed" % bot.lab, "halted; Delta shows no sold %s that the bot also has on record, so no tail is bought" % ("call" if side == "CE" else "put"))
        return None
    return out


def note(bot):
    return " | bought while HALTED, size checked against Delta" if bot.S.get("halt") else ""
