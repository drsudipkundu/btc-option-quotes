"""Night-sell AUTO SIZE CUT (11-Nov-2026, Sudip: "build automatic size cutting, active").
Runs by cron at 23:22 IST, a few minutes before the 23:30 sale. It NEVER places an order.
Rule: night base allowed = balance / safe balance per 0.01 BTC (Rs 30,000 floor since 14-Nov-2026, from sizecalc), rounded DOWN to 0.01,
      never above Sudip's own base (the "max base" = the base he armed by hand).
  - allowed < live base  -> lower the base at once (state/night_live_cfg.json) and restart nightlive (only when flat).
  - allowed < 0.01       -> pause tonight's sale (disarm); re-armed by this script when the balance is enough again.
  - balance is back      -> raise straight to the allowed base each night, up to the max base (23-Nov-2026).
  - anything unreadable  -> change nothing, Telegram note.   If the restart fails -> disarm (no sale tonight) + alert.
A base armed by hand (different from what this script last set) becomes the new max base.
  venv/bin/python autosize.py           run now (what cron runs)
  venv/bin/python autosize.py --show    only print what it would do, change nothing
  venv/bin/python autosize.py --off / --on    switch the auto cut off / on
"""
import os, sys, json, time, subprocess, datetime as dt

HOME = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
sys.path.insert(0, HOME)
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
CFG_F = os.path.join(HOME, "state", "night_live_cfg.json")
ST_F = os.path.join(HOME, "state", "autosize.json")
CSV_F = os.path.join(HOME, "logs", "autosize.csv")
STEP_UP, STEP_DAYS = 0.01, 7
import sizing_v7 as SZ   # v7 drawdown based sizing (2-Dec-2026)


def jload(p, d=None):
    try:
        return json.load(open(p))
    except Exception:
        return {} if d is None else d


def jsave(p, v):
    json.dump(v, open(p + ".tmp", "w"))
    os.replace(p + ".tmp", p)


def floor001(x):
    return int(max(0.0, x) / 0.01 + 1e-9) / 100.0


def limits_for(base):
    """guard limits that fit this base with the always-on hedge"""
    try:
        fm = str(jload(os.path.join(HOME, "state", "night_live_cfg.json")).get("flagmode", "off")).lower()
    except Exception:
        fm = "off"
    a, b = (6, 50) if fm in ("f", "h") else (3, 8)  # 13-Dec-2026 stage 47: full stack (smart strangles + tail)   # 5-Dec-2026 touch strangle: open 12 -> 32 x base, bought/night 24 x base
    return dict(max_order_btc=round(a * base, 3), max_open_btc=round(b * base, 3), max_bought_night_btc=round(26 * base, 3))


def sync_limits(base):
    p = os.path.join(HOME, "state", "limits.json")
    cur = jload(p)
    new = dict(cur); new.update(limits_for(base))
    if new != cur:
        jsave(p, new)
        return "size limits now %.2f per order / %.2f open" % (new["max_order_btc"], new["max_open_btc"])
    return ""


def _s48(spot):
    """13-Dec-2026 stage 48 (Sudip): account ceiling money per 0.01 BTC of base = margin of the full strategy
    (24 x base sold x 4.5 USD = 108 USD) + synthetic death-spiral drawdown (Rs 24,291 per 0.01 at BTC 60,500 = 285.8 USD),
    scaled with the BTC price. Editable in state/ceiling_s48.json."""
    c = dict(margin_usd=108.0, loss_usd_ref=285.8, ref_spot=60500.0)
    try:
        c.update(json.load(open(os.path.join(HOME, "state", "ceiling_s48.json"))))
    except Exception:
        pass
    return float(c["margin_usd"]) + float(c["loss_usd_ref"]) * float(spot) / float(c["ref_spot"])


def decide(balance_usd, safe_usd_per_001, live_base, armed, st, now_ts, dd_cap=None):
    """Pure decision. Returns dict(action, base, max_base, allowed, note). action: none | cut | pause | raise | resume"""
    st = dict(st)
    max_base = st.get("max_base")
    if max_base is None or (armed and abs(live_base - st.get("last_set", live_base)) > 1e-9):
        max_base = live_base                      # first run, or Sudip armed a new base by hand
    ceil_on = bool(st.get("ceiling")) and now_ts >= st.get("ceiling_from_ts", 0)
    if ceil_on:
        max_base = float(st["ceiling"])           # 16-Nov-2026: Sudip's ceiling; the balance decides the base up to it
    allowed = min(floor001(balance_usd / safe_usd_per_001 * 0.01), max_base)
    if dd_cap is not None:                        # v7: drawdown based sizing = a cap on top of the capital based base
        allowed = min(allowed, dd_cap)
    paused = bool(st.get("auto_paused")) and not armed   # armed again by hand = the pause is over
    last_change = st.get("last_change_ts", 0)
    out = dict(action="none", base=live_base, max_base=max_base, allowed=allowed)
    if not armed and not paused:
        out["note"] = "night sell is disarmed by hand - nothing to do"
        return out
    if paused:                                    # this script paused the sale earlier
        if allowed >= 0.01:
            out.update(action="resume", base=min(allowed, 0.01 if max_base >= 0.01 else max_base))
        return out
    if allowed < 0.01:
        out.update(action="pause", base=live_base)
    elif allowed < live_base - 1e-9:
        out.update(action="cut", base=allowed)
    elif ceil_on and allowed > live_base + 1e-9:
        out.update(action="raise", base=round(allowed, 2))
    elif allowed > live_base + 1e-9:   # 23-Nov-2026 (Sudip): raise straight to the allowed base, no weekly step
        out.update(action="raise", base=round(allowed, 2))
    return out


def read_all():
    from dotenv import load_dotenv
    load_dotenv(os.path.join(HOME, ".env"))
    import nightwatch as NW, sizecalc as SC
    pos, b0, spot = NW.read_account()                       # GET requests only
    wallet = NW.f(b0.get("balance"))
    open_pos = [p for p in pos if abs(NW.f(p.get("size"))) > 0]
    S = SC.settings()
    safe = S["safe_floor_inr"] / S["usd_inr"]
    safe_big = safe
    try:
        _sb = SC.safe_balance(spot, SC.tonight_ind(), S)
        safe = safe_big = _s48(spot)  # 13-Dec-2026 stage 48: new account ceiling (old v4 figure was _sb["safe"])
    except Exception as e:
        print("safe-balance calc failed, using the floor:", e)
    return wallet, spot, open_pos, safe, S["usd_inr"], NW.tg_send, safe_big


def restart_ok():
    r = subprocess.run("sudo -n systemctl restart nightlive && sleep 4 && systemctl is-active nightlive", shell=True,
                       capture_output=True, text=True)
    return r.returncode == 0 and r.stdout.strip().endswith("active")


LIM_F = os.path.join(HOME, "state", "limits.json")
CAP_F = os.path.join(HOME, "state", "night_cap30.json")


def capwrite(wallet, spot, base_eff, big, show):
    c = {"on": True, "pct": 0.30, "gap": 0.037}
    c.update(jload(CAP_F))
    lim = jload(LIM_F)
    dflt = round(24 * max(float(base_eff), float(big or 0)), 3)  # 13-Dec-2026 stage 47: 24 x base   # 5-Dec-2026: 6 -> 16 x base (touch strangle)
    if not c.get("on", True):
        if lim.get("cap30_set") and not show:
            lim.pop("max_sold_night_btc", None); lim.pop("cap30_set", None); jsave(LIM_F, lim)
        return "cap30 OFF (default night cap %.3f BTC)" % dflt
    if not (wallet and spot and wallet > 0 and spot > 0):
        return "cap30: balance or price unreadable, cap not changed"
    c30 = round(float(c["pct"]) * wallet / (float(c["gap"]) * spot) - 0.0005, 3)
    cap = max(0.01, dflt)  # 13-Dec-2026 stage 47 (Sudip "a"): 24 x base replaces the 30% rule; c30 shown only
    if not show:
        lim["max_sold_night_btc"] = cap; lim["cap30_set"] = True; jsave(LIM_F, lim)
    return "cap30: night sold-total limit %.3f BTC (24 x base; old 30%% rule would be %.3f; 24 x base = %.3f)" % (cap, c30, dflt)


def main():
    show = "--show" in sys.argv
    st = jload(ST_F)
    if "--mode" in sys.argv or "--basis" in sys.argv:
        c = SZ.load(); c.update({k: v for k, v in SZ.jload(SZ.SZ_F).items()})
        if "--mode" in sys.argv:
            m = sys.argv[sys.argv.index("--mode") + 1]
            if m not in ("capital", "drawdown"):
                print("REFUSED: --mode capital | drawdown"); return
            c["mode"] = m
        if "--basis" in sys.argv:
            b = sys.argv[sys.argv.index("--basis") + 1]
            if b not in ("open", "closed"):
                print("REFUSED: --basis open | closed"); return
            c["basis"] = b
        SZ.save(c); print("sizing:", c["mode"], "mode,", c["basis"], "-loss basis (takes effect at the next run of this script)"); return
    if "--off" in sys.argv or "--on" in sys.argv:
        st["on"] = "--on" in sys.argv
        jsave(ST_F, st); print("auto size cut is", "ON" if st["on"] else "OFF"); return
    if "--ceiling" in sys.argv:
        a = sys.argv[sys.argv.index("--ceiling") + 1:]
        c = float(a[0])
        if not (c == 0 or 0.01 <= c <= 0.50):
            print("REFUSED: ceiling must be 0 (off) or 0.01 to 0.50 BTC"); return
        if c == 0:
            st.pop("ceiling", None); st.pop("ceiling_from_ts", None)
        else:
            d = dt.datetime.strptime(a[1], "%Y-%m-%d").replace(tzinfo=IST) if len(a) > 1 else dt.datetime.now(IST)
            st.update(ceiling=c, ceiling_from_ts=d.timestamp())
        jsave(ST_F, st)
        print("ceiling:", ("%.2f BTC from %s" % (c, dt.datetime.fromtimestamp(st["ceiling_from_ts"], IST).strftime("%d-%b %H:%M"))) if c else "off (old rule)"); return
    if not st.get("on", True) and not show:
        print("auto size cut is OFF"); return
    now = time.time()
    stamp = dt.datetime.now(IST).strftime("%Y-%m-%d %H:%M")
    cfg = jload(CFG_F)
    live_base, armed = float(cfg.get("base", 0)), bool(cfg.get("armed"))
    try:
        wallet, spot, open_pos, safe, fx, tg, safe_big = read_all()
    except Exception as e:
        print(stamp, "could not read the account, nothing changed:", type(e).__name__, e)
        if not show:
            try:
                import nightwatch as NW
                NW.tg_send("AUTO SIZE: could not read the night account at %s. Nothing changed; tonight's base stays %.2f BTC." % (stamp, live_base))
            except Exception:
                pass
        return
    rs = lambda u: "Rs %s" % format(int(round(u * fx, -2)), ",")
    ddi = None
    try:
        ddi = SZ.info(spot, fx, now, commit=not show)
    except Exception as e:
        print('drawdown sizing failed, only the capital rule used:', type(e).__name__, e)
    D = decide(wallet, safe, live_base, armed, st, now, dd_cap=(ddi['base'] if ddi else None))
    if ddi:
        print(stamp, SZ.line(ddi, fx))
        try:
            import withdraw_alert as WA
            _w = WA.check(ddi, fx, show, stamp)
            if _w:
                print(stamp, 'withdraw alert:', _w)
        except Exception as e:
            print(stamp, 'withdraw alert failed:', type(e).__name__, e)
    try:
        be = D["base"] if D["action"] in ("cut", "raise", "resume") else live_base
        print(stamp, capwrite(wallet, spot, be, jload(CFG_F).get("base_big"), show))
    except Exception as e:
        print("cap30 failed, nothing changed:", type(e).__name__, e)
    if "--cap" in sys.argv:
        return
    big = max(0.0, min(floor001(wallet / safe_big * 0.01), D["max_base"]))
    if ddi:                                       # v7: the split replaces the top-up: night quantity = base, no separate big base
        big = min(big, ddi['base'])
    line = "balance %s, needs %s per 0.01 BTC -> allowed %.2f BTC (max base %.2f, live base %.2f, armed %s)" % (
        rs(wallet), rs(safe), D["allowed"], D["max_base"], live_base, armed)
    print(stamp, "action:", D["action"], "|", line, "|", D.get("note", ""))
    if show:
        return
    msg = None
    if D["action"] != "none" and open_pos:
        D["action"] = "none"
        msg = "AUTO SIZE: a position is still open at %s, so the size was NOT changed. %s" % (stamp, line)
    elif D["action"] in ("cut", "raise", "resume"):
        new = dict(cfg); new["base"] = D["base"]; new["armed"] = True
        jsave(CFG_F, new)
        if restart_ok():
            st.update(last_set=D["base"], last_change_ts=now, auto_paused=False)
            word = {"cut": "CUT", "raise": "RAISED", "resume": "RESUMED"}[D["action"]]
            msg = "AUTO SIZE %s: tonight's night base is %.2f BTC (was %.2f). %s" % (word, D["base"], live_base, line)
        else:
            new["armed"] = False; jsave(CFG_F, new)
            st.update(last_set=D["base"], last_change_ts=now, auto_paused=True)
            msg = "AUTO SIZE PROBLEM: the bot could not be restarted with the new base %.2f, so tonight's sale is SWITCHED OFF (safe). %s" % (D["base"], line)
    elif D["action"] == "pause":
        new = dict(cfg); new["armed"] = False
        jsave(CFG_F, new)                         # nightlive reads 'armed' every tick: no restart needed
        st.update(auto_paused=True, last_change_ts=now)
        msg = "AUTO SIZE PAUSE: balance is too small for even 0.01 BTC, so tonight's sale is SWITCHED OFF. %s" % line
    else:
        st.setdefault("last_set", live_base)
    if not open_pos:
        cf = jload(CFG_F); bb = round(max(big, float(cf.get("base", live_base))), 2)
        if abs(float(cf.get("base_big") or 0) - bb) > 1e-9:
            cf["base_big"] = bb; jsave(CFG_F, cf)
            msg = (msg + " | " if msg else "AUTO SIZE: ") + "big base (once every far option is bought) %.2f BTC, needs %s per 0.01" % (bb, rs(safe_big))
    if (st.get("ceiling") and now >= st.get("ceiling_from_ts", 0)) or ddi:
        try:
            _c = jload(CFG_F)
            lm = sync_limits(float(_c.get("base_big") or _c.get("base", live_base)))
            if lm:
                msg = (msg + " | " if msg else "AUTO SIZE: ") + lm
        except Exception as e:
            msg = (msg or "AUTO SIZE:") + " (size limits NOT updated: %s)" % e
    if ddi:
        msg = (msg + " | " if msg else "AUTO SIZE: ") + SZ.line(ddi, fx)
    st["max_base"] = D["max_base"]; st["ts"] = now; st.setdefault("on", True)
    jsave(ST_F, st)
    new_f = not os.path.exists(CSV_F)
    with open(CSV_F, "a") as f:
        if new_f:
            f.write("time_ist,balance_usd,safe_usd_per_001,allowed,max_base,base_before,action,base_after\n")
        f.write("%s,%.2f,%.1f,%.2f,%.2f,%.3f,%s,%.3f\n" % (stamp, wallet, safe, D["allowed"], D["max_base"], live_base, D["action"],
                                                          jload(CFG_F).get("base", live_base)))
    if msg:
        tg(msg)


if __name__ == "__main__":
    main()
