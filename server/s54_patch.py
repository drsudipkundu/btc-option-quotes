"""Stage 54 patcher. nightlogic.plan: the x3 moved-night trend leg reads s54.mult() (refuses unless the anchor is found once).
reports.py / reports_behmon.py: the 'x 3' text follows the switch (optional; skipped if their anchors are not found)."""
import sys, os
D = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/deltabot")
p = os.path.join(D, "nightlogic.py"); s = open(p).read()
if "_S54" in s:
    print("ALREADY PATCHED"); sys.exit(3)
a = '            q = base * (2 if moved else 1) if v == "v4a" else base * (3 if moved else 1)\n'
b = ('            try:                                   # 18-Dec-2026 stage 54: moved-night multiplier (live only)\n'
     '                import s54 as _S54\n'
     '                _mm = _S54.mult()\n'
     '            except Exception:\n'
     '                _mm = 3\n'
     '            q = base * (2 if moved else 1) if v == "v4a" else base * (_mm if moved else 1)\n')
if s.count(a) != 1:
    print("REFUSED: nightlogic anchor found %d times" % s.count(a)); sys.exit(2)
open(p, "w").write(s.replace(a, b)); print("S54 nightlogic PATCH OK")
for r in ("reports.py", "reports_behmon.py"):
    q = os.path.join(D, r)
    if not os.path.exists(q):
        continue
    t = open(q).read()
    if "_s54rm" in t:
        continue
    n = t.count("3 if moved else 1")
    if n == 0:
        print("note: %s has no 'x 3' text, left as it is" % r); continue
    t = t.replace("3 if moved else 1", "_s54rm() if moved else 1")
    t += ("\n\ndef _s54rm():\n    try:\n        import s54\n        return s54.report_mult()\n"
          "    except Exception:\n        return 3\n")
    open(q, "w").write(t); print("S54 %s text PATCH OK (%d places)" % (r, n))
