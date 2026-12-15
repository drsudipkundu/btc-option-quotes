#!/usr/bin/env python3
"""supervisor (6-Dec-2026) - second safety layer over the live night sell (serverbot). REPORT-ONLY in this version:
it sends GET requests only and never places, changes or cancels an order. Each problem goes to Telegram + email once
(and once more when it clears). A short summary goes out after the night (17:45 IST) and an "alive" line at 23:45 IST.
Sudip's plan (6-Dec): a few nights report-only, then acting for the risk-reducing steps; missed NEW sales are reported only.

Checks (IST):
 S1 always    nightlive service running; while a position is open the per-minute margin log is fresh (bot not frozen)
 S2 always    Delta option positions = the bot's records (net per option), seen twice in a row
 S3 23:25     tonight's size/limits written after 23:20 (autosize)
 S4 night     every open sold option fully protected 10 min after its sale (no-profit pairs count as protected)
 S5 23:40     the 23:30 decision ran for tonight (sold, or a reason: paused/disarmed/halted/brake/no-trade)
 S6 02:40     opposite leg hedge-first finished (sold, or the rest given up at 02:30)
 S7 02:40     v7 split finished (all sold, or stopped with a reason)
 S8 night     touch rule armed within 5 min after BTC touched a sold strike (with >= 2 h to expiry): smart touch (night_smart.json)
              or the old touch strangle (night_touch.json), whichever is on; neither on -> no check (11-Dec-2026)
 S9 night     a resting buy-back order on Delta for every open sold option (10 min after its sale)
 S10 02:40    no no-profit pair left open after 02:35 (or after its strike was touched)
 S11 always   no new sale while a brake block or a halt is on
 S12 17:26    17:20 exit done (nothing open in the bot's records)
 S13 17:40    Delta shows no option position on the night account after expiry
Run by cron every minute:  venv/bin/python supervisor.py      (--show: print checks, send nothing; --test: one Telegram line)
Settings: state/supervisor_cfg.json {"on": true, "mode": "report"}.
"""
import os, sys, json, time, subprocess, datetime as dt

H = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
sys.path.insert(0, H)
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
ACCT = os.environ.get("SV_ACCT", "serverbot")
C = 0.001
ST_F = os.path.join(H, "state", "supervisor.json")
CFG_F = os.path.join(H, "state", "supervisor_cfg.json")
NIGHT_F = os.path.join(H, "state", "night_nlive.json")
OPT = ("C-BTC", "P-BTC")


def jl(p, d=None):
    try:
        return json.load(open(p))
    except Exception:
        return {} if d is None else d


def js(p, d):
    json.dump(d, open(p + ".tmp", "w")); os.replace(p + ".tmp", p)


def mtime(p):
    try:
        return os.path.getmtime(p)
    except Exception:
        return 0.0


def legtime(l):
    try:
        return dt.datetime.fromisoformat(l.get("t")).timestamp()
    except Exception:
        return 0.0


# ---------------------------------------------------------------- reading (GET only)
class Env:
    """everything the checks read; the self-test replaces it with a fake"""
    def now(self):
        return dt.datetime.now(IST)

    def state(self):
        return jl(NIGHT_F)

    def cfg(self):
        return jl(os.path.join(H, "state", "night_live_cfg.json"))

    def service_active(self, name):
        try:
            return subprocess.run(["systemctl", "is-active", name], capture_output=True, text=True, timeout=10).stdout.strip() == "active"
        except Exception:
            return None

    def margin_log_age(self):
        return time.time() - mtime(os.path.join(H, "logs", "nightlive_margin.csv"))

    def limits_mtime(self):
        return mtime(os.path.join(H, "state", "limits.json"))

    def paused(self):
        try:
            import control
            return control.get("nlive")["state"] != "running" or os.path.exists(os.path.join(H, "STOP"))
        except Exception:
            return os.path.exists(os.path.join(H, "STOP"))

    def _lv(self):
        if not hasattr(self, "_l"):
            from liveorders import Live
            self._l = Live(ACCT)
        return self._l

    def positions(self):
        return {k: int(round(v)) for k, v in self._lv().positions().items() if str(k).startswith(OPT)}

    def open_orders(self):
        return self._lv()._p("GET", "/v2/orders", {"states": "open,pending"}).get("result") or []

    def spot(self):
        from liveorders import Pub
        tk = Pub()._http("GET", "/v2/tickers/BTCUSD")["result"]
        return float(tk.get("spot_price") or tk.get("mark_price") or 0)


# ---------------------------------------------------------------- checks
def open_legs(S):
    return [l for l in S.get("legs", []) if not l.get("closed")]


def sold_open(S):
    return [l for l in open_legs(S) if l.get("dir") == "S" and l.get("kind") not in ("ins", "wing")]


def cover(S, l):
    return round(sum(w["qty"] for w in S.get("legs", []) if w.get("kind") in ("wing", "ins") and w.get("cover") == l["id"] and not w.get("closed")), 3)


def expected(S):
    out = {}
    for l in open_legs(S):
        c = int(round(l["qty"] / C))
        out[l["sym"]] = out.get(l["sym"], 0) + (-c if l["dir"] == "S" else c)
    return {k: v for k, v in out.items() if v}


def tonight(now):
    """the night-sell date that owns this moment: from 23:30 to 17:30 next day it is the 23:30 date"""
    d = now.date() if now.hour * 100 + now.minute >= 2300 else now.date() - dt.timedelta(days=1)
    return d.isoformat()


def run_checks(E, st):
    """returns {key: text} of problems seen now (each key is one problem)"""
    now = E.now(); hm = now.hour * 100 + now.minute; ts = now.timestamp()
    S = E.state(); cfgv = E.cfg(); P = {}
    night = tonight(now)
    ol, so = open_legs(S), sold_open(S)
    # S1 bot alive / not frozen
    act = E.service_active("nightlive")
    if act is False:
        P["S1-down"] = "nightlive is NOT running (systemd says not active)"
    def _age(l):                                   # 9-Dec-2026: seconds since this leg was sold (unknown -> old)
        try:
            return ts - dt.datetime.fromisoformat(str(l.get("t"))).timestamp()
        except Exception:
            return 1e9
    # 9-Dec-2026 (Sudip): 5-minute grace - the margin log is not written while flat, so right after the 23:30 sale it looks old
    if so and E.margin_log_age() > 180 and min(_age(l) for l in so) > 300:
        P["S1-frozen"] = "a position is open but the bot's per-minute margin log is %d min old (bot may be frozen)" % (E.margin_log_age() // 60)
    # S2 positions match (twice in a row)
    try:
        real = None
        for _w in (0, 3, 6):                       # 15-Dec-2026: retry before alarm (Delta 500/502/503 blips)
            time.sleep(_w)
            try:
                real = E.positions(); break
            except Exception as _e:
                _err = _e
        if real is None:
            raise _err
        st["rf"] = 0
        exp_ = expected(S)
        diffs = sorted((s, real.get(s, 0), exp_.get(s, 0)) for s in set(real) | set(exp_) if real.get(s, 0) != exp_.get(s, 0))
        if diffs:
            st["mm"] = st.get("mm", 0) + 1
            if st["mm"] >= 2:
                P["S2-mismatch"] = "Delta and the bot disagree: " + "; ".join("%s Delta %+d vs bot %+d" % d for d in diffs[:6])
        else:
            st["mm"] = 0
    except Exception as e:
        real = None
        st["rf"] = st.get("rf", 0) + 1             # 15-Dec-2026: alarm only after 3 failed checks in a row (with retries each)
        if st["rf"] >= 3:
            P["S2-read"] = "could not read Delta positions (%d checks in a row): %s" % (st["rf"], str(e)[:80])
    # S3 sizing after 23:20
    if 2325 <= hm <= 2335:
        lim_t = dt.datetime.fromtimestamp(E.limits_mtime(), IST)
        if not (lim_t.date() == now.date() and lim_t.hour * 100 + lim_t.minute >= 2320):
            P["S3-size"] = "tonight's size/limits were not written after 23:20 (autosize may not have run; limits file from %s)" % lim_t.strftime("%d-%b %H:%M")
    # S4 protection
    for l in so:
        age = ts - legtime(l)
        if age > 600 and cover(S, l) < l["qty"] - 1e-9 and cfgv.get("wing", 0):
            P["S4-%d" % l["id"]] = "%s: %.3f BTC sold %d min ago, only %.3f BTC protected" % (l["sym"], l["qty"], age // 60, cover(S, l))
    # S5 23:30 decision ran
    if 2340 <= hm <= 2359:
        reason = []
        if not cfgv.get("armed"): reason.append("disarmed")
        if S.get("halt"): reason.append("halted")
        if E.paused(): reason.append("paused")
        if ts < float(S.get("brake_block_until") or 0): reason.append("brake block")
        if S.get("night") != night and not reason:
            P["S5-nodecision"] = "the 23:30 decision did not run for tonight (bot's night is %s)" % S.get("night")
        elif S.get("night") == night and not S.get("fired") and not reason:
            ns = S.get("nosale") or {}        # 10-Dec-2026: the bot's own reason
            st.setdefault("info", []).append("no sale tonight - %s" % ("; ".join(str(v) for v in ns.values()) if ns else "no plan fired, see the 23:33 decision report"))
    # S6 opposite leg done by 02:40
    if 240 <= hm <= 300:
        V = S.get("oppf") or {}
        if V.get("night") == night and not V.get("done"):
            P["S6-oppf"] = "opposite leg hedge-first still not finished after 02:30 (sold %.3f of %.3f BTC)" % (float(V.get("sold") or 0), float(V.get("Q") or 0))
    # S7 v7 split finished
    if 240 <= hm <= 300:
        V = S.get("v7") or {}
        if V.get("night") == night and not V.get("dead") and float(V.get("sold") or 0) < float(V.get("Q") or 0) - C:
            P["S7-v7"] = "v7 split not finished after 02:30: sold %.3f of %.3f BTC, no stop reason" % (float(V.get("sold") or 0), float(V.get("Q") or 0))
    # S8 touch strangle armed after a touch
    spot = None
    if so:
        try:
            spot = E.spot()
        except Exception:
            spot = None
    T = S.get("touch") or {}
    SMT = S.get("smart") or {}
    def _sw(f, k="on"):
        try:
            return bool(json.load(open(os.path.join(H, "state", f))).get(k))
        except Exception:
            return False
    old_on, smart_on = _sw("night_touch.json"), _sw("night_smart.json")      # 11-Dec-2026: watch whichever touch rule is on
    armed = (old_on and T.get("night") == S.get("night") and T.get("trig")) or (smart_on and SMT.get("night") == S.get("night") and SMT.get("side"))
    if spot and S.get("exp") and (old_on or smart_on) and ts < float(S["exp"]) - 7200 and not armed:
        for l in so:
            if l.get("kind") in ("main", "extra") and ((l["side"] == "CE" and spot >= l["strike"]) or (l["side"] == "PE" and spot <= l["strike"])):
                k = "S8-%d" % l["id"]
                st.setdefault("touch_seen", {}).setdefault(k, ts)
                if ts - st["touch_seen"][k] > 300:
                    P[k] = "BTC %.0f touched the sold strike %s more than 5 min ago but the %s is not armed" % (spot, l["sym"], "smart touch" if smart_on else "touch strangle")
    # S9 resting buy-back on Delta
    if so:
        try:
            orders = E.open_orders()
            have = set(o.get("product_symbol") for o in orders if str(o.get("side", "")).lower() == "buy")
            for l in so:
                if ts - legtime(l) > 600 and l["sym"] not in have and (ts < float(S.get("exp") or 0) - 900):
                    P["S9-%d" % l["id"]] = "%s: no resting buy-back order on Delta" % l["sym"]
        except Exception as e:
            P["S9-read"] = "could not read open orders: %s" % str(e)[:80]
    # S10 no-profit pairs handled
    if so and (240 <= hm < 1720):
        for l in so:
            bad = [w for w in S.get("legs", []) if w.get("kind") == "wing" and w.get("cover") == l["id"] and not w.get("closed") and float(w["entry"]) >= float(l["entry"]) - 1e-9]
            if bad and ts - legtime(l) > 600:
                P["S10-%d" % l["id"]] = "%s: a no-profit pair (protection cost >= sale price) is still open after 02:35" % l["sym"]
    # S11 no sale under a block / halt
    blk = float(S.get("brake_block_until") or 0)
    seen = st.setdefault("legs_seen", [])
    for l in [l for l in S.get("legs", []) if l.get("dir") == "S" and l.get("kind") not in ("ins", "wing")]:
        if l["id"] in seen:
            continue
        seen.append(l["id"])
        if (blk and legtime(l) < blk and legtime(l) > ts - 120 and legtime(l) > blk - 86400) or (S.get("halt") and legtime(l) > ts - 120):
            P["S11-%d" % l["id"]] = "a NEW sale %s happened while a brake block or halt was on" % l["sym"]
    st["legs_seen"] = seen[-300:]
    # S12 17:20 exit
    if 1726 <= hm <= 1735 and ol and S.get("exp") and ts > float(S["exp"]) - 600:
        P["S12-exit"] = "17:20 exit not done: %d leg(s) still open in the bot's records" % len(ol)
    # S13 flat after expiry
    if 1740 <= hm <= 1800 and real is not None and real:
        P["S13-flat"] = "after expiry Delta still shows option positions: %s" % ", ".join("%s %+d" % kv for kv in list(real.items())[:6])
    return P


# ---------------------------------------------------------------- messages
def send(subject, body):
    try:
        import nightwatch as NW
        NW.tg_send(("SUPERVISOR %s\n%s" % (subject, body))[:900])
    except Exception as e:
        print("telegram failed:", type(e).__name__)
    try:
        import bot as B
        B.MODE = "LIVE"
        B.Notifier()._send_now("[DeltaBot SUPERVISOR] " + subject, body)
    except Exception as e:
        print("email failed:", type(e).__name__)


def main(E=None, sender=send, show=False):
    E = E or Env()
    c = jl(CFG_F) or {"on": True, "mode": "report"}
    if not c.get("on", True):
        return []
    st = jl(ST_F, {})
    now = E.now(); hm = now.hour * 100 + now.minute
    night = tonight(now)
    if st.get("night") != night:
        st = dict(night=night, open={}, log=[], mm=0, legs_seen=st.get("legs_seen", []), sent_sum=False, sent_alive=False)
    P = run_checks(E, st)
    if show:
        print(json.dumps(P, indent=1)); return P
    out = []
    for k, txt in P.items():
        if k not in st["open"]:
            st["open"][k] = now.strftime("%H:%M")
            st["log"].append("%s %s: %s" % (now.strftime("%H:%M"), k, txt))
            sender("PROBLEM %s" % k.split("-")[0], "%s\n(report-only: nothing was done by the supervisor)" % txt)
            out.append(k)
    for k in list(st["open"]):
        if k not in P:
            st["log"].append("%s %s cleared" % (now.strftime("%H:%M"), k))
            sender("cleared %s" % k.split("-")[0], "%s (seen since %s) is cleared" % (k, st["open"].pop(k)))
    if 1745 <= hm <= 1755 and not st.get("sent_sum"):
        st["sent_sum"] = True
        lines = st["log"] or ["all 13 checks OK all night"]
        sender("night report %s" % night, "Supervisor (report-only) for the night of %s:\n%s" % (night, "\n".join(lines[-30:])))
    if 2345 <= hm <= 2355 and not st.get("sent_alive"):
        st["sent_alive"] = True
        sender("alive", "supervisor is running (report-only); %d problem(s) open now" % len(st["open"]))
    st["info"] = []
    js(ST_F, st)
    return out


if __name__ == "__main__":
    if "--test" in sys.argv:
        send("test", "supervisor test message (report-only)")
    else:
        try:
            main(show="--show" in sys.argv)
        except Exception as e:
            print(dt.datetime.now(IST).strftime("%Y-%m-%d %H:%M"), "supervisor failed:", type(e).__name__, str(e)[:200])
