"""19-Dec-2026 report text fix (no trading code). reports.py only:
 1. _s54rm() stood BELOW the line that starts the program, so the cron reports lost the size calculation ("size_logic not available: NameError"). Moved above it.
 2. the 23:33 decision report also says why a leg was not sold when the other leg was sold.
 usage: python reportfix_patch.py DIR"""
import sys, os
p = os.path.join(sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/deltabot"), "reports.py"); s = open(p).read()
if "report fix 19-Dec" in s: print("ALREADY PATCHED"); sys.exit(3)
fn = "\n\ndef _s54rm():\n    try:\n        import s54\n        return s54.report_mult()\n    except Exception:\n        return 3\n"
mn = 'if __name__ == "__main__":\n    main()\n'
de = "    L.append(part(position_block, S))\n    L.append(part(decision_logic, S))\n    L.append(part(settings_text))\n"
for x in (fn, mn, de):
    if s.count(x) != 1: print("REFUSED: anchor found %d times: %r" % (s.count(x), x[:50])); sys.exit(2)
s = s.replace(fn, "").replace(mn, "# report fix 19-Dec-2026: must stand above the start line" + fn.replace("\n\ndef", "\ndef", 1) + "\n\n" + mn)
s = s.replace(de, de.replace("    L.append(part(settings_text))\n",
    "    ns = S.get(\"nosale\") or {}                  # report fix 19-Dec-2026\n    if ns:\n        L.append(\"NOT SOLD: \" + \"; \".join(str(v) for v in ns.values()))\n    L.append(part(settings_text))\n"))
open(p, "w").write(s); print("REPORT FIX PATCH OK")
