"""Stage 51 patcher (15-Dec-2026). Anchored edits; refuses (changes nothing) unless every anchor is found exactly once.
   nightlive.py, nightv7.py : make_picks gets the stage-51 distance volatility (lower of HV14 and market IV; switch night_ivmin.json)
   nighttail.py             : tail cost cap from the heat gauge (switch "heat" in night_tail.json)
   usage: python s51_patch.py DIR   (DIR = ~/deltabot)"""
import sys, os

D = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/deltabot")
CALL_OLD = 'NL.make_picks(spot, ind["hv14"], ch, S.get("full", []), far=True)'
CALL_NEW = 'NL.make_picks(spot, S51.ivmin(spot, ind, ch), ch, S.get("full", []), far=True); S["ivmin"] = dict(S51.LAST)'
EDITS = {
    "nightlive.py": [("import nightlogic as NL\n", "import nightlogic as NL\nimport s51 as S51   # 15-Dec-2026 stage 51\n"),
                     (CALL_OLD, CALL_NEW)],
    "nightv7.py": [("import os, json, time, math, datetime as dt\n", "import os, json, time, math, datetime as dt\nimport s51 as S51   # 15-Dec-2026 stage 51\n"),
                   (CALL_OLD, CALL_NEW)],
    "nighttail.py": [
        ('    qcap = float(cfg["cap"]) * max(prem, 0.0) / ask\n',
         '    try:                                   # 15-Dec-2026 stage 51: cost cap from the heat gauge\n'
         '        import s51 as _S51\n'
         '        capx, hnote = _S51.heat_cap(now, hv, cfg)\n'
         '    except Exception as e:\n'
         '        capx, hnote = float(cfg["cap"]), "heat gauge error %s" % e\n'
         '    T["cap_used"] = capx; T["heat_note"] = hnote\n'
         '    qcap = capx * max(prem, 0.0) / ask\n'),
        ('cost cap %.1f x premium %.2f USD" % (o["sym"], why, L, em, float(cfg["cap"]), prem)',
         'cost cap %.2f x premium %.2f USD %s" % (o["sym"], why, L, em, capx, prem, hnote)'),
    ],
}
src = {}
for f, eds in EDITS.items():
    p = os.path.join(D, f)
    s = open(p).read()
    if "import s51 as" in s:
        print("ALREADY PATCHED", f); sys.exit(3)
    for a, b in eds:
        n = s.count(a)
        if n != 1:
            print("REFUSED: anchor found %d times in %s: %r" % (n, f, a[:60])); sys.exit(2)
        s = s.replace(a, b)
    src[f] = s
for f, s in src.items():
    open(os.path.join(D, f), "w").write(s)
    print("patched", f)
print("S51 PATCH OK")
