"""Flag measurement fix (2-Dec-2026, Sudip: "always measure the flags on the old reference strike, whatever strike is actually sold").
Since the far strike (1-Dec) the live bot measured the premium / volatility flags on the FAR strike it sells, but ranked them against a year of
values from the nearer (old live-distance) strike. Now: measured on the reference strike = the old live-distance pick (picks['far'][key]['live']);
the hedge-exists test for the size-up still looks at the strike actually sold. Paper copies are unchanged (they pass no reference).
Usage: python flagref_patch.py <folder with nightlive.py and nightlogic.py>   (md5-guarded, idempotent)"""
import sys, os, hashlib, py_compile
d = sys.argv[1]
def patch(fn, md5s, edits, mark):
    p = os.path.join(d, fn); s = open(p).read()
    if mark in s:
        print(fn, "already patched"); return
    h = hashlib.md5(s.encode()).hexdigest()
    if not h.startswith(md5s):
        print("REFUSED: %s is not the expected file (md5 %s)" % (fn, h)); sys.exit(1)
    for a, b in edits:
        if s.count(a) != 1:
            print("REFUSED: anchor not found exactly once in %s: %s" % (fn, a[:60].strip())); sys.exit(1)
        s = s.replace(a, b)
    open(p + ".tmp", "w").write(s); py_compile.compile(p + ".tmp", doraise=True); os.replace(p + ".tmp", p)
    print(fn, "patched OK, new md5", hashlib.md5(s.encode()).hexdigest())
patch("nightlogic.py", "34a21646", [
 ("    def _rich_qty(self, now, spot, tag, o, qty, ind=None):\n",
  "    def _rich_qty(self, now, spot, tag, o, qty, ind=None, ref=None):\n"),
 ("        today = self.S[\"night\"]\n        prem = o[\"bid\"] / spot * 100.0\n        thr, n = self._hist_line(\"prem_hist.csv\", today, prem, RICH_PCT, o[\"sym\"])\n",
  "        today = self.S[\"night\"]\n        m_ = ref if (ref and ref.get(\"bid\", 0) > 0) else o          # flagref: the option the flags are MEASURED on\n"
  "        prem = m_[\"bid\"] / spot * 100.0\n        thr, n = self._hist_line(\"prem_hist.csv\", today, prem, RICH_PCT, m_[\"sym\"])\n"),
 ("            iv = float(o.get(\"iv\") or 0)\n", "            iv = float(m_.get(\"iv\") or 0)\n"),
 ("                tv, nv = self._hist_line(\"iv_hist.csv\", today, iv, FLAG_IV_PCT, o[\"sym\"])\n",
  "                tv, nv = self._hist_line(\"iv_hist.csv\", today, iv, FLAG_IV_PCT, m_[\"sym\"])\n"),
 ("                \"%.1f\" % r if r is not None else \"n/a\", \"ON\" if R else \"off\")\n",
  "                \"%.1f\" % r if r is not None else \"n/a\", \"ON\" if R else \"off\")\n"
  "            if m_ is not o:\n                note += \"; flags measured on the reference strike %d (sold strike %d)\" % (m_[\"strike\"], o[\"strike\"])\n"),
], "flagref")
patch("nightlive.py", "b3ddf8dd", [
 ("            try:\n                rq, rnote = self._rich_qty(now, spot, tag, o, p[\"qty\"], ind)\n",
  "            oref = None                                   # flagref: measure the flags on the old live-distance strike\n"
  "            try:\n"
  "                fi = (pk.get(\"far\") or {}).get(\"%s_%s\" % (p[\"side\"].lower(), p[\"pk\"]))\n"
  "                if tag == \"trend\" and fi and fi.get(\"live\") not in (None, 0, 9999999) and abs(fi[\"live\"] - o[\"strike\"]) > 1e-6:\n"
  "                    oref = find(ch, p[\"side\"], fi[\"live\"])\n"
  "            except Exception:\n                oref = None\n"
  "            try:\n                rq, rnote = self._rich_qty(now, spot, tag, o, p[\"qty\"], ind, ref=oref)\n"),
], "flagref")
