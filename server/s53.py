"""STAGE 53 (17-Dec-2026, Sudip 09:43 "Please proceed"): two protections for thin-premium / calm nights. Each has its own switch.
 A. pmin (state/night_pmin.json {"on": true, "pmin": 20}): when the option being sold bids below pmin USD,
    the x1.5 flag boost is NOT applied (trend leg stays at its planned size) and the extra "boost" sale is not made.
    It never cuts below the planned size and never touches the no-flag x0.5.
 B. calm-night tail (state/night_tail.json "calm_h": 0.35, "calm_k": 4): when HV14 is below calm_h the tail option's
    cost cap (heat gauge 0.25 / 0.5 / 0.75 x tonight's net premium) is multiplied by calm_k. 0 / missing = off.
 Backtest (stage 52 -> both, Rs per 0.01): real Delta worst night -938 -> -434 at every protection level; stress open loss
 -4,963 -> -3,394, stress drawdown 9,468 -> 5,664; profit -8 % real, -1.5 % stress."""
import os, json

HOME = os.path.dirname(os.path.abspath(__file__))
PMIN_F = os.path.join(HOME, "state", "night_pmin.json")


def pmin_cfg():
    v = dict(on=False, pmin=20.0)
    try:
        v.update(json.load(open(PMIN_F)))
    except Exception:
        pass
    return v


def flag_cap(bot, tag, o, planned, rq, note, cfg=None):
    """(quantity, note): planned size instead of the flag-boosted size when the sold option's bid is below pmin"""
    c = cfg or pmin_cfg()
    if tag != "trend" or not c.get("on") or not o:
        return rq, note
    bid = float(o.get("bid") or 0)
    if rq > float(planned) * (1 + 1e-6) and 0 < bid < float(c["pmin"]):
        S = bot.S
        S["rich_mult"] = 1.0
        S["pmin_night"] = S.get("night")
        if isinstance(S.get("flags_night"), dict):
            S["flags_night"]["mult"] = 1.0
            S["flags_night"]["pmin"] = True
        add = "thin premium (bid %.1f below %.0f USD): flag boost NOT applied, trend leg stays x 1.0" % (bid, float(c["pmin"]))
        note = (note + " | " if note else "") + add
        try:
            bot.notify("%s flag boost off tonight (thin premium)" % getattr(bot, "lab", "NIGHT"), add)
        except Exception:
            pass
        return float(planned), note
    return rq, note


def boost_ok(o, cfg=None):
    """False = do not make the extra boost sale (its option bids below pmin)"""
    c = cfg or pmin_cfg()
    if not c.get("on") or not o:
        return True
    bid = float(o.get("bid") or 0)
    return not (0 < bid < float(c["pmin"]))


def calm_cap(capx, hv, cfg, note=""):
    """(cap, note): tail cost cap x calm_k on a calm night (HV14 below calm_h)"""
    try:
        h, k = float(cfg.get("calm_h") or 0), float(cfg.get("calm_k") or 1)
    except Exception:
        return capx, note
    if h > 0 and k > 0 and hv and 0 < float(hv) < h:
        return capx * k, (note + "; " if note else "") + "calm night (HV14 %.2f below %.2f): cap x %g = %.2f x premium" % (float(hv), h, k, capx * k)
    return capx, note
