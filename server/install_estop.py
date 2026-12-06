"""6-Dec-2026: exchange stop while unprotected (estop_live.py) hooked into nightlive. Run in ~/deltabot with the account flat."""
import hashlib, sys
md5 = lambda s: hashlib.md5(s.encode()).hexdigest()
n = open('nightlive.py').read()
if 'import estop_live as ES' in n:
    print('already patched'); sys.exit(0)
assert md5(n).startswith('e95430ee'), 'nightlive.py differs from the tested copy (%s)' % md5(n)[:8]
a = '''                self.log("npair failed: %s" % e)
'''
assert n.count(a) == 1
n = n.replace(a, a + '''        if self.S.get("night"):
            try:
                import estop_live as ES            # 6-Dec-2026: exchange stop on Delta while a sold option is unprotected
                changed |= ES.tick(self, now, spot)
            except Exception as e:
                self.log("estop failed: %s" % e)
''')
b = '''        except Exception as e:
            self.log("resting buy-back poll failed: %s" % e)
'''
assert n.count(b) == 1
n = n.replace(b, b + '''        try:
            import estop_live as ES                # book exchange-stop fills (also from while the bot was down) before the check
            ES.sync(self)
        except Exception as e:
            self.log("estop sync failed: %s" % e)
''')
open('nightlive.py', 'w').write(n)
print('patched nightlive.py ->', md5(n)[:8])
