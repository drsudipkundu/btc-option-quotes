"""Stage 61 patcher (26-Dec-2026): nightlive.py only. Anchored edit; refuses (changes nothing) unless the anchor is found exactly once.
   usage: python s61_patch.py DIR"""
import sys, os
D = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/deltabot")
f = os.path.join(D, "nightlive.py")
E = [
 ('            changed |= self._wing_retry(now, spot)\n',
  '            changed |= self._wing_retry(now, spot)\n'
  '            try:\n'
  '                import s61 as S61                  # 26-Dec-2026 stage 61: extra protection when it is cheap\n'
  '                changed |= S61.tick(self, now, spot)\n'
  '            except Exception as e:\n'
  '                self.log("s61 failed: %s" % e)\n'),
]
s = open(f).read()
if "import s61 as" in s:
    print("ALREADY PATCHED"); sys.exit(3)
if "import s60 as" not in s:
    print("REFUSED: stage 60 is not installed"); sys.exit(2)
for a, b in E:
    n = s.count(a)
    if n != 1:
        print("REFUSED: anchor found %d times: %r" % (n, a[:100])); sys.exit(2)
    s = s.replace(a, b)
compile(s, f, "exec")
open(f, "w").write(s)
print("S61 PATCH OK")
