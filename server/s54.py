"""STAGE 54 (18-Dec-2026, Sudip 13:18 "Built 54"): moved-night multiplier 3 -> 2 for the LIVE seller only.
On a moved night (HV14 > 0.28347) the trend leg was base x 3; now base x mult (2). Everything after it (flags x1.5,
pmin 20, split entry, protections, tail) is unchanged and acts on the smaller trend leg.
Rule 9 on stage 53 (return %, 3x -> 2x): real Delta MIX 357 -> 397, Deribit 224 -> 262, model 227 -> 265; better at
4/3/2.5/2 % too (15 of 15). Profit per 0.01 -22 to -27 %; stress open loss 3,394 -> 2,260 per 0.01.
Sizing figure NOT changed (Sudip: skip sizing for later).
Only the process started as nightlive.py uses it (paper copies / v6 / shadow fleet keep x3).
Switch, read every night (no restart): state/night_moved_mult.json {"on": true, "mult": 2, "procs": ["nightlive.py"]}.
"""
import os, sys, json, time
HOME = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
CF = os.path.join(HOME, "state", "night_moved_mult.json")
SEEN = os.path.join(HOME, "state", "s54_last.json")


def cfg():
    try:
        return json.load(open(CF))
    except Exception:
        return {}


def proc():
    m = sys.modules.get("__main__")
    return os.path.basename(getattr(m, "__file__", "") or (sys.argv[0] if sys.argv else ""))


def mult(default=3.0, c=None):
    """moved-night multiplier for this process (default 3 when off, wrong process, bad file or bad value)."""
    c = cfg() if c is None else c
    try:
        if not c.get("on") or proc() not in c.get("procs", ["nightlive.py"]):
            return default
        m = float(c.get("mult", default))
        if not (1.0 <= m <= 3.0):
            return default
        try:
            json.dump(dict(t=int(time.time()), proc=proc(), mult=m), open(SEEN, "w"))
        except Exception:
            pass
        return m
    except Exception:
        return default


def report_mult(default=3.0):
    """for the status reports (run by cron, not by nightlive): the live multiplier if the switch is on."""
    c = cfg()
    try:
        m = float(c.get("mult", default))
        return m if c.get("on") and 1.0 <= m <= 3.0 else default
    except Exception:
        return default
