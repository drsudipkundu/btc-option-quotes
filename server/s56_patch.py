"""Stage 56 patcher (19-Dec-2026). Anchored edits; refuses (changes nothing) unless every anchor is found exactly once.
   usage: python s56_patch.py DIR"""
import sys, os
D = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/deltabot")
U = "S55.unfinished(n, NV7.v7cfg())"
EDITS = {
    "nightlive.py": [
        ('import s55 as S55   # 18-Dec-2026 stage 55\n', 'import s55 as S55   # 18-Dec-2026 stage 55\nimport s56 as S56   # 19-Dec-2026 stage 56\n'),
        ('not self.S.get("finished") and not S55.waiting(self, now, NV7.v7cfg()):\n',
         'not self.S.get("finished") and not S55.waiting(self, now, NV7.v7cfg()) and not S56.waiting(self, now):\n'),
        ('            changed |= self._entries(now, spot, ch, ind, today)\n',
         '            changed |= self._entries(now, spot, ch, ind, today)\n'
         '        elif ind and not stopped and not self.S.get("halt") and not now.timestamp() < self.S.get("brake_block_until", 0) and S56.late(self, now) and S56.waiting(self, now):\n'
         '            changed |= self._entries(now, spot, ch, ind, self.S["night"])     # stage 56: the put still waits for protection\n'),
        ('        plan = self.plan(ind)\n        if not plan:\n            try:\n                mv =', '        plan = S56.late_plan(self, now) or self.plan(ind)\n        if not plan:\n            try:\n                mv ='),
        ('            S["fired"].append(tag) # one attempt per night per set, filled or not\n',
         '            _pg = S56.block(self, now, spot, p, o)        # stage 56: no put without protection on offer\n'
         '            if _pg:\n                why[tag] = _pg\n                continue\n'
         '            S["fired"].append(tag) # one attempt per night per set, filled or not\n'),
        ('        S55.stop(self, "stopped by you")         # stage 55\n', '        S55.stop(self, "stopped by you")         # stage 55\n        S56.stop(self, "stopped by you")\n'),
        ('                if n.open_legs() or ' + U + ':\n', '                if n.open_legs() or ' + U + ' or S56.awake(n, now):\n'),
        ('            if not (in_window or n.open_legs() or ' + U + '):\n', '            if not (in_window or n.open_legs() or ' + U + ' or S56.awake(n, now)):\n'),
        ('(n.open_legs() or ' + U + '):\n                    n.squareoff', '(n.open_legs() or ' + U + ' or S56.awake(n, now)):\n                    n.squareoff'),
    ],
    "nightv7.py": [
        ('import s55 as S55   # 18-Dec-2026 stage 55\n', 'import s55 as S55   # 18-Dec-2026 stage 55\nimport s56 as S56   # 19-Dec-2026 stage 56\n'),
        ('        for p in self.plan(ind):\n            k = pk.get(', '        for p in self.plan(ind):\n            if S56.skip_shift(self, p):\n                continue\n            k = pk.get('),
        ('            o1, sn = shift_pick(ch, p["side"], oo, spot,', '            need = S56.shift_need(self, spot, p, need)\n            o1, sn = shift_pick(ch, p["side"], oo, spot,'),
        ('        S["v7_shift"] = D\n        self.save()\n', '        S["v7_shift"] = D\n        self.save()\n'
         '    if S56.waited(self, tag) and tag not in D["legs"]:      # stage 56: sold after a wait - its own shift decision\n'
         '        p = dict(S["pg"]["p"])\n'
         '        need = (lambda x: self.hedge_ok(x, spot)) if S.get("rich_night") == S.get("night") and float(S.get("rich_mult", 1.0)) > 1.0 else None\n'
         '        return shift_pick(ch, side, o, spot, float(cfg["shift_pct"]), S.get("full", []), NL.MIN_BID, S56.shift_need(self, spot, p, need))\n'),
        ('    if not why:\n        try:\n            guard.check_order(', '    if not why:\n        why = S56.part_why(self, spot, side, o, qty)      # stage 56\n    if not why:\n        try:\n            guard.check_order('),
    ],
}
src = {}
for f, eds in EDITS.items():
    s = open(os.path.join(D, f)).read()
    if "import s56 as" in s:
        print("ALREADY PATCHED", f); sys.exit(3)
    for a, b in eds:
        n = s.count(a)
        if n != 1:
            print("REFUSED: anchor found %d times in %s: %r" % (n, f, a[:90])); sys.exit(2)
        s = s.replace(a, b)
    src[f] = s
for f, s in src.items():
    open(os.path.join(D, f), "w").write(s); print("patched", f)
print("S56 PATCH OK")
