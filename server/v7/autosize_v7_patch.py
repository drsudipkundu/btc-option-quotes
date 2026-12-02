"""v7 patch for autosize.py (2-Dec-2026): drawdown based sizing switch. Usage: python autosize_v7_patch.py PATH_TO_autosize.py
Run AFTER copying the old file to autosize_capital.py (the named 'capital based auto sizing' copy)."""
import sys, hashlib, py_compile, os
p = sys.argv[1]
s = open(p).read()
md5 = hashlib.md5(s.encode()).hexdigest()
if "import sizing_v7 as SZ" in s:
    print("already patched"); sys.exit(0)
if not md5.startswith("bae2fc93"):
    print("REFUSED: autosize.py is not the expected file (md5 %s)" % md5); sys.exit(1)
EDITS = [
 # 1 import
 ("STEP_UP, STEP_DAYS = 0.01, 7\n", "STEP_UP, STEP_DAYS = 0.01, 7\nimport sizing_v7 as SZ   # v7 drawdown based sizing (2-Dec-2026)\n"),
 # 2 decide(): extra cap from the drawdown base
 ("def decide(balance_usd, safe_usd_per_001, live_base, armed, st, now_ts):",
  "def decide(balance_usd, safe_usd_per_001, live_base, armed, st, now_ts, dd_cap=None):"),
 ("    allowed = min(floor001(balance_usd / safe_usd_per_001 * 0.01), max_base)\n",
  "    allowed = min(floor001(balance_usd / safe_usd_per_001 * 0.01), max_base)\n    if dd_cap is not None:                        # v7: drawdown based sizing = a cap on top of the capital based base\n        allowed = min(allowed, dd_cap)\n"),
 # 3 switches on the command line
 ('    if "--off" in sys.argv or "--on" in sys.argv:\n',
  '    if "--mode" in sys.argv or "--basis" in sys.argv:\n'
  '        c = SZ.load(); c.update({k: v for k, v in SZ.jload(SZ.SZ_F).items()})\n'
  '        if "--mode" in sys.argv:\n'
  '            m = sys.argv[sys.argv.index("--mode") + 1]\n'
  '            if m not in ("capital", "drawdown"):\n'
  '                print("REFUSED: --mode capital | drawdown"); return\n'
  '            c["mode"] = m\n'
  '        if "--basis" in sys.argv:\n'
  '            b = sys.argv[sys.argv.index("--basis") + 1]\n'
  '            if b not in ("open", "closed"):\n'
  '                print("REFUSED: --basis open | closed"); return\n'
  '            c["basis"] = b\n'
  '        SZ.save(c); print("sizing:", c["mode"], "mode,", c["basis"], "-loss basis (takes effect at the next run of this script)"); return\n'
  '    if "--off" in sys.argv or "--on" in sys.argv:\n'),
 # 4 compute the drawdown cap and pass it to decide()
 ("    D = decide(wallet, safe, live_base, armed, st, now)\n",
  "    ddi = None\n    try:\n        ddi = SZ.info(spot, fx, now, commit=not show)\n    except Exception as e:\n        print('drawdown sizing failed, only the capital rule used:', type(e).__name__, e)\n"
  "    D = decide(wallet, safe, live_base, armed, st, now, dd_cap=(ddi['base'] if ddi else None))\n"
  "    if ddi:\n        print(stamp, SZ.line(ddi, fx))\n"),
 # 5 big base = base in drawdown mode
 ("    big = max(0.0, min(floor001(wallet / safe_big * 0.01), D[\"max_base\"]))\n",
  "    big = max(0.0, min(floor001(wallet / safe_big * 0.01), D[\"max_base\"]))\n    if ddi:                                       # v7: the split replaces the top-up: night quantity = base, no separate big base\n        big = min(big, ddi['base'])\n"),
 # 6 limits follow the base always in drawdown mode
 ('    if st.get("ceiling") and now >= st.get("ceiling_from_ts", 0):\n',
  '    if (st.get("ceiling") and now >= st.get("ceiling_from_ts", 0)) or ddi:\n'),
 # 7 telegram line each night
 ("    st[\"max_base\"] = D[\"max_base\"]; st[\"ts\"] = now; st.setdefault(\"on\", True)\n",
  "    if ddi:\n        msg = (msg + \" | \" if msg else \"AUTO SIZE: \") + SZ.line(ddi, fx)\n    st[\"max_base\"] = D[\"max_base\"]; st[\"ts\"] = now; st.setdefault(\"on\", True)\n"),
]
for a, b in EDITS:
    if s.count(a) != 1:
        print("REFUSED: anchor not found exactly once:", a[:70].strip()); sys.exit(1)
    s = s.replace(a, b)
open(p + ".tmp", "w").write(s)
py_compile.compile(p + ".tmp", doraise=True)
os.replace(p + ".tmp", p)
print("patched OK, new md5", hashlib.md5(s.encode()).hexdigest())
