"""STAGE 52 (15-Dec-2026, Sudip 10:19): STEP-IN FLOOR linked to the market ("ATM share").
The nearest strike the night sell may step in to = the nearest out-of-the-money strike whose mark price is at most
fp (4 %) of the mark price of the option nearest BTC (same side). Never farther than the old floor (1.4 normal moves).
Calm market: prices fall off fast -> floor comes closer -> the bot can sell nearer and still get a bid >= 10.
Stormy market: far options stay dear -> floor stays out.  The bid >= 10 rule and the protection checks are unchanged.
Backtest (on stage 51): real Delta 2024-26 4,246 -> 4,507/yr, return 349 -> 371 %, worst night / open loss / capital same;
Deribit 2020-26 same profit; crash model -160/yr, worst night same.  Switch: state/night_floor.json {"on": true, "fp": 0.04}.
"""
import os, json
HOME = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
CF = os.path.join(HOME, "state", "night_floor.json")
LAST = {}


def cfg():
    try:
        return json.load(open(CF))
    except Exception:
        return {}


def atm_floor(spot, opts, live, put, c=None):
    c = cfg() if c is None else c
    if not c.get("on") or live in (0, 9999999) or not opts:
        return live
    fp = float(c.get("fp", 0.04))
    ok = [o for o in opts if float(o.get("mark") or 0) > 0]
    if not ok:
        return live
    a = min(ok, key=lambda o: abs(float(o["strike"]) - spot))
    pa = float(a["mark"])
    side = sorted([o for o in ok if (float(o["strike"]) < spot if put else float(o["strike"]) > spot)],
                  key=lambda o: -float(o["strike"]) if put else float(o["strike"]))
    for o in side:
        k = float(o["strike"])
        if (k < live) if put else (k > live):
            break
        if float(o["mark"]) <= fp * pa:
            LAST[("PE" if put else "CE")] = dict(floor=k, old=live, atm=a["strike"], atm_mark=pa, mark=o["mark"])
            return k
    return live
