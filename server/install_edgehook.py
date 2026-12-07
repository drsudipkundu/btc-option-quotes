"""7-Dec-2026: hooks edgehook.apply into the live seller's first sale (trend leg quantity). Off until state/night_edge.json says on."""
import hashlib, sys
md5 = lambda s: hashlib.md5(s.encode()).hexdigest()
n = open('nightlive.py').read()
if 'edgehook' in n:
    print('already patched'); sys.exit(0)
assert md5(n).startswith('92bb9d24'), 'nightlive.py differs from the tested copy (%s)' % md5(n)[:8]
a = '            S.setdefault("plan", {})[tag] = round(rq, 3)\n'
assert n.count(a) == 1
n = n.replace(a, '''            try:                                          # 7-Dec-2026 edge gauge size-up (Deribit + Delta); off unless state/night_edge.json on
                import edgehook as EH
                rq, rnote = EH.apply(self, now, tag, o, spot, rq, rnote)
            except Exception as e:
                self.log("edge gauge hook failed, size unchanged: %s" % e)
''' + a)
open('nightlive.py', 'w').write(n)
print('patched nightlive ->', md5(n)[:8])
