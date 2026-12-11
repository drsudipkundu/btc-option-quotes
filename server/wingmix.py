"""STAGE 39 (10-Dec-2026, Sudip "39 mix proceed"): MIX protection distance.

For the protection (far option) of every sold trend-leg / opposite-leg option (kinds "main" and "extra",
split parts and the 02:30 leftover included):
  - try 1.5 %, 2 %, 2.5 %, 3 %, 3.5 %, 4 % of BTC beyond the sold strike, closest first; take the first distance whose
    first candidate strike (same chain order as before: target, then 1 in, 1 out ...) is offered at an ask
    <= budget (25 %) x the sold option's price; none -> the normal 4 %;
  - on MOVED nights (HV14 > 0.28347) never farther than 2.5 %.
The buying itself is unchanged (same smart buy, same 50 % ceiling, same retries). Sold legs, sizes and timing are unchanged.
Touch strangle / third leg (their own distance) and insurance are not affected.
Backtest (agreed engine, Delta-like strikes, Rs per 0.01): profit 6,363 -> 6,016/yr, worst night -4,237 -> -2,192,
open loss -4,280 -> -2,208, drawdown 6,561 -> 2,880, capital 5,350 -> 2,760, return 119 % -> 218 %, 4-Dec -20.6 -> -12.8 USD.
Switch: state/night_wingmix.json {"on": true, "budget": 0.25, "moved_cap": 0.025}. "on": false = old 4 % rule at once.
Any error -> the normal distance is used (never blocks a hedge)."""
import os, json

HOME = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
CFG_F = os.path.join(HOME, "state", "night_wingmix.json")
DEF = dict(on=False, budget=0.25, moved_cap=0.025, steps=[0.015, 0.02, 0.025, 0.03, 0.035, 0.04])
MOVED_HV = 0.28347


def cfg():
    c = dict(DEF)
    try:
        c.update(json.load(open(CFG_F)))
    except Exception:
        pass
    return c


def pick_w(bot, leg, spot, w):
    """protection distance for this sold leg; returns w unchanged when the rule does not apply"""
    c = cfg()
    if not c.get("on"):
        return w
    std = float(bot.cfg.get("wing") or 0)
    if std <= 0 or abs(w - std) > 1e-9:          # someone asked for its own distance (touch strangle, third leg): leave it
        return w
    if leg.get("kind") not in ("main", "extra") or leg.get("dir", "S") != "S":
        return w
    if leg.get("w_mix"):
        return float(leg["w_mix"])
    e = float(leg.get("entry") or 0)
    if e <= 0 or spot <= 0:
        return w
    sel = std
    why = "no closer distance within the %.0f %% budget" % (float(c["budget"]) * 100)
    for ww in c["steps"]:
        ww = float(ww)
        if ww > std + 1e-9:
            break
        cands = bot._wing_cands_raw(leg, spot, ww)
        if cands and 0 < float(cands[0].get("ask") or 0) <= float(c["budget"]) * e:
            sel = ww
            why = "closest within the %.0f %% budget" % (float(c["budget"]) * 100)
            break
    moved = float((bot.S or {}).get("hv14_night") or 0) > MOVED_HV
    if moved and sel > float(c["moved_cap"]) + 1e-9:
        sel = float(c["moved_cap"])
        why = "moved night, capped at %.1f %%" % (float(c["moved_cap"]) * 100)
    try:
        for l in bot.S.get("legs", []):
            if l.get("id") == leg.get("id") and leg.get("id", -1) >= 0:
                l["w_mix"] = sel
                l["w_mix_why"] = why
        leg["w_mix"] = sel
        leg["w_mix_why"] = why
        if abs(sel - std) > 1e-9:
            bot.log("stage 39 MIX: protection for %s (sold @ %.1f) at %.1f %% instead of %.1f %%%s" % (
                leg.get("sym", "?"), e, sel * 100, std * 100, " (moved night, cap %.1f %%)" % (float(c["moved_cap"]) * 100) if moved else ""))
    except Exception:
        pass
    return sel


def explain(leg, strike, spot):
    """11-Dec-2026: one line for the HEDGE BOUGHT message - the distance MIX aimed at and why, and whether the buyer had to go
    farther (nearer strikes above the price ceiling). Empty when MIX did not set a distance."""
    try:
        w = leg.get("w_mix")
        if not w or not spot:
            return ""
        got = abs(float(strike) - float(leg["strike"])) / float(spot)
        s = "; MIX aimed %.1f %% (%s)" % (float(w) * 100, leg.get("w_mix_why") or "rule")
        if got > float(w) + 0.004:
            s += ", nearer strikes cost more than the price ceiling so the buyer went farther"
        return s
    except Exception:
        return ""
