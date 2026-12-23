"""Stage 58 patcher (23-Dec-2026). Anchored edits; refuses (changes nothing) unless every anchor is found exactly once.
   usage: python s58_patch.py DIR"""
import sys, os
D = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/deltabot")
f = os.path.join(D, "nightlive.py")
E = [
 ('import s57 as S57   # 21-Dec-2026 stage 57\n', 'import s57 as S57   # 21-Dec-2026 stage 57\nimport s58 as S58   # 23-Dec-2026 stage 58\n'),
 ('        cid = "nl%d%s" % (int(time.time() * 10) % 10 ** 10, side[0])\n        try:\n            o = self.cl.place(sym, side, int(n), price, reduce_only, cid)\n',
  '        cid = "nl%d%s" % (int(time.time() * 10) % 10 ** 10, side[0])\n'
  '        if S58.cfg().get("on"):                      # stage 58: finished only when Delta says so\n'
  '            try:\n                f, a, fe = S58.order(self, sym, side, n, price, reduce_only, wait_s, cid)\n'
  '            except Exception as _e:\n                if reduce_only or "HTTP 400" not in str(_e):\n                    raise\n'
  '                self._refused_note(sym, side, n, price, str(_e))\n                return 0, 0.0, 0.0\n'
  '            if not reduce_only and f:\n                self._night_cap(side, f, True)\n'
  '            return f, a, fe\n'
  '        try:\n            o = self.cl.place(sym, side, int(n), price, reduce_only, cid)\n'),
 ('        if diffs and not self.S.get("halt"):\n            self.S["halt"] = "%s: %s"',
  '        if diffs and S58.blind(self):                 # stage 58: an order cannot be read yet, so the difference is not proven\n'
  '            self.log("books differ while an order is unconfirmed (%s): %s" % (where, diffs))\n            return True\n'
  '        if diffs and not self.S.get("halt"):\n            self.S["halt"] = "%s: %s"'),
 ('    def _tp_cancel(self, now, leg):\n        try:\n            self.cl.cancel(leg["tp_oid"], leg["sym"])\n        except Exception:\n            pass\n        try:\n            r = self.cl.order(leg["tp_oid"])\n',
  '    def _tp_cancel(self, now, leg):\n        _bad = None\n        try:\n            self.cl.cancel(leg["tp_oid"], leg["sym"])\n        except Exception as _x:\n            _bad = "cancel: %s" % _x\n        try:\n            r = self.cl.order(leg["tp_oid"])\n            _bad = None if S58._final(r) else (_bad or "still %s" % r["state"])\n'),
 ('                self._tp_book(now, leg, new, r["avg"] or leg["tp_px"], r["fee"] * new / max(1, r["filled"]))\n        except Exception:\n            pass\n        leg["tp_oid"], leg["tp_seen"], leg["tp_try"] = None, 0, time.time() + 10 ** 6',
  '                self._tp_book(now, leg, new, r["avg"] or leg["tp_px"], r["fee"] * new / max(1, r["filled"]))\n                leg["tp_seen"] = r["filled"]\n        except Exception as _x:\n            _bad = "read: %s" % _x\n        if _bad:\n            S58.keep_tp(self, leg, leg["tp_oid"], _bad)      # stage 58\n        leg["tp_oid"], leg["tp_seen"], leg["tp_try"] = None, 0, time.time() + 10 ** 6'),
 ('            want = int(round(s["qty"] / C))\n            left, cost, why, first_done = want, 0.0, "", False\n            try:\n',
  '            want = int(round(s["qty"] / C))\n            left, cost, why, first_done = want, 0.0, "", False\n            _c58 = S58.ctx(self, set="wing", kind="wing", cover=s["id"])   # stage 58\n            try:\n'),
 ('            except Exception as e:\n                why = "order error: %s" % e\n            prem = s["entry"] * s["qty"]\n',
  '            except Exception as e:\n                why = "order error: %s" % e\n            finally:\n                self._ctx58 = _c58\n            prem = s["entry"] * s["qty"]\n'),
 ('        try:\n            fills = self.sell_smart(o, want, side) if direction == "S" else self.buy_insurance(o, want, side)\n        except Exception as e:\n',
  '        _c58 = S58.ctx(self, set=key, kind=kind)      # stage 58\n        try:\n            fills = self.sell_smart(o, want, side) if direction == "S" else self.buy_insurance(o, want, side)\n        except Exception as e:\n'),
 ('            self.check_books("after error")\n            return None\n        first, new_legs = None, []\n',
  '            self._ctx58 = _c58\n            self.check_books("after error")\n            return None\n        self._ctx58 = _c58\n        first, new_legs = None, []\n'),
 ('        try:\n            _b57, _h57 = S57.pre(self, now)          # stage 57: exchange-stop fills booked first\n',
  '        try:\n            S58.tick(self, now)                      # stage 58: orders Delta had not confirmed\n        except Exception as e:\n            self.log("s58 failed: %s" % e)\n        try:\n            _b57, _h57 = S57.pre(self, now)          # stage 57: exchange-stop fills booked first\n'),
 ('            hm = now.hour * 100 + now.minute\n            in_window = 2315 <= hm <= 2358\n            ctl = control.get(SID)\n',
  '            hm = now.hour * 100 + now.minute\n            in_window = 2315 <= hm <= 2358\n            ctl = control.get(SID)\n            try:\n                S58.tick(n, now)                 # stage 58: also when nothing is open\n            except Exception as e:\n                log.warning("s58 failed: %s", e)\n'),
 ('        if self.S["night"] and not self.open_legs() and self.S["legs"] and not self.S.get("finished") and ',
  '        if self.S["night"] and not self.open_legs() and self.S["legs"] and not self.S.get("finished") and not S58.blind(self) and '),
 ('        if leg["dir"] != "S" or leg["closed"] or leg.get("tp_oid"):\n            return\n        leg["tp_try"] = time.time()\n        try:\n',
  '        if leg["dir"] != "S" or leg["closed"] or leg.get("tp_oid"):\n            return\n        leg["tp_try"] = time.time()\n        if S58.tp_wait(self, leg):                   # stage 58\n            return\n        try:\n'),
 ('            r = self.cl.place(leg["sym"], "buy", n, px, True, "tp%d" % (int(time.time() * 10) % 10 ** 9))\n            leg.update(tp_oid=r["id"], tp_px=px, tp_seen=0)\n',
  '            cid = S58.tag(self, "tp%d" % (int(time.time() * 10) % 10 ** 9))\n            try:\n                r = self.cl.place(leg["sym"], "buy", n, px, True, cid)\n            except Exception as _x:\n                S58.tp_lost(self, leg, n, px, cid, _x)      # stage 58\n                raise\n            leg.update(tp_oid=r["id"], tp_px=px, tp_seen=0)\n'),
 ('            if not (in_window or n.open_legs() or S55.unfinished(n, NV7.v7cfg()) or S56.awake(n, now)):\n',
  '            if not (in_window or n.open_legs() or S55.unfinished(n, NV7.v7cfg()) or S56.awake(n, now) or S58.awake(n, now)):\n'),
]
s = open(f).read()
if "import s58 as" in s:
    print("ALREADY PATCHED"); sys.exit(3)
for a, b in E:
    n = s.count(a)
    if n != 1:
        print("REFUSED: anchor found %d times: %r" % (n, a[:100])); sys.exit(2)
    s = s.replace(a, b)
compile(s, f, "exec")
open(f, "w").write(s)
print("S58 PATCH OK")
