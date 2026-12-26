"""Stage 60 patcher (26-Dec-2026): nightlive.py only. Anchored edit; refuses (changes nothing) unless the anchor is found exactly once.
   usage: python s60_patch.py DIR"""
import sys, os
D = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/deltabot")
f = os.path.join(D, "nightlive.py")
E = [
 ('            l["rel_try"] = time.time()\n            try:\n                if self._close(now, spot, l, None, "HEDGE") is not None:\n',
  '            l["rel_try"] = time.time()\n'
  '            try:\n'
  '                import s60 as S60                  # 26-Dec-2026 stage 60: a leftover far option worth almost nothing is kept\n'
  '                if S60.keep(self, l):\n'
  '                    continue\n'
  '            except Exception as e:\n'
  '                self.log("s60 failed: %s" % e)\n'
  '            try:\n                if self._close(now, spot, l, None, "HEDGE") is not None:\n'),
]
s = open(f).read()
if "import s60 as" in s:
    print("ALREADY PATCHED"); sys.exit(3)
for a, b in E:
    n = s.count(a)
    if n != 1:
        print("REFUSED: anchor found %d times: %r" % (n, a[:100])); sys.exit(2)
    s = s.replace(a, b)
compile(s, f, "exec")
open(f, "w").write(s)
print("S60 PATCH OK")
