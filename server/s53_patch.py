"""Stage 53 patcher (17-Dec-2026). Anchored edits; refuses (changes nothing) unless every anchor is found exactly once.
   nightlive.py : pmin - no flag boost / no extra boost sale when the sold option bids below pmin
   nighttail.py : calm-night tail cap (needs stage 51's heat cap already in place)
   usage: python s53_patch.py DIR"""
import sys, os
D = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/deltabot")
EDITS = {
    "nightlive.py": [
        ('            try:                                          # 7-Dec-2026 edge gauge size-up (Deribit + Delta)',
         '            try:                                          # 17-Dec-2026 stage 53: thin premium -> no flag boost\n'
         '                import s53 as _S53\n'
         '                rq, rnote = _S53.flag_cap(self, tag, o, p["qty"], rq, rnote)\n'
         '            except Exception as e:\n'
         '                self.log("stage 53 pmin failed, size unchanged: %s" % e)\n'
         '            try:                                          # 7-Dec-2026 edge gauge size-up (Deribit + Delta)'),
        ('                o = find(ch, m["side"], m["strike"])\n                planned = (S.get("plan") or {}).get("trend", m["qty"])\n',
         '                o = find(ch, m["side"], m["strike"])\n'
         '                try:                               # 17-Dec-2026 stage 53: no extra boost sale on a thin premium\n'
         '                    import s53 as _S53\n'
         '                    if not _S53.boost_ok(o):\n'
         '                        o = None\n'
         '                except Exception:\n'
         '                    pass\n'
         '                planned = (S.get("plan") or {}).get("trend", m["qty"])\n'),
    ],
    "nighttail.py": [
        ('    T["cap_used"] = capx; T["heat_note"] = hnote\n',
         '    try:                                   # 17-Dec-2026 stage 53: bigger tail cap on a calm night\n'
         '        import s53 as _S53\n'
         '        capx, hnote = _S53.calm_cap(capx, hv, cfg, hnote)\n'
         '    except Exception:\n'
         '        pass\n'
         '    T["cap_used"] = capx; T["heat_note"] = hnote\n'),
    ],
}
src = {}
for f, eds in EDITS.items():
    s = open(os.path.join(D, f)).read()
    if "import s53 as" in s:
        print("ALREADY PATCHED", f); sys.exit(3)
    for a, b in eds:
        n = s.count(a)
        if n != 1:
            print("REFUSED: anchor found %d times in %s: %r" % (n, f, a[:70])); sys.exit(2)
        s = s.replace(a, b)
    src[f] = s
for f, s in src.items():
    open(os.path.join(D, f), "w").write(s); print("patched", f)
print("S53 PATCH OK")
