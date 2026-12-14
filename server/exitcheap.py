"""9-Dec-2026 (Sudip) STAGE 32 - 'exit instead of protect' (rule 1).
A sold option has NO protection yet and the bot is about to retry buying it. If buying the sold option back costs no more than the
protection it would buy (buy-back ask <= ratio x protection ask, ratio 1.0), buy the sold option back instead:
  exit = E - B (fixed, no risk left);  protect = E - H at best, worse if BTC runs.  B <= H  ->  exit is better in every outcome.
Only legs with no protection at all; only on the protection RETRY (never at the sale); the leg is not sold again tonight.
Not done (Sudip, 9-Dec): no exit just because protection cannot be bought - BTC usually comes back.
SWITCH  state/night_exitcheap.json  {"on": true|false, "ratio": 1.0}   (installed on)

14-Dec-2026 (Sudip 17:23/17:35) STAGE 50 - SPEED-OR-APPROACH GATE: the exit above is allowed only when BTC is running at the
unprotected sold strike FAST (move toward it since that leg's sale >= "z" x its normal move, HV14 based, same score as the tail buy,
default 1.5) or is already NEAR it (within "near" of the strike, default 2 %). Otherwise the bot keeps retrying the protection.
Real-Delta backtest Mar-2024..Dec-2026 (live 49b): always-exit 4,135/yr 23 losing nights 349 %; gated 4,288/yr 13 losing 362 %, worst unchanged.
If the gate cannot be computed (no HV14 / no sale price) the old rule applies (exit allowed).
SWITCH  "gate": true|false, "z": 1.5, "near": 0.02   (DEF gate off = stage 32 as before; the stage 50 installer writes gate on)"""
import os, json, math, datetime as _dt, urllib.request

HOME = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
CFG_F = os.path.join(HOME, "state", "night_exitcheap.json")
DEF = dict(on=True, ratio=1.0, look=4, gate=False, z=1.5, near=0.02)


def cfg():
    v = dict(DEF)
    try:
        v.update(json.load(open(CFG_F)))
    except Exception:
        pass
    return v


def _sale_spot(self, leg):
    """BTC at this leg's sale: stored on the leg after the first look (public 1-minute candle; the night's first sale price as fallback)"""
    v = leg.get("spot0")
    if v:
        return float(v)
    try:
        t = int(_dt.datetime.fromisoformat(str(leg["t"])).timestamp())
        u = "https://api.india.delta.exchange/v2/history/candles?resolution=1m&symbol=BTCUSD&start=%d&end=%d" % (t - 180, t + 60)
        r = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "exitgate/1"}), timeout=10))["result"]
        r = sorted([c for c in r if c["time"] <= t], key=lambda c: c["time"])
        if r:
            leg["spot0"] = float(r[-1]["close"]); return leg["spot0"]
    except Exception:
        pass
    S = self.S
    if S.get("sale_spot") and S.get("sale_spot_n") == S.get("night"):
        return float(S["sale_spot"])
    return None


def gate(self, now, spot, leg, c, hv=None, s0=None):
    """(allowed?, reason) - stage 50: exit only on a FAST run at the strike or when BTC is NEAR it"""
    if not c.get("gate"):
        return True, "gate off"
    k = float(leg["strike"]); ce = leg["side"] == "CE"
    dist = (k / spot - 1.0) if ce else (1.0 - k / spot)
    if dist <= float(c.get("near", 0.02)):
        return True, "BTC %.0f is within %.1f %% of the sold strike %.0f" % (spot, max(dist, 0) * 100, k)
    if hv is None:
        hv = float((getattr(self, "_v7_ind", None) or {}).get("hv14") or 0)
    if s0 is None:
        s0 = _sale_spot(self, leg)
    if not hv or not s0:
        return True, "gate data missing - old rule"
    try:
        hrs = max((now - _dt.datetime.fromisoformat(str(leg["t"]))).total_seconds() / 3600.0, 0.25)
    except Exception:
        return True, "gate data missing - old rule"
    normal = hv / math.sqrt(252.0) / math.sqrt(24.0) * math.sqrt(hrs)
    mv = (spot / s0 - 1.0) if ce else (1.0 - spot / s0)
    z = mv / normal if normal > 0 else 0.0
    if z >= float(c.get("z", 1.5)):
        return True, "fast run: BTC moved %.1f x its normal move toward %.0f in %.1f h" % (z, k, hrs)
    return False, "BTC %.1f %% away and moving %.1f x normal - keep trying to protect" % (dist * 100, z)


def check(self, now, spot, todo):
    """returns (todo still to protect, changed?)"""
    c = cfg()
    if not c.get("on"):
        return todo, False
    w = float(self.cfg.get("wing") or 0)
    ratio = float(c.get("ratio", 1.0))
    keep, changed = [], False
    for s0 in todo:
        leg = next((l for l in self.S["legs"] if l["id"] == s0["id"]), None)
        if not leg or leg["closed"] or leg["dir"] != "S" or leg.get("kind") in ("ins", "wing") or w <= 0:
            keep.append(s0)
            continue
        if sum(l["qty"] for l in self.S["legs"] if l.get("kind") == "wing" and l.get("cover") == leg["id"] and not l.get("closed")) > 1e-9:
            keep.append(s0)                                       # partly protected: left to the normal retry
            continue
        try:
            B = float(self.cl.ticker(leg["sym"]).get("ask") or 0)
            H, hs = None, None
            for o in self._wing_cands(leg, spot, w)[:int(c.get("look", 4))]:
                a = float(self.cl.ticker(o["sym"]).get("ask") or 0)
                if a > 0:
                    H, hs = a, o["sym"]
                    break
        except Exception as e:
            self.log("exit-instead-of-protect: price check failed for %s (%s)" % (leg["sym"], e))
            keep.append(s0)
            continue
        if B <= 0 or H is None or B > ratio * H + 1e-9:
            keep.append(s0)
            continue
        ok, why = gate(self, now, spot, leg, c)
        if not ok:
            if leg.get("gate_told") != now.strftime("%Y-%m-%d"):
                leg["gate_told"] = now.strftime("%Y-%m-%d")
                self.log("stage 50: exit-instead-of-protect held back for %s: %s" % (leg["sym"], why))
            keep.append(s0)
            continue
        pnl = self._close(now, spot, leg, None, "CHEAPEXIT")
        if pnl is None:
            keep.append(s0)
            continue
        changed = True
        self.notify("%s EXIT INSTEAD OF PROTECT %s" % (self.lab, leg["sym"]),
                    "buying it back cost %.1f, the protection %s asked %.1f: exit is cheaper than protection and leaves no risk on this leg (%s)" % (B, hs, H, why))
        # a partly filled buy-back leaves the rest open; it is checked again on the next retry
    return keep, changed
