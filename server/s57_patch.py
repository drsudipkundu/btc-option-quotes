"""Stage 57 patcher (21-Dec-2026). Anchored edits; refuses (changes nothing) unless every anchor is found exactly once.
   usage: python s57_patch.py DIR"""
import sys, os
D = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/deltabot")
EDITS = {
    "estop_live.py": [
        ('        old = (e or {}).get("stops", {})\n        e = self.S["estop"] = dict(night=self.S.get("night"), stops=old, t=0, err={})\n',
         '        old = (e or {}).get("stops", {})\n        e = self.S["estop"] = dict(night=self.S.get("night"), stops=old, t=0, err={}, pend=(e or {}).get("pend", {}))   # stage 57\n'),
        ('    e, ch = _st(self), False\n    for sym, s in list(e["stops"].items()):\n        try:\n            r = _order(self, s["oid"])\n        except Exception as x:\n            self.log("estop read %s failed: %s" % (sym, x))\n            continue\n',
         '    e, ch = _st(self), False\n    unread = 0\n'
         '    for k, s in list((e.get("pend") or {}).items()):             # stage 57: stops dropped while Delta could not be read\n'
         '        try:\n            r = _order(self, s["oid"])\n        except Exception as x:\n            unread += 1\n            continue\n'
         '        new = r["filled"] - s.get("seen", 0)\n'
         '        if new > 0:\n            s["seen"] = r["filled"]\n            _book(self, now, s["sym"], s, new, r["avg"] or s["limit"], r["fee"] * new / max(1, r["filled"]))\n            ch = True\n'
         '        if r["state"] in ("cancelled", "rejected", "closed"):\n            e["pend"].pop(k, None)\n            ch = True\n'
         '        else:\n            _cancel(self, s, s["sym"])                    # its cancel had failed: it may still rest on Delta\n'
         '            try:\n                if _order(self, s["oid"])["state"] in ("cancelled", "rejected"):\n                    e["pend"].pop(k, None)\n                    ch = True\n            except Exception:\n                pass\n'
         '    for sym, s in list(e["stops"].items()):\n        try:\n            r = _order(self, s["oid"])\n        except Exception as x:\n            self.log("estop read %s failed: %s" % (sym, x))\n            unread += 1\n            continue\n'),
        ('    if ch:\n        self.save()\n    return ch\n\n\ndef tick(',
         '    if unread != int(e.get("unread") or 0):\n        e["unread"] = unread\n        ch = True\n    if ch:\n        self.save()\n    return ch\n\n\ndef tick('),
        ('                W = want(self, spot, ts, cf)\n        except Exception:\n            pass\n        e["stops"].pop(sym)\n',
         '                W = want(self, spot, ts, cf)\n        except Exception:\n'
         '            e.setdefault("pend", {})[str(s["oid"])] = dict(s, sym=sym)     # stage 57: read it again later, never forget it\n'
         '        e["stops"].pop(sym)\n'),
    ],
    "nightlive.py": [
        ('import s56 as S56   # 19-Dec-2026 stage 56\n', 'import s56 as S56   # 19-Dec-2026 stage 56\nimport s57 as S57   # 21-Dec-2026 stage 57\n'),
        ('            self.log("brake open failed: %s" % e)\n        if self.open_legs() and now.timestamp() > self.S["exp"] + 600:\n',
         '            self.log("brake open failed: %s" % e)\n'
         '        try:\n            _b57, _h57 = S57.pre(self, now)          # stage 57: exchange-stop fills booked first\n'
         '        except Exception as e:\n            _b57, _h57 = False, False\n            self.log("s57 failed: %s" % e)\n'
         '        if _h57:\n            return _b57\n'
         '        if self.open_legs() and now.timestamp() > self.S["exp"] + 600:\n'),
    ],
}
src = {}
for f, eds in EDITS.items():
    s = open(os.path.join(D, f)).read()
    if "stage 57" in s:
        print("ALREADY PATCHED", f); sys.exit(3)
    for a, b in eds:
        n = s.count(a)
        if n != 1:
            print("REFUSED: anchor found %d times in %s: %r" % (n, f, a[:90])); sys.exit(2)
        s = s.replace(a, b)
    src[f] = s
for f, s in src.items():
    open(os.path.join(D, f), "w").write(s); print("patched", f)
print("S57 PATCH OK")
