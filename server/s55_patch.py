"""Stage 55 patcher (18-Dec-2026). Anchored edits; refuses (changes nothing) unless every anchor is found exactly once.
   nightv7.py   : second half independent of the first half; last try 02:40
   nightlive.py : night stays open (and the loop awake) while the second half is due; /exit and /killv7 end it
   usage: python s55_patch.py DIR"""
import sys, os
D = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/deltabot")
EDITS = {
    "nightv7.py": [
        ('import os, json, time, math, datetime as dt\n', 'import os, json, time, math, datetime as dt\nimport s55 as S55   # 18-Dec-2026 stage 55\n'),
        ('           shift=True, shift_pct=0.01, shift_scope="trend")\n',
         '           shift=True, shift_pct=0.01, shift_scope="trend", delink=False, last_hm=240)\n'),
        ('    if not self.open_legs():\n        return False\n    ind = getattr(self, "_v7_ind", None)\n',
         '    free = S55.on(cfg)                     # stage 55: the second half does not depend on the first half\n'
         '    if not self.open_legs() and not (free and S55.waiting(self, now, cfg)):\n        return False\n    ind = getattr(self, "_v7_ind", None)\n'),
        ('    if not any(l["dir"] == "S" and l["side"] == V["side"] and l.get("kind") not in ("ins", "wing") for l in self.open_legs()):\n',
         '    if not free and not any(l["dir"] == "S" and l["side"] == V["side"] and l.get("kind") not in ("ins", "wing") for l in self.open_legs()):\n'),
        ('    if time.time() < V.get("try_at", 0) or ind is None or ind.get("hv14") is None:\n        return False\n    side = V["side"]\n',
         '    if free:\n        why = S55.stop_reason(self, V, hm, cfg)\n        if why:\n            return kill(why)\n'
         '    if time.time() < V.get("try_at", 0) or ind is None or ind.get("hv14") is None:\n        return False\n    side = V["side"]\n'),
    ],
    "nightlive.py": [
        ('import nightv7 as NV7   # v7: split + shift entry (2-Dec-2026)\n',
         'import nightv7 as NV7   # v7: split + shift entry (2-Dec-2026)\nimport s55 as S55   # 18-Dec-2026 stage 55\n'),
        ('        if self.S["night"] and not self.open_legs() and self.S["legs"] and not self.S.get("finished"):\n',
         '        if self.S["night"] and not self.open_legs() and self.S["legs"] and not self.S.get("finished") and not S55.waiting(self, now, NV7.v7cfg()):\n'),
        ('        if (hm >= 2330 or hm < 600) and self.open_legs() and not stopped and not self.S.get("halt")',
         '        if not self.open_legs() and S55.waiting(self, now, NV7.v7cfg()):   # stage 55: all closed, second half still due\n'
         '            changed |= S55.flat_tick(self, now, spot, ch, ind, bool(stopped or self.S.get("halt")), self._topup)\n'
         '            if not self.open_legs():\n'
         '                self.save()\n'
         '                return changed\n'
         '        if (hm >= 2330 or hm < 600) and self.open_legs() and not stopped and not self.S.get("halt")'),
        ('    def squareoff(self, now, spot, ch):\n', '    def squareoff(self, now, spot, ch):\n        S55.stop(self, "stopped by you")         # stage 55\n'),
        ('                if n.open_legs():\n                    n.cfg = cfg()\n                    n.squareoff(',
         '                if n.open_legs() or S55.unfinished(n, NV7.v7cfg()):\n                    n.cfg = cfg()\n                    n.squareoff('),
        ('            if not (in_window or n.open_legs()):\n', '            if not (in_window or n.open_legs() or S55.unfinished(n, NV7.v7cfg())):\n'),
        ('                if ctl["state"] == "stopped" and n.open_legs():\n',
         '                if ctl["state"] == "stopped" and (n.open_legs() or S55.unfinished(n, NV7.v7cfg())):\n'),
    ],
}
src = {}
for f, eds in EDITS.items():
    s = open(os.path.join(D, f)).read()
    if "import s55 as" in s:
        print("ALREADY PATCHED", f); sys.exit(3)
    for a, b in eds:
        n = s.count(a)
        if n != 1:
            print("REFUSED: anchor found %d times in %s: %r" % (n, f, a[:80])); sys.exit(2)
        s = s.replace(a, b)
    src[f] = s
for f, s in src.items():
    open(os.path.join(D, f), "w").write(s); print("patched", f)
print("S55 PATCH OK")
