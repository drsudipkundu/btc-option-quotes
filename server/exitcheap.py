"""9-Dec-2026 (Sudip) STAGE 32 - 'exit instead of protect' (rule 1).
A sold option has NO protection yet and the bot is about to retry buying it. If buying the sold option back costs no more than the
protection it would buy (buy-back ask <= ratio x protection ask, ratio 1.0), buy the sold option back instead:
  exit = E - B (fixed, no risk left);  protect = E - H at best, worse if BTC runs.  B <= H  ->  exit is better in every outcome.
Only legs with no protection at all; only on the protection RETRY (never at the sale); the leg is not sold again tonight.
Not done (Sudip, 9-Dec): no exit just because protection cannot be bought - BTC usually comes back.
SWITCH  state/night_exitcheap.json  {"on": true|false, "ratio": 1.0}   (installed on)"""
import os, json

HOME = os.environ.get("BOT_HOME", os.path.expanduser("~/deltabot"))
CFG_F = os.path.join(HOME, "state", "night_exitcheap.json")
DEF = dict(on=True, ratio=1.0, look=4)


def cfg():
    v = dict(DEF)
    try:
        v.update(json.load(open(CFG_F)))
    except Exception:
        pass
    return v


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
        pnl = self._close(now, spot, leg, None, "CHEAPEXIT")
        if pnl is None:
            keep.append(s0)
            continue
        changed = True
        self.notify("%s EXIT INSTEAD OF PROTECT %s" % (self.lab, leg["sym"]),
                    "buying it back cost %.1f, the protection %s asked %.1f: exit is cheaper than protection and leaves no risk on this leg" % (B, hs, H))
        # a partly filled buy-back leaves the rest open; it is checked again on the next retry
    return keep, changed
