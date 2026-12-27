"""Stage 63 patcher (27-Dec-2026): nightlive.py only. Anchored edits; refuses (changes nothing) unless every anchor is found exactly once.
   usage: python s63_patch.py DIR"""
import sys, os
D = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/deltabot")
f = os.path.join(D, "nightlive.py")
E = [
 ('            changed |= self._juice_exit(now, spot)\n',
  '            changed |= self._juice_exit(now, spot)\n'
  '            try:\n'
  '                import s63 as S63                  # 27-Dec-2026 stage 63: get out when BTC is beyond a sold strike\n'
  '                changed |= S63.tick(self, now, spot, C, lambda: (S55.stop(self, "get-out exit"), S56.stop(self, "get-out exit")))\n'
  '            except Exception as e:\n'
  '                self.log("s63 failed: %s" % e)\n'),
 ('(1.1 if why in ("JUICE", "CAUTION") else', '(1.1 if why in ("JUICE", "CAUTION", "GETOUT") else'),
]
s = open(f).read()
if "import s63 as" in s:
    print("ALREADY PATCHED"); sys.exit(3)
if "import s61 as" not in s:
    print("REFUSED: stage 61 is not installed"); sys.exit(2)
for a, b in E:
    n = s.count(a)
    if n != 1:
        print("REFUSED: anchor found %d times: %r" % (n, a[:100])); sys.exit(2)
    s = s.replace(a, b)
compile(s, f, "exec")
open(f, "w").write(s)
print("S63 PATCH OK")
