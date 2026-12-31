"""Stage 68 patcher (31-Dec-2026): nightlive.py calls s68.tick (trend leg at the touch, half size); wingmix.py gives the trend leg the MIX hedge distance.
   Anchored edits; writes nothing unless every anchor is found exactly once.   usage: python s68_patch.py DIR"""
import sys, os
D = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/deltabot")
E = {"nightlive.py": [
 ('                self.log("touch strangle failed: %s" % e)\n',
  '                self.log("touch strangle failed: %s" % e)\n'
  '        if (hm >= 2330 or hm < 1715) and self.open_legs() and ind and not stopped and not self.S.get("halt") and not now.timestamp() < self.S.get("brake_block_until", 0):\n'
  '            try:\n'
  '                import s68 as S68                  # stage 68: trend leg at the touch, half size\n'
  '                changed |= S68.tick(self, now, spot, ch, ind)\n'
  '            except Exception as e:\n'
  '                self.log("s68 failed: %s" % e)\n')],
 "wingmix.py": [
 ('    if leg.get("kind") not in ("main", "extra") or leg.get("dir", "S") != "S":\n',
  '    if leg.get("kind") not in ("main", "extra", "tleg") or leg.get("dir", "S") != "S":   # stage 68: the trend leg too\n')]}
out = {}
for fn, eds in E.items():
    f = os.path.join(D, fn); s = open(f).read()
    if "stage 68" in s:
        print("ALREADY PATCHED %s" % fn); sys.exit(3)
    for a, b in eds:
        n = s.count(a)
        if n != 1:
            print("REFUSED: %s anchor found %d times: %s" % (fn, n, a[:70])); sys.exit(2)
        s = s.replace(a, b)
    compile(s, f, "exec"); out[f] = s
for f, s in out.items():
    open(f, "w").write(s)
print("S68 PATCH OK")
