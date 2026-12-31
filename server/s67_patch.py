"""Stage 67 patcher (31-Dec-2026): nightlive.py (one line: a waiting sale never takes a nearer strike than at 23:30), s56.py (the "no sale without protection on offer" rule now also for CALLS of the trend leg, by setting) and
   oppfirst.py (_hedge_depth ignores strikes that are still under auction). Anchored edits; writes nothing unless every anchor is found exactly once.
   usage: python s67_patch.py DIR"""
import sys, os
D = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/deltabot")
E = {"nightlive.py": [
 ('    def sell_smart(self, o0, want, side_typ):\n        P, fills, left = self.cfg, [], want\n',
  '    def sell_smart(self, o0, want, side_typ):\n        if getattr(self, "_st67", None):             # stage 67: one order of a sale that is hedged step by step\n            import s67 as S67\n            return S67.step(self, o0, want)\n        P, fills, left = self.cfg, [], want\n'),
 ('        if direction == "S" and (self.S.get("halt") or not self.cfg.get("armed")):\n            return None\n        _c58 = S58.ctx(self, set=key, kind=kind)      # stage 58\n',
  '        if direction == "S" and (self.S.get("halt") or not self.cfg.get("armed")):\n            return None\n        if direction == "S" and not getattr(self, "_st67", None):\n            import s67 as S67\n            if S67.gate(self, key, side):             # stage 67: trend leg - hedge check before every sell order, hedge bought after every fill\n                return S67.staged(self, now, spot, key, kind, side, o, qty, ex_note)\n        _c58 = S58.ctx(self, set=key, kind=kind)      # stage 58\n'),
 ('            o = find(ch, p["side"], strike)\n            if not o or o["bid"] < MIN_BID or self.net_short(p["side"]) > 1e-9:\n',
  '            o = S56.keep(self, ch, p, find(ch, p["side"], strike))   # stage 67: never nearer than the first choice while waiting\n            if not o or o["bid"] < MIN_BID or self.net_short(p["side"]) > 1e-9:\n'),
 ('            NV7.first_sale(self, now, spot, ch, ind, p, o, rq, rnote)\n',
  '            NV7.first_sale(self, now, spot, ch, ind, p, o, rq, rnote)\n            import s67 as S67\n            S67.after_first(self, p, o)                   # stage 67: nothing sold because the hedge went away -> wait again\n'),
 ('            changed |= self._topup(now, spot, ch, today)\n        if (hm >= 2330 or hm < 1715)',
  '            try:\n                import s67 as S67                  # stage 67: the rest of the 23:30 part, only with a hedge on offer\n                changed |= S67.rest_tick(self, now, spot, ch)\n            except Exception as e:\n                self.log("s67 rest failed: %s" % e)\n            changed |= self._topup(now, spot, ch, today)\n        if (hm >= 2330 or hm < 1715)'),
 ],
 "nightv7.py": [
 ('    if time.time() < V.get("try_at", 0) or ind is None or ind.get("hv14") is None:\n        return False\n',
  '    import s67 as S67                      # stage 67: the unsold rest of the first part is tried on its own\n    room = round(room - S67.held(self), 3)\n    if room < C - 1e-9:\n        return False\n    if time.time() < V.get("try_at", 0) or ind is None or ind.get("hv14") is None:\n        return False\n'),
 ('    strike = pk["pe_m"] if side == "PE" else pk["ce_m"]\n    o = NL.find(ch, side, strike) if strike not in (0, 9999999) else None\n',
  '    strike = S67.keep_late(self, side, pk["pe_m"] if side == "PE" else pk["ce_m"])\n    o = NL.find(ch, side, strike) if strike not in (0, 9999999) else None\n'),
 ],
 "s56.py": [
 ('DEF = dict(on=False, until_hm=230, retry_s=60, procs=["nightlive.py"])\n',
  '# 31-Dec-2026 stage 67 (Sudip 09:37): "sides" = ["PE", "CE"] uses the same rule for the trend CALL. Without the setting: puts only, as before.\n'
  'DEF = dict(on=False, until_hm=230, retry_s=60, procs=["nightlive.py"], sides=["PE"], part=False, part_min=5)\n'),
 ('        have = OF._hedge_depth(bot, spot, leg, n)\n        if have >= n:\n            return True, ""\n',
  '        have = OF._hedge_depth(bot, spot, leg, n)\n        if have >= n or (part() and have >= min(n, part_min())):   # stage 67: a hedge for a part is enough, only that part is sold\n            return True, ""\n'),
 ('    good, why = ok(bot, spot, o, q, p.get("kind") or "main")\n    if good:\n', '    good, why = ok(bot, spot, o, q, p.get("kind") or "main")\n    if good:\n        bot._pk67 = p.get("pk")\n'),
 ('def block(bot, now, spot, p, o):\n',
  'def part(c=None):\n    c = cfg() if c is None else c\n    return bool(c.get("part"))\n\n\n'
  'def part_min():\n    c = cfg()\n    return max(1, int(c.get("part_min") or 1)) if part(c) else 1\n\n\n'
  'def again(bot, p, o, why):\n'
  '    """stage 67: the hedge went away in the last moment and nothing was sold: back to waiting (at most 5 times a night)"""\n'
  '    S, g = bot.S, _pg(bot)\n'
  '    if g is None:\n'
  '        g = S["pg"] = dict(night=S.get("night"), p=dict(p), tries=0, dead=False, k0=float(o["strike"]))\n'
  '    g["back"] = g.get("back", 0) + 1\n'
  '    if g["back"] > 5 or g.get("dead"):\n'
  '        g["dead"], g["why"] = True, "hedge went away 5 times"\n'
  '    else:\n'
  '        S["fired"] = [x for x in S["fired"] if x != p["key"]]\n'
  '        if (S.get("v7") or {}).get("night") == S.get("night"):\n'
  '            S["v7"] = None\n'
  '        g.update(why=why, next=time.time() + float(cfg()["retry_s"])); g.pop("sold_after_wait", None)\n'
  '    bot.save()\n\n\n'
  'def keep(bot, ch, p, o):\n'
  '    """stage 67: while a trend sale waits for protection, the strike may move farther but never nearer than the first choice of tonight"""\n'
  '    try:\n'
  '        g = _pg(bot)\n'
  '        if not o or not g or g.get("dead") or not g.get("k0") or p.get("key") != "trend" or p.get("side") != g["p"].get("side") or not on():\n'
  '            return o\n'
  '        k0 = float(g["k0"])\n'
  '        if (o["strike"] >= k0) if p["side"] == "CE" else (o["strike"] <= k0):\n'
  '            return o\n'
  '        return next((x for x in ch if x["typ"] == p["side"] and abs(x["strike"] - k0) < 1e-6), None)\n'
  '    except Exception:\n'
  '        return None                                          # not sure = no sale now\n\n\n'
  'def block(bot, now, spot, p, o):\n'),
 ('        g = S["pg"] = dict(night=S.get("night"), p=dict(p), tries=0, dead=False)\n', '        g = S["pg"] = dict(night=S.get("night"), p=dict(p), tries=0, dead=False, k0=float(o["strike"]))\n'),
 ('def _hm(now):\n', 'def _name(side):\n    return "call" if side == "CE" else "put"\n\n\ndef _hm(now):\n'),
 ('        return False, "no protection for put %d (bid %.1f): %s at %.1f or less" % (\n            o["strike"],',
  '        return False, "no protection for %s %d (bid %.1f): %s at %.1f or less" % (\n            _name(o["typ"]), o["strike"],'),
 ('    if p.get("key") != "trend" or p.get("side") != "PE":\n        return None\n    c = cfg()\n    if not on(c):\n        return None\n',
  '    if p.get("key") != "trend":\n        return None\n    c = cfg()\n    if not on(c) or p.get("side") not in c.get("sides", ["PE"]):\n        return None\n'),
 ('        bot.notify("%s PUT NOT SOLD YET" % bot.lab,', '        bot.notify("%s %s NOT SOLD YET" % (bot.lab, _name(p.get("side")).upper()),'),
 ('        why = "no protection within the limit until %02d:%02d IST: no trend put tonight" % (u // 100, u % 100)\n',
  '        why = "no protection within the limit until %02d:%02d IST: no trend %s tonight" % (u // 100, u % 100, _name(g["p"].get("side")))\n'),
 ('        bot.notify("%s trend put not sold tonight" % bot.lab,', '        bot.notify("%s trend %s not sold tonight" % (bot.lab, _name(g["p"].get("side"))),'),
 ('    if p.get("key") != "trend" or p.get("side") != "PE" or not on():\n', '    if p.get("key") != "trend" or p.get("side") not in cfg().get("sides", ["PE"]) or not on():\n'),
 ('    if side != "PE" or not on():\n', '    if side not in cfg().get("sides", ["PE"]) or not on():\n'),
 ],
 "oppfirst.py": [
 ('        a0 = float(hc.get("ask") or 0)\n        if a0 <= 0 or a0 > top:\n            continue\n        ask = float(self.cl.ticker(hc["sym"]).get("ask") or 0)\n',
  '        a0 = float(hc.get("ask") or 0)\n        if a0 <= 0 or a0 > top:\n            continue\n        try:                                       # 31-Dec-2026 stage 67: a strike under auction is not protection\n            import s66 as S66\n            if S66.closed(self, hc["sym"]):\n                continue\n        except Exception:\n            pass\n        ask = float(self.cl.ticker(hc["sym"]).get("ask") or 0)\n'),
 ]}
out = {}
for fn, eds in E.items():
    f = os.path.join(D, fn); s = open(f).read()
    if "stage 67" in s:
        print("ALREADY PATCHED %s" % fn); sys.exit(3)
    for a, b in eds:
        n = s.count(a)
        if n != 1:
            print("REFUSED: %s anchor found %d times: %s" % (fn, n, a[:70])); sys.exit(2)
        s = s.replace(a, b)
    compile(s, f, "exec"); out[f] = s
for f, s in out.items():
    open(f, "w").write(s)
print("S67 PATCH OK")
