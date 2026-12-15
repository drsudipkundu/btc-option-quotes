"""Stage 52 patcher: nightlogic.make_picks -> fpick applies the ATM-share floor. Refuses unless the anchor is found once."""
import sys, os
D = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/deltabot")
p = os.path.join(D, "nightlogic.py"); s = open(p).read()
if "_S52" in s:
    print("ALREADY PATCHED"); sys.exit(3)
a = "        live = pick(key, allo, oko, tgt, put)\n        if not far:\n"
b = ("        live = pick(key, allo, oko, tgt, put)\n"
     "        try:                                   # 15-Dec-2026 stage 52: ATM-share step-in floor\n"
     "            import s52 as _S52\n"
     "            live = _S52.atm_floor(spot, oko, live, put)\n"
     "        except Exception:\n"
     "            pass\n"
     "        if not far:\n")
if s.count(a) != 1:
    print("REFUSED: anchor found %d times" % s.count(a)); sys.exit(2)
open(p, "w").write(s.replace(a, b)); print("S52 PATCH OK")
