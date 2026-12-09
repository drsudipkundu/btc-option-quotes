#!/usr/bin/env python3
"""thinwatch.py (9-Dec-2026, Sudip) - THIN-LEG WATCH, information only. Reads the live bot's own state file
(state/night_nlive.json); never touches the account, never changes a setting, never trades.

For every sold option and the protection bought for it, works out
    kept % = (sale price - protection price) / gap between the two strikes
(the 7/8-Dec opposite put kept 0.17 of a 39.83 gap = 0.4 %). Each new pair is written to logs/thin_leg.csv and sent as one
Telegram line marked WATCH ONLY. The 7-year test (9-Dec) found no gate level that improves the whole scorecard; this collects
Delta's real numbers for the review (~23-Dec).
   python thinwatch.py         record new pairs (cron, every 5 minutes; quiet when nothing new)
   python thinwatch.py show    print the last 20 pairs"""
import os, sys, csv, json, time

HOME = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
STATE = os.path.join(HOME, "state", "night_nlive.json")
OUT = os.path.join(HOME, "logs", "thin_leg.csv")
KEYS = ["logged", "night", "sold_t", "set", "kind", "side", "sold_sym", "sale", "prot_sym", "prot_cost", "gap", "kept", "kept_pct", "qty", "key"]


def pairs(S):
    legs = {l["id"]: l for l in S.get("legs", [])}
    out = []
    for w in S.get("legs", []):
        if w.get("dir") != "B" or w.get("cover") is None:
            continue
        s = legs.get(w["cover"])
        if not s or s.get("dir") != "S":
            continue
        try:
            sale, cost = float(s["entry"]), float(w["entry"])
            gap = abs(float(w["strike"]) - float(s["strike"]))
        except Exception:
            continue
        if gap <= 0:
            continue
        kept = sale - cost
        out.append(dict(night=S.get("night", ""), sold_t=str(s.get("t", ""))[:16], set=s.get("set", ""), kind=s.get("kind", ""),
                        side=s.get("side", ""), sold_sym=s["sym"], sale=round(sale, 2), prot_sym=w["sym"], prot_cost=round(cost, 2),
                        gap=round(gap, 1), kept=round(kept, 2), kept_pct=round(100.0 * kept / gap, 2), qty=w.get("qty", ""),
                        key="%s|%s|%s" % (S.get("night", ""), s["id"], w["id"])))
    return out


def done_keys():
    try:
        with open(OUT) as f:
            return {r["key"] for r in csv.DictReader(f)}
    except FileNotFoundError:
        return set()


def record(sender=None):
    try:
        S = json.load(open(STATE))
    except Exception:
        return []
    seen = done_keys()
    new = [p for p in pairs(S) if p["key"] not in seen]
    if not new:
        return []
    first = not os.path.exists(OUT)
    stamp = time.strftime("%Y-%m-%d %H:%M")
    with open(OUT, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=KEYS)
        if first:
            w.writeheader()
        for p in new:
            w.writerow(dict(p, logged=stamp))
    txt = "THIN-LEG WATCH (information only, nothing changed): " + "; ".join(
        "%s %s sold %.1f, protection %s %.1f, kept %.1f of a %.0f gap = %.1f %%" % (
            p["set"], p["sold_sym"], p["sale"], p["prot_sym"], p["prot_cost"], p["kept"], p["gap"], p["kept_pct"]) for p in new)
    (sender or tg)(txt)
    return new


def tg(txt):
    try:
        import nightwatch as NW
        NW.tg_send(txt)
    except Exception as e:
        print("telegram failed:", type(e).__name__)


if __name__ == "__main__":
    try:
        if "show" in sys.argv:
            try:
                rows = list(csv.DictReader(open(OUT)))[-20:]
            except FileNotFoundError:
                rows = []
            for r in rows:
                print(r["night"], r["set"], r["sold_sym"], r["sale"], r["prot_sym"], r["prot_cost"], "kept %s %%" % r["kept_pct"])
        else:
            for p in record():
                print(time.strftime("%Y-%m-%d %H:%M"), "thinwatch", p["sold_sym"], "kept %.2f %%" % p["kept_pct"])
    except Exception as e:
        print(time.strftime("%Y-%m-%d %H:%M"), "thinwatch failed:", type(e).__name__, str(e)[:200])
