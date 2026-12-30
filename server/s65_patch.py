"""Stage 65 patcher (30-Dec-2026): nightlive.py only. One anchored edit; refuses (changes nothing) unless the anchor is found exactly once.
   usage: python s65_patch.py DIR"""
import sys, os
D = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/deltabot")
f = os.path.join(D, "nightlive.py")
A = '    def _close_all(self, now, spot, ch, why, done_note):\n'
B = A + (
    '        _x = self.S.get("exp") or 0\n'
    '        if _x and self.open_legs() and now.timestamp() >= _x:     # 30-Dec-2026 stage 65: the options have expired, there is nothing to order\n'
    '            if now.timestamp() > _x + 600:                        # Delta has cash-settled them: finish the night, also when sales are stopped\n'
    '                self._settle(now, spot)\n'
    '                return True\n'
    '            return False                                          # wait quietly for the settlement\n')
s = open(f).read()
if "stage 65" in s:
    print("ALREADY PATCHED"); sys.exit(3)
n = s.count(A)
if n != 1:
    print("REFUSED: anchor found %d times" % n); sys.exit(2)
s = s.replace(A, B)
compile(s, f, "exec")
open(f, "w").write(s)
print("S65 PATCH OK")
