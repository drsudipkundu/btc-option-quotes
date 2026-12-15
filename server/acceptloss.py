"""Telegram /acceptloss (15-Dec-2026, Sudip 12:15): change the ACCEPTED LOSS of the drawdown-based automatic base from Telegram.
  /acceptloss            show the accepted loss, the loss per 0.01 BTC and the base it gives at today's BTC price
  /acceptloss 30000      ask to change it (Rs 10,000 to 60,000)
  /acceptloss yes        confirm within 3 minutes. Anything else = no change.
The base itself is still worked out by autosize.py at 23:22 IST (cut after losses, BTC-price scaling, ceiling all stay)."""
import os, sys, json, time, urllib.request, subprocess
HOME = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
sys.path.insert(0, HOME)
LO, HI = 10000.0, 60000.0


def _spot():
    try:
        u = "https://api.india.delta.exchange/v2/tickers/BTCUSD"
        t = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "acceptloss"}), timeout=10))["result"]
        return float(t.get("spot_price") or t.get("mark_price"))
    except Exception:
        return None


def base_for(c, accepted, spot):
    per = float(c["worst_open_per001_inr"]) * float(c["open_mult"])
    if c.get("scale_with_spot", True) and spot:
        per *= spot / float(c["ref_spot"])
    return int(max(0.0, accepted / per * 0.01) / 0.01 + 1e-9) / 100.0, per


def rs(x):
    return "Rs %s" % format(int(round(x)), ",")


def cmd(a, st, sz=None, spot=None):
    if sz is None:
        import sizing_v7 as sz
    c = sz.load()
    cur = float(c["accepted_dd_inr"])
    spot = spot if spot is not None else _spot()
    b, per = base_for(c, cur, spot)
    head = "ACCEPTED LOSS now %s -> base %.2f BTC at BTC %s (loss per 0.01 BTC %s; profit steps add more)." % (
        rs(cur), b, "%.0f" % spot if spot else "?", rs(per))
    if not a:
        return head + "\nChange: /acceptloss 30000 (10,000 to 60,000), then /acceptloss yes within 3 minutes."
    if a == ["yes"]:
        want = st.get("al_want")
        if want is None or time.time() - st.get("al_ask", 0) > 180:
            return "Nothing waiting. Send /acceptloss 30000 first."
        st["al_want"] = None
        c["accepted_dd_inr"] = float(want)
        sz.save(c)
        b2, _ = base_for(c, want, spot)
        return "ACCEPTED LOSS CHANGED %s -> %s. Base about %.2f BTC from the next 23:22 IST check (the ceiling and the balance still apply)." % (rs(cur), rs(want), b2)
    try:
        want = float(a[0].replace(",", ""))
    except Exception:
        return "Send a number: /acceptloss 30000"
    if not (LO <= want <= HI):
        return "REFUSED: the accepted loss must be Rs 10,000 to 60,000."
    b2, _ = base_for(c, want, spot)
    st["al_want"], st["al_ask"] = want, time.time()
    return "%s\nACCEPTED LOSS asks: change %s -> %s (base about %.2f BTC)? Send /acceptloss yes within 3 minutes. Anything else = no change." % (head, rs(cur), rs(want), b2)
