"""Stage 66 patcher (31-Dec-2026): nightlive.py and estop_live.py. Anchored edits; writes nothing unless every anchor is found exactly once.
   usage: python s66_patch.py DIR"""
import sys, os
D = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/deltabot")
E = {"nightlive.py": [
 ('        """one limit order, wait, cancel the rest. returns (filled contracts, avg price, fee)"""\n        import guard\n',
  '        """one limit order, wait, cancel the rest. returns (filled contracts, avg price, fee)"""\n        import guard\n        import s66 as S66                            # 31-Dec-2026 stage 66: no new order on a strike that is not open yet\n        if S66.block(self, sym, side, n, reduce_only):\n            return 0, 0.0, 0.0\n'),
 ('    def buy_insurance(self, o0, want, typ):\n        P = self.cfg\n',
  '    def buy_insurance(self, o0, want, typ):\n        import s66 as S66                            # stage 66: also inward, skips closed strikes, tells when not complete\n        if S66.cfg()["on"]:\n            return S66.insurance(self, o0, want, typ, is_full, tick_round)\n        P = self.cfg\n'),
 ('                    tk = t["tick"] or 0.5\n                    steps = []\n',
  '                    import s66 as S66                        # stage 66\n                    _w66 = S66.closed(self, o["sym"])\n                    if _w66:\n                        why = "strike %.0f %s" % (o["strike"], _w66)\n                        log.info("s66 hedge for %s: strike %.0f skipped, %s", s["sym"], o["strike"], _w66)\n                        continue\n                    tk = t["tick"] or 0.5\n                    steps = []\n'),
 ],
 "estop_live.py": [
 ('        if any(l.get("kind") == "ins" and l["side"] == side and l["dir"] == "B" and not l["closed"] for l in self.S["legs"]):\n            continue                                        # crash guard already bought protection for this side\n',
  '        insq = round(sum(l["qty"] for l in self.S["legs"] if l.get("kind") == "ins" and l["side"] == side and l["dir"] == "B" and not l["closed"]), 3)\n        if insq and insq >= round(sum(max(0.0, l["qty"] - _cover(self, l)) for l in sold), 3) - 1e-9:\n            continue                                        # crash guard already bought protection for this side (stage 66: all of it)\n'),
 ('            unc = round(l["qty"] - _cover(self, l), 3)\n            if unc < C - 1e-9:\n                continue\n            o = next(',
  '            unc = round(l["qty"] - _cover(self, l), 3)\n            if insq > 0 and unc > 0:                        # stage 66: emergency protection covers only a part\n                _u = min(insq, unc); insq = round(insq - _u, 3); unc = round(unc - _u, 3)\n            if unc < C - 1e-9:\n                continue\n            o = next('),
 ]}
out = {}
for fn, eds in E.items():
    f = os.path.join(D, fn); s = open(f).read()
    if "stage 66" in s:
        print("ALREADY PATCHED %s" % fn); sys.exit(3)
    for a, b in eds:
        n = s.count(a)
        if n != 1:
            print("REFUSED: %s anchor found %d times: %s" % (fn, n, a[:70])); sys.exit(2)
        s = s.replace(a, b)
    compile(s, f, "exec"); out[f] = s
for f, s in out.items():
    open(f, "w").write(s)
print("S66 PATCH OK")
