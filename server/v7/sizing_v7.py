"""v7 DRAWDOWN BASED AUTO SIZING (2-Dec-2026). Used by autosize.py (cron 23:22 IST). Pure maths + a small state file; never places an order.
Sudip's rule (1-Dec): the base is sized from the DRAWDOWN he accepts, not from the capital in the account.
  accepted drawdown = Rs 25,000 to start; every Rs 25,000 of PROFIT earned since the install adds half of it (Rs 12,500); a loss steps it
  down again at once (the profit counter falls, the steps follow).
  base = accepted drawdown / (planned loss per 0.01 BTC of base), rounded DOWN to 0.01.
  planned loss per 0.01 (split + 1% shift model, BTC 60,500, scaled with the BTC price):
     basis 'open'   (START): worst open loss in a night 3,900 x 1.25 = 4,875  -> 25,000 -> base 0.05
     basis 'closed' (switch): worst closed night 1,542 x safety 2.0 = 3,084   -> 25,000 -> base 0.08
  The present capital based sizing stays: final base = min(drawdown base, capital base); capital mode = the old rule only.
Settings and state: state/sizing_v7.json
"""
import os, json, time

HOME = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
SZ_F = os.path.join(HOME, "state", "sizing_v7.json")
NIGHT_F = os.path.join(HOME, "state", "night_nlive.json")
DEF = dict(mode="drawdown", basis="open", accepted_dd_inr=25000.0, step_profit_inr=25000.0, share=0.5, safety=2.0,
           worst_closed_per001_inr=1542.0, worst_open_per001_inr=3900.0, open_mult=1.25, ref_spot=60500.0, scale_with_spot=True)


def jload(p):
    try:
        return json.load(open(p))
    except Exception:
        return {}


def load():
    v = dict(DEF)
    v.update(jload(SZ_F))
    return v


def save(v):
    os.makedirs(os.path.dirname(SZ_F), exist_ok=True)
    json.dump(v, open(SZ_F + ".tmp", "w"))
    os.replace(SZ_F + ".tmp", SZ_F)


def floor001(x):
    return int(max(0.0, x) / 0.01 + 1e-9) / 100.0


def night_total_pnl():
    """running net P&L of the live night bot in USD (fees included) from its own record"""
    try:
        return float(jload(NIGHT_F).get("total_pnl") or 0.0)
    except Exception:
        return 0.0


def dd_base(c, spot, profit_usd, fx):
    """pure: returns dict(base, accepted, profit_inr, steps, per001, basis)"""
    profit_inr = profit_usd * fx
    steps = int(max(0.0, profit_inr) // float(c["step_profit_inr"]))
    accepted = float(c["accepted_dd_inr"]) + float(c["share"]) * float(c["step_profit_inr"]) * steps
    if str(c["basis"]) == "closed":
        per = float(c["worst_closed_per001_inr"]) * float(c["safety"])
    else:
        per = float(c["worst_open_per001_inr"]) * float(c["open_mult"])
    if c.get("scale_with_spot", True) and spot and spot > 0:
        per *= float(spot) / float(c["ref_spot"])
    base = floor001(accepted / per * 0.01)
    return dict(base=base, accepted=accepted, profit_inr=profit_inr, steps=steps, per001=per, basis=str(c["basis"]))


def info(spot, fx, now_ts, commit=True):
    """None in capital mode. In drawdown mode: dd_base() dict, starting the profit counter at the first call (commit=True saves it)."""
    c = load()
    if str(c.get("mode")) != "drawdown":
        return None
    if c.get("pnl0_usd") is None:
        c["pnl0_usd"] = night_total_pnl()
        c["start_ts"] = now_ts
        if commit:
            save(c)
    d = dd_base(c, spot, night_total_pnl() - float(c["pnl0_usd"]), fx)
    d["start_ts"] = c.get("start_ts")
    return d


def line(d, fx):
    rs = lambda x: "Rs %s" % format(int(round(x, -2)), ",")
    return "DRAWDOWN SIZING (%s-loss basis): accepted drawdown %s, profit since start %s (step %d) -> base %.2f BTC" % (
        d["basis"], rs(d["accepted"]), rs(d["profit_inr"]), d["steps"], d["base"])
