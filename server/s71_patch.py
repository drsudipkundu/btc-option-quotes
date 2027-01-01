"""Stage 71 patcher (1-Jan-2027, Sudip 14:16 "Logic clear. Built it"): the stop order on Delta is placed AT ONCE after every sale, before the
hedge is bought, and taken off (or made smaller) at once when the hedge is there. Until now it was placed at the bot's next one-minute look.
 - nightlive.py: _open() calls estop_live.tick(force) right after a sale is booked and again right after its hedge buy.
 - estop_live.py: tick(force=True) skips the one-minute wait; a smart-strangle / third-leg / trend-leg option that is sold beyond an already
   touched strike gets its stop at ITS OWN strike + 0.5 % (the side's nearest strike would fire it at once).
Anchored edits; writes nothing unless every anchor is found exactly once.   usage: python s71_patch.py DIR"""
import sys, os
D = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/deltabot")
E = {"nightlive.py": [
 ('            if kind != "ins":\n                self._buy_wings(now, spot, new_legs)\n        self.save()\n        self.check_books("after %s" % ("sale" if direction == "S" else "insurance"))\n',
  '            if kind != "ins":\n'
  '                self._estop_now(now, spot, "after the sale")          # stage 71: stop on Delta at once, before the hedge is bought\n'
  '                self._buy_wings(now, spot, new_legs)\n'
  '                self._estop_now(now, spot, "after the hedge")         # stage 71: hedge there -> stop taken off / made smaller at once\n'
  '        self.save()\n        self.check_books("after %s" % ("sale" if direction == "S" else "insurance"))\n'),
 ('    def _close(self, now, spot, leg, o, why):\n',
  '    def _estop_now(self, now, spot, when):\n'
  '        """stage 71: bring the exchange stops on Delta up to date now (never stops a sale or a hedge buy)"""\n'
  '        try:\n'
  '            import estop_live as ES\n'
  '            ES.tick(self, now, spot, force=True)\n'
  '        except Exception as e:\n'
  '            self.log("estop %s failed: %s" % (when, e))\n'
  '\n'
  '    def _close(self, now, spot, leg, o, why):\n')],
 "estop_live.py": [
 ('def tick(self, now, spot):\n    """keep exactly the wanted stops resting on Delta (checked every `every_s` seconds)"""\n',
  'def tick(self, now, spot, force=False):\n    """keep exactly the wanted stops resting on Delta (checked every `every_s` seconds; force = now, stage 71: right after a sale / a hedge buy)"""\n'),
 ('    if ts - float(e.get("t") or 0) < float(cf["every_s"]):\n        return False\n    e["t"] = ts\n',
  '    if not force and ts - float(e.get("t") or 0) < float(cf["every_s"]):\n        return False\n    e["t"] = ts\n'),
 ('            intr = max(0.0, trig - l["strike"]) if side == "CE" else max(0.0, l["strike"] - trig)\n            tv = 0.4 * trig * iv * math.sqrt(hrs / 8760.0)\n',
  '            tg = trig\n'
  '            if l.get("kind") in OWN:                        # stage 71: sold beyond an already touched strike -> its own strike + 0.5 %\n'
  '                tg = min(trig, l["strike"] * (1 - b)) if side == "PE" else max(trig, l["strike"] * (1 + b))\n'
  '            intr = max(0.0, tg - l["strike"]) if side == "CE" else max(0.0, l["strike"] - tg)\n            tv = 0.4 * tg * iv * math.sqrt(hrs / 8760.0)\n'),
 ('            d = out.setdefault(l["sym"], dict(n=0, trig=trig, limit=0.0, side=side))\n',
  '            d = out.setdefault(l["sym"], dict(n=0, trig=tg, limit=0.0, side=side))\n'),
 ('TAG = "nstop-"\n', 'TAG = "nstop-"\nOWN = ("touch", "l3", "tleg")      # stage 71\n')]}
out = {}
for fn, eds in E.items():
    f = os.path.join(D, fn); s = open(f).read()
    if "stage 71" in s:
        print("ALREADY PATCHED %s" % fn); sys.exit(3)
    for a, b in eds:
        if s.count(a) != 1:
            print("ANCHOR NOT FOUND in %s: %r" % (fn, a[:70])); sys.exit(2)
        s = s.replace(a, b)
    out[f] = s
for f, s in out.items():
    open(f + ".tmp", "w").write(s); os.replace(f + ".tmp", f)
print("PATCHED", ", ".join(os.path.basename(f) for f in out))
