#!/usr/bin/env python3
"""hedgetrace_patch.py - log the hedge candidate book before every hedge buy (Sudip 1-Dec-2026).
python3 hedgetrace_patch.py test | apply.  Adds ONE log line per sold leg to nightlive.log, e.g.
  hedge book for C-BTC-60600-011226 (CE, sold 60600): 62800 ask 6.0 FULL(oi/ro) | 62400 ask 6.0 FULL | 62000 ask 10.0 ok | ...
FULL = Delta open-interest cap or reduce-only (the bot skips those strikes). Log only: no orders, no settings, nothing else changes."""
import os, re, sys, shutil, py_compile, tempfile, time
D = os.environ.get("DELTABOT_DIR", os.path.expanduser("~/deltabot"))
def block(ind):
    return (ind + 'try:\n'
      + ind + '    _ex = self.S.get("exp"); _full = self.S.get("full", []); _rows = []\n'
      + ind + '    _beyond = (lambda k: k > s["strike"]) if s["side"] == "CE" else (lambda k: k < s["strike"])\n'
      + ind + '    for _o in sorted((x for x in (self.ch or []) if x["typ"] == s["side"] and (not _ex or x["exp"] == _ex) and _beyond(x["strike"]) and abs(x["strike"] / spot - 1) <= 0.075),\n'
      + ind + '                     key=lambda x: x["strike"], reverse=(s["side"] == "PE")):\n'
      + ind + '        _rows.append("%d ask %.1f %s" % (_o["strike"], _o.get("ask") or 0.0, "FULL(oi/ro)" if NL.is_full(_o, _full) else "ok"))\n'
      + ind + '    log.info("hedge book for %s (%s, sold %d): %s", s["sym"], s["side"], s["strike"], " | ".join(_rows[:12]))\n'
      + ind + 'except Exception as _e:\n'
      + ind + '    log.info("hedge book trace failed: %s", _e)\n')
def patch(s):
    ms = list(re.finditer(r'^([ \t]*)for o in self\._wing_cands\(s, spot, w\):\n', s, re.M))
    assert len(ms) == 1, "anchor _wing_cands loop (found %d)" % len(ms)
    m = ms[0]
    assert re.search(r'^import nightlogic as NL|^import nightlogic as NL|nightlogic as NL', s, re.M), "NL import name"
    return s[:m.start()] + block(m.group(1)) + s[m.start():]
def selftest(src):
    import types, logging, io
    m = re.search(r'^([ \t]*)try:\n[ \t]*_ex = self\.S\.get.*?hedge book trace failed: %s", _e\)\n', src, re.M | re.S)
    assert m, "block not found"
    code = "\n".join(l[len(m.group(1)):] for l in m.group(0).split("\n"))
    out = []
    class Lg:
        def info(s, f, *a): out.append(f % a)
    full = lambda o, extra=(): o["oi"] >= 28.5e6 or o.get("ro")
    NLx = types.SimpleNamespace(is_full=lambda o, extra=(): o["oi"] >= 28.5e6 or bool(o.get("ro")))
    ch = [dict(typ="CE", exp=1, strike=k, ask=a, oi=oi, ro=False) for k, a, oi in [(60400, 69, 4e6), (60600, 54, 5e6), (62000, 10, 12e6), (62400, 6, 34e6), (62800, 6, 38e6), (64000, 3, 1e6)]]
    S = types.SimpleNamespace(S={"exp": 1, "full": []}, ch=ch)
    ns = dict(self=S, s={"sym": "C-X", "side": "CE", "strike": 60600}, spot=58650.0, NL=NLx, log=Lg())
    exec(code, ns)
    assert len(out) == 1 and "62800 ask 6.0 FULL(oi/ro)" in out[0] and "62000 ask 10.0 ok" in out[0] and "60400" not in out[0] and "64000" not in out[0], out
    ns["self"] = types.SimpleNamespace(S={}, ch=None); out.clear(); exec(code, ns); assert out and "hedge book for" in out[0], out
    ns["NL"] = None; out.clear(); S.ch = ch; ns["self"] = S; exec(code, ns); assert "trace failed" in out[0], out
    print("SELFTEST OK: logs strikes beyond the sold leg within 7.5% with ok/FULL, swallows errors")
def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "test"
    p = os.path.join(D, "nightlive.py"); S = open(p).read(); S2 = patch(S)
    t = os.path.join(tempfile.mkdtemp(), "nightlive.py"); open(t, "w").write(S2); py_compile.compile(t, doraise=True)
    selftest(S2)
    if mode != "apply": print("test only; nothing changed"); return
    ts = time.strftime("%m%d%H%M"); shutil.copy(p, p + ".bak" + ts); open(p, "w").write(S2); py_compile.compile(p, doraise=True)
    print("APPLIED. backup nightlive.py.bak%s. Restart nightlive only when flat." % ts)
main()
