"""6-Dec-2026: no-profit pair rule (npair.py), named /cut, report max-loss fix. Run in ~/deltabot with the account flat."""
import hashlib, shutil, sys, json, os
md5 = lambda s: hashlib.md5(s.encode()).hexdigest()
n = open('nightlive.py').read(); lb = open('letterbox.py').read(); rp = open('reports.py').read()
if 'import npair as NP' in n:
    print('already patched'); sys.exit(0)
assert md5(n) == '6e877c9d3224f6668bc56d38776f71bc', 'nightlive.py differs from the tested copy'
assert md5(lb) == 'f686eaf9dd3088da6297e0ce1e1c847f', 'letterbox.py differs from the tested copy'
assert md5(rp) == '8a74eabb1e6aa97cc8046a9f5ee6f8b8', 'reports.py differs from the tested copy'

# ---- nightlive: npair hook after the oppfirst block
a = '''                self.log("oppfirst failed: %s" % e)
'''
assert n.count(a) == 1
n = n.replace(a, a + '''        if self.S.get("night") and any(not l["closed"] for l in self.S.get("legs", [])):
            try:
                import npair as NP                 # 6-Dec-2026: no-profit pair rule
                changed |= NP.tick(self, now, spot, stopped=stopped)
            except Exception as e:
                self.log("npair failed: %s" % e)
''')
# ---- nightlive: named /cut (strike filter, no cut_night)
b = '''        sold = [l for l in self.open_legs() if l["dir"] == "S" and l.get("kind") != "ins" and l["side"] == req.get("side")]
        if not sold:
            self.notify("%s CUT not done" % self.lab, "no sold %s is open." % nm)'''
assert n.count(b) == 1
n = n.replace(b, '''        sold = [l for l in self.open_legs() if l["dir"] == "S" and l.get("kind") != "ins" and l["side"] == req.get("side")]
        if req.get("strike"):                      # 6-Dec-2026 named /cut: only that strike
            sold = [l for l in sold if abs(float(l["strike"]) - float(req["strike"])) < 0.5]
            nm = "%s %d" % (nm, int(req["strike"]))
        if not sold:
            self.notify("%s CUT not done" % self.lab, "no sold %s is open." % nm)''')
c = '''        if got:
            self.S["cut_night"] = self.S.get("night")'''
assert n.count(c) == 1
n = n.replace(c, '''        if got and not req.get("strike"):          # a named /cut does not stop later parts tonight
            self.S["cut_night"] = self.S.get("night")''')
d = '''No top-up for the rest of this night. The resting 10 %% buy-back stands on what is left." % ('''
assert n.count(d) == 1
n = n.replace(d, '''%s The resting 10 %% buy-back stands on what is left." % (''')
e2 = '''                        "%.2f -> %.2f USD" % (before, after) if before is not None and after is not None else "not read"))'''
assert n.count(e2) == 1
n = n.replace(e2, '''                        "%.2f -> %.2f USD" % (before, after) if before is not None and after is not None else "not read",
                        "Named cut: later parts tonight continue." if req.get("strike") else "No top-up for the rest of this night."))''')

# ---- letterbox: /cut C-BTC-49200 all|0.05 [hedge] [yes]
e = '''    yes, hedge = "yes" in t, "hedge" in t
    rest = [x for x in t if x not in ("yes", "hedge")]
    side = {"put": "PE", "p": "PE", "pe": "PE", "call": "CE", "c": "CE", "ce": "CE"}.get(rest[0]) if rest else None'''
assert lb.count(e) == 1
lb = lb.replace(e, '''    yes, hedge = "yes" in t, "hedge" in t
    rest = [x for x in t if x not in ("yes", "hedge")]
    mk = re.fullmatch(r"([cp])-btc-(\\d{4,6})(?:-\\d{6})?", rest[0]) if rest else None
    if mk:                                         # 6-Dec-2026 named /cut: /cut C-BTC-49200 all | 0.05
        side, k = ("CE" if mk.group(1) == "c" else "PE"), float(mk.group(2))
        if len(rest) != 2 or not (rest[1] == "all" or re.fullmatch(r"\\d{1,2}\\.\\d{1,3}", rest[1])):
            return "REFUSED: send /cut C-BTC-49200 all  or  /cut C-BTC-49200 0.05 (BTC with a decimal point), optional word hedge, then the same line with yes"
        ls = [l for l in sold if l["side"] == side and abs(float(l["strike"]) - k) < 0.5]
        nm = "%s %d" % ("call" if side == "CE" else "put", int(k))
        if not ls:
            return "REFUSED: no sold %s is open" % nm
        tot = sum(l["qty"] for l in ls)
        q = -1.0 if rest[1] == "all" else float(rest[1])
        if q != -1.0 and q < 0.001 - 1e-9:
            return "REFUSED: smallest cut is 0.001 BTC"
        if q > tot + 1e-9:
            return "REFUSED: only %.3f BTC of the %s is open" % (tot, nm)
        what = " ".join(rest + (["hedge"] if hedge else []))
        use = tot if q < 0 else q
        if not (yes and time.time() - st.get("cut_ask", 0) <= 180 and st.get("cut_what") == what):
            st["cut_ask"], st["cut_what"] = time.time(), what
            return ("CUT asks: buy back %.3f BTC (%d contracts) of the sold %s now. %s Later parts tonight are NOT stopped.\\nSend  /cut %s yes  within 3 minutes to do it. Anything else = nothing happens."
                    % (use, int(round(use / 0.001)), nm, "Its far option is sold in proportion if it is worth selling." if hedge else "The far option stays.", what))
        st["cut_ask"] = 0
        c = night_cfg()
        c["cut_req"] = {"side": side, "strike": k, "qty": q, "hedge": 1 if hedge else 0, "t": time.time()}
        jsave(p, c)
        return ("CUT queued: %s of the sold %s (now %.3f BTC), far option %s. The bot does it within a minute (23:30-23:59 IST waits until 00:00; lapses after 50 minutes). Later parts continue. /cut cancel withdraws it."
                % ("all" if q < 0 else "%.3f BTC" % q, nm, tot, "sold in proportion" if hedge else "stays"))
    side = {"put": "PE", "p": "PE", "pe": "PE", "call": "CE", "c": "CE", "ce": "CE"}.get(rest[0]) if rest else None''')
f = '''"\\nCut: /cut put 0.1  or  /cut call all  (then it asks you to confirm).'''
assert lb.count(f) == 1
lb = lb.replace(f, '''"\\nCut: /cut put 0.1  or  /cut call all, or one strike: /cut C-BTC-49200 all  (then it asks you to confirm).''')

# ---- reports: true worst case per side (sum of all sold and protection legs at expiry)
g = '''        width = sum(abs(l["strike"] - min(wk, key=lambda k: abs(k - l["strike"]))) * min(l["qty"], cover_qty(S, l)) for l in cl) if wk else 0'''
assert rp.count(g) == 1
rp = rp.replace(g, '''        sgn = 1 if side == "CE" else -1           # 6-Dec-2026: worst loss of all legs of this side together at expiry
        def _lose(x):
            v = sum(l["qty"] * max(0.0, sgn * (x - l["strike"])) for l in ls)
            return v - sum(w["qty"] * max(0.0, sgn * (x - w["strike"])) for w in owing if w["side"] == side)
        pts = sorted(set([l["strike"] for l in ls] + [w["strike"] for w in owing if w["side"] == side]))
        width = max([_lose(x) for x in pts] + [0.0])''')

for fn in ('nightlive.py', 'letterbox.py', 'reports.py'):
    shutil.copy(fn, fn + '.bak1206')
open('nightlive.py', 'w').write(n); open('letterbox.py', 'w').write(lb); open('reports.py', 'w').write(rp)
json.dump(dict(on=True, until_hm=230, every_s=60), open(os.path.join('state', 'night_npair.json'), 'w'))
print('patched nightlive', md5(n), 'letterbox', md5(lb), 'reports', md5(rp))
