#!/usr/bin/env python3
"""guardwatch.py (7-Dec-2026) - the live position GUARD as its own small program (was inside the paper nightbot).
Every 10 minutes (cron): read the live night account (serverbot) on Delta (GET only) and compare its BTC option/futures
positions with what the live night seller (nightlive) and a live ladder on the same account should hold.
A change in agreement is told once (Telegram + email): "GUARD position mismatch", "GUARD cannot read", "GUARD back in agreement".
Same guard.watch() and the same state file as before, so running beside nightbot's copy never sends a message twice.
Never places, changes or cancels an order.   --show : one look, print only, send nothing."""
import os, sys, json, time

HOME = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
sys.path.insert(0, HOME)


def live_expected(acct):
    """contracts the LIVE night seller should hold in this account: short = negative (copy of nightbot.live_expected)"""
    try:
        cfg = json.load(open(os.path.join(HOME, "state", "night_live_cfg.json")))
        if str(cfg.get("acct", "")).lower() != acct or not cfg.get("armed"):
            return {}
        S = json.load(open(os.path.join(HOME, "state", "night_nlive.json")))
    except Exception:
        return {}
    exp = {}
    if S.get("exp") and time.time() >= S["exp"]:
        S = dict(S, legs=[])                   # after 17:30 Delta has settled the options
    for l in S.get("legs", []):
        if l.get("closed"):
            continue
        n = int(round(float(l.get("qty", 0)) / 0.001))
        exp[l["sym"]] = exp.get(l["sym"], 0) + (-n if l.get("dir") == "S" else n)
    try:  # BTCUSD futures owned by a live ladder on this account
        L = json.load(open(os.path.join(HOME, "state", "ladder_expected_%s.json" % acct)))
        if time.time() - L.get("ts", 0) < 600 and L.get("BTCUSD"):
            exp["BTCUSD"] = int(L["BTCUSD"])
    except Exception:
        pass
    return {k: v for k, v in exp.items() if v}


def notify(subject, body=""):
    try:
        import nightwatch as NW
        NW.tg_send(("%s\n%s" % (subject, body))[:900])
    except Exception as e:
        print("telegram failed:", type(e).__name__)
    try:
        from dotenv import load_dotenv
        load_dotenv(os.path.join(HOME, ".env"))
        import bot as B
        B.MODE = "LIVE"
        B.Notifier()._send_now("[DeltaBot LIVE] " + subject, body)
    except Exception as e:
        print("email failed:", type(e).__name__)


def main(show=False):
    import guard, liveorders as LO
    acct = os.getenv("GUARD_ACCT", "serverbot").lower()
    if acct not in LO.accounts():
        print("account %s not configured" % acct); return None
    st = {}
    try:
        st = json.load(open(os.path.join(HOME, "state", "ordertest_state.json")))
    except Exception:
        pass
    exp = live_expected(acct)
    cl = LO.Live(acct)
    if show:
        real = {k: v for k, v in cl.positions().items() if str(k).startswith(("BTC", "C-BTC", "P-BTC"))}
        print("expected", exp, "\nreal", real, "\ndiffs", guard.reconcile(real, exp, ()))
        return None
    return guard.watch(cl, acct, exp, notify=notify, busy=(st.get("status") == "running"))


if __name__ == "__main__":
    try:
        r = main(show="--show" in sys.argv)
        if r is not None:
            print(time.strftime("%Y-%m-%d %H:%M"), "ok" if r.get("ok") else "PROBLEM", r.get("diffs") or r.get("err") or "")
    except Exception as e:
        print(time.strftime("%Y-%m-%d %H:%M"), "guardwatch failed:", type(e).__name__, str(e)[:200])
