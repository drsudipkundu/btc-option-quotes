"""v7 patch for nightlive.py (2-Dec-2026). Usage: python v7_patch.py PATH_TO_nightlive.py  (writes PATH.tmp, checks, replaces; keeps no backup - make one first).
Refuses unless the file is the expected one (md5 of the 2-Dec 07:12 server file)."""
import sys, hashlib, py_compile, os
p = sys.argv[1]
s = open(p).read()
md5 = hashlib.md5(s.encode()).hexdigest()
if md5.startswith("0c810988"):
    pass
elif "import nightv7 as NV7" in s:
    print("already patched"); sys.exit(0)
else:
    print("REFUSED: nightlive.py is not the expected file (md5 %s)" % md5); sys.exit(1)
EDITS = [
 ("import nightlogic as NL\n",
  "import nightlogic as NL\nimport nightv7 as NV7   # v7: split + shift entry (2-Dec-2026)\n"),
 ("    def step(self, now, spot, ch, ind, stopped=False):\n        self.cfg = cfg()\n        self.ch = ch\n",
  "    def step(self, now, spot, ch, ind, stopped=False):\n        self.cfg = cfg()\n        self.ch = ch\n        self._v7_ind = ind\n"),
 ('        """24-Nov-2026 side by side: each side gets its extra once ITS far options are bought within 1 hour (see topupside_patch)"""\n',
  '        """24-Nov-2026 side by side: each side gets its extra once ITS far options are bought within 1 hour (see topupside_patch)"""\n'
  '        if NV7.v7cfg().get("on"):                 # v7: the split replaces the top-up\n            return NV7.v7_tick(self, now, spot, ch)\n'),
 ('            self._open(now, spot, tag, p["kind"], p["side"], o, round(rq, 3), "S", rnote)\n',
  '            NV7.first_sale(self, now, spot, ch, ind, p, o, rq, rnote)\n'),
]
for a, b in EDITS:
    if s.count(a) != 1:
        print("REFUSED: anchor not found exactly once:", a[:60].strip()); sys.exit(1)
    s = s.replace(a, b)
open(p + ".tmp", "w").write(s)
py_compile.compile(p + ".tmp", doraise=True)
os.replace(p + ".tmp", p)
print("patched OK, new md5", hashlib.md5(s.encode()).hexdigest())
