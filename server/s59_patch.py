"""Stage 59 patcher (23-Dec-2026): nighttail.py only. Anchored edits; refuses (changes nothing) unless every anchor is found exactly once.
   usage: python s59_patch.py DIR"""
import sys, os
D = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/deltabot")
f = os.path.join(D, "nighttail.py")
E = [
 ('    if not nt or not S.get("exp") or not ind or S.get("halt") or not self.cfg.get("armed"):\n        return False\n',
  '    import s59 as S59                      # 23-Dec-2026 stage 59: a halt does not stop the tail buy\n'
  '    if not nt or not S.get("exp") or not ind or S59.blocked(self) or not self.cfg.get("armed"):\n        return False\n'),
 ('    if side is None:\n        return False\n    T["done"] = True; T["side"] = side;',
  '    if side is None:\n        return False\n    _l59 = S59.legs_for(self, side, tonight)       # stage 59: in a halt, sizes checked against Delta\n'
  '    if _l59 is None or _l59 == S59.WAIT:\n        return False\n    _p59, tonight = net_premium(tonight), _l59\n    T["done"] = True; T["side"] = side;'),
 ('    prem = net_premium(tonight)\n', '    prem = min(_p59, net_premium(tonight))\n'),
 ('cost cap %.2f x premium %.2f USD %s" % (o["sym"], why, L, em, capx, prem, hnote)\n', 'cost cap %.2f x premium %.2f USD %s%s" % (o["sym"], why, L, em, capx, prem, hnote, S59.note(self))\n'),
]
s = open(f).read()
if "import s59 as" in s:
    print("ALREADY PATCHED"); sys.exit(3)
for a, b in E:
    n = s.count(a)
    if n != 1:
        print("REFUSED: anchor found %d times: %r" % (n, a[:100])); sys.exit(2)
    s = s.replace(a, b)
compile(s, f, "exec")
open(f, "w").write(s)
print("S59 PATCH OK")
