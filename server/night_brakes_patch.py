#!/usr/bin/env python3
"""brakepatch.py - night-sell loss brakes (Sudip 1-Dec-2026). python3 brakepatch.py test | apply
Open loss (unrealised loss / wallet balance, checked every minute while a sale is open):
  >= alert1 (2%)  one Telegram watch message ; >= alert2 (3%) message every 30 min ; >= block (5%) no NEW sales or top-ups tonight (closing, hedge, take-profit, /cut keep working)
  >= closeall (25%) close everything (same path as /exit).
Closed loss: night closed loss (balance before the sale minus balance after the night) >= pause_loss (3%) on nights from pause_from -> next night paused (state 'paused'), Telegram says send /resume.
Settings: state/night_brake.json (on, alert1, alert2, block, closeall, pause_loss, pause_from, alert_every_s, fx). "on": false = brakes off. All-or-nothing patch; every anchor must match once."""
import os, re, sys, shutil, json, py_compile, tempfile, time, types, datetime as dt
D = os.environ.get("DELTABOT_DIR", os.path.expanduser("~/deltabot"))
FUNCS = '''def _brake_cfg():
    d = dict(on=True, alert1=0.02, alert2=0.03, block=0.05, closeall=0.25, pause_loss=0.03, pause_from="2026-12-01", alert_every_s=1800, fx=85.0)
    try:
        d.update(json.load(open(os.path.join(HOME, "state", "night_brake.json"))))
    except Exception:
        pass
    return d


def _brake_bal(self):
    wb = {}
    for b in (self.cl._p("GET", "/v2/wallet/balances").get("result") or []):
        if b.get("asset_symbol") in ("USD", "USDT"):
            wb = b
    return float(wb.get("balance") or 0)


def brake_open(self, now, hm, today):
    """22:00-23:29: remember the wallet balance before tonight's sale (reference for the closed-loss brake)."""
    if not _brake_cfg().get("on") or not hasattr(self.cl, "_p"):
        return
    if not (2200 <= hm <= 2329) or (self.S.get("bal0") or {}).get("date") == today:
        return
    b = _brake_bal(self)
    if b > 0:
        self.S["bal0"] = {"date": today, "bal": b}
        self.save()


def brake_tick(self, now, spot, bal, up):
    """every minute while a sale is open: open-loss watch, alerts, block of new sales, 25% close-all."""
    c = _brake_cfg()
    if not c.get("on") or bal <= 0:
        return
    loss = max(0.0, -up) / bal
    B = self.S.setdefault("brake", {})
    night = self.S.get("night")
    if B.get("night") != night:
        B.clear(); B["night"] = night
    ts = now.timestamp()
    rs = lambda u: "Rs %s" % format(int(round(u * c["fx"], -2)), ",")
    def msg(tag):
        self.notify("%s BRAKE %s" % (self.lab, tag), "open loss %.1f%% of balance (%s, balance %.0f USD) | spot %.0f | /cut to reduce, /exit to close all" % (
            loss * 100, rs(-up), bal, spot))
    if loss >= c["alert1"] and not B.get("a1"):
        B["a1"] = 1; msg("watch %.0f%%" % (c["alert1"] * 100))
    if loss >= c["alert2"] and ts - B.get("last_a2", 0) >= c["alert_every_s"]:
        B["last_a2"] = ts; msg("ALERT %.0f%%" % (c["alert2"] * 100))
    if loss >= c["block"] and not B.get("blk"):
        B["blk"] = 1
        self.S["brake_block_until"] = float(self.S.get("exp") or 0)
        self.notify("%s BRAKE new sales BLOCKED" % self.lab, "open loss %.1f%% >= %.0f%%: no new sales or top-ups tonight. Closing, hedge, take-profit and /cut still work." % (loss * 100, c["block"] * 100))
    if loss >= c["closeall"] and not B.get("ca"):
        B["ca"] = 1
        self.notify("%s BRAKE CLOSING ALL" % self.lab, "open loss %.1f%% >= %.0f%%: closing every leg now" % (loss * 100, c["closeall"] * 100))
        self._close_all(now, spot, self.ch, "STOP", "stopped by the %.0f%% loss brake" % (c["closeall"] * 100))
    self.save()


def brake_finish(self, now):
    """night over: if the closed loss is at or above pause_loss, pause the next night's sale (/resume to restart)."""
    c = _brake_cfg()
    night = self.S.get("night")
    if not c.get("on") or not night or self.S.get("brake_fin") == night or not hasattr(self.cl, "_p"):
        return
    self.S["brake_fin"] = night
    b0 = self.S.get("bal0") or {}
    if b0.get("date") != night or not b0.get("bal"):
        return
    loss = (float(b0["bal"]) - _brake_bal(self)) / float(b0["bal"])
    self.log("brake: night %s closed loss %.2f%% of balance %.0f" % (night, loss * 100, b0["bal"]))
    if str(night) >= str(c["pause_from"]) and loss >= c["pause_loss"]:
        import control as _ctl
        _ctl.set_state(SID, "paused")
        self.notify("%s BRAKE next night PAUSED" % self.lab, "night %s closed loss %.1f%% >= %.0f%% of balance. The next 23:30 sale is paused. Send /resume in Telegram to sell again." % (night, loss * 100, c["pause_loss"] * 100))


'''
def patch_live(s):
    a = 'def stopped_reminder(now, state, stopf_exists, armed, reminded):'
    assert s.count(a) == 1, "anchor stopped_reminder"
    s = s.replace(a, FUNCS + a)
    b = '        hm = now.hour * 100 + now.minute\n        today = now.strftime("%Y-%m-%d")\n'
    assert s.count(b) == 1, "anchor step hm/today"
    s = s.replace(b, b + '        try:\n            brake_open(self, now, hm, today)\n        except Exception as e:\n            self.log("brake open failed: %s" % e)\n')
    c = 'and not stopped and not self.S.get("halt"):'
    assert s.count(c) == 2, "anchor halt x2 (found %d)" % s.count(c)
    s = s.replace(c, 'and not stopped and not self.S.get("halt") and not now.timestamp() < self.S.get("brake_block_until", 0):')
    d = '        pk = self.S.setdefault("peak", {})\n'
    assert s.count(d) == 1, "anchor peak"
    s = s.replace(d, '        try:\n            brake_tick(self, now, spot, bal, up)\n        except Exception as e:\n            self.log("brake tick failed: %s" % e)\n' + d)
    e = '        Night._finish(self, now, why)\n        self.S["finished"] = self.S.get("night")\n'
    assert s.count(e) == 1, "anchor finish"
    s = s.replace(e, '        try:\n            brake_finish(self, now)\n        except Exception as e_:\n            self.log("brake finish failed: %s" % e_)\n' + e)
    return s
class Fake:
    def __init__(self, home, bal=10000.0):
        self.S = {"night": "2026-12-01", "exp": 1e12}; self.msgs = []; self.lab = "NLIVE V5ASL"; self.closed = []; self.logs = []; self.saved = 0; self.ch = []
        self.bal = bal; fk = self
        self.cl = types.SimpleNamespace(_p=lambda m, p: {"result": [{"asset_symbol": "USD", "balance": str(fk.bal)}]})
    def notify(self, s, b=""): self.msgs.append((s, b))
    def log(self, *a): self.logs.append(a)
    def save(self): self.saved += 1
    def _close_all(self, now, spot, ch, why, note): self.closed.append((why, note)); return True
def selftest(src):
    tmp = tempfile.mkdtemp(prefix="brake_"); os.makedirs(os.path.join(tmp, "state"))
    paused = []
    ctl = types.ModuleType("control"); ctl.set_state = lambda n, st: paused.append((n, st)); sys.modules["control"] = ctl
    ns = dict(json=json, os=os, HOME=tmp, SID="nlive"); exec(compile(src, "brakefuncs", "exec"), ns)
    tk, fin, opn = ns["brake_tick"], ns["brake_finish"], ns["brake_open"]
    T = lambda m: dt.datetime(2026, 12, 2, 1, 0, tzinfo=dt.timezone(dt.timedelta(hours=5, minutes=30))) + dt.timedelta(minutes=m)
    f = Fake(tmp); tk(f, T(0), 60000, 10000.0, -100.0); assert not f.msgs, "1% silent"
    tk(f, T(1), 60000, 10000.0, -210.0); assert len(f.msgs) == 1 and "watch" in f.msgs[0][0], f.msgs
    tk(f, T(2), 60000, 10000.0, -215.0); assert len(f.msgs) == 1, "watch only once"
    tk(f, T(3), 60000, 10000.0, -320.0); assert len(f.msgs) == 2 and "ALERT" in f.msgs[1][0]
    tk(f, T(10), 60000, 10000.0, -330.0); assert len(f.msgs) == 2, "no repeat within 30 min"
    tk(f, T(40), 60000, 10000.0, -330.0); assert len(f.msgs) == 3, "repeat after 30 min"
    assert not f.S.get("brake_block_until") and not f.closed
    tk(f, T(41), 60000, 10000.0, -520.0); assert f.S["brake_block_until"] == 1e12 and any("BLOCKED" in m[0] for m in f.msgs)
    n = len(f.msgs); tk(f, T(42), 60000, 10000.0, -530.0); assert not any("BLOCKED" in m[0] for m in f.msgs[n:]), "block message once"
    assert not f.closed; tk(f, T(43), 60000, 10000.0, -2600.0); assert f.closed == [("STOP", "stopped by the 25% loss brake")]
    tk(f, T(44), 60000, 10000.0, -2700.0); assert len(f.closed) == 1, "close-all once"
    f2 = Fake(tmp); tk(f2, T(0), 60000, 10000.0, +50.0); tk(f2, T(1), 60000, 0.0, -999.0); assert not f2.msgs, "profit or zero balance silent"
    f3 = Fake(tmp); f3.S["night"] = "2026-12-01"; opn(f3, T(0), 2250, "2026-12-01"); assert f3.S["bal0"] == {"date": "2026-12-01", "bal": 10000.0}
    f3.bal = 9990; opn(f3, T(0), 2255, "2026-12-01"); assert f3.S["bal0"]["bal"] == 10000.0, "bal0 set once per evening"
    f4 = Fake(tmp); opn(f4, T(0), 2335, "2026-12-01"); assert "bal0" not in f4.S, "not outside 22:00-23:29"
    f5 = Fake(tmp); f5.S["bal0"] = {"date": "2026-12-01", "bal": 10000.0}; f5.bal = 9650; fin(f5, T(0)); assert paused == [("nlive", "paused")] and "PAUSED" in f5.msgs[-1][0], (paused, f5.msgs)
    paused.clear(); f6 = Fake(tmp); f6.S["bal0"] = {"date": "2026-12-01", "bal": 10000.0}; f6.bal = 9800; fin(f6, T(0)); assert not paused, "2% loss no pause"
    f7 = Fake(tmp); f7.S.update(night="2026-11-30", bal0={"date": "2026-11-30", "bal": 10000.0}); f7.bal = 9500; fin(f7, T(0)); assert not paused, "nights before pause_from not counted"
    f8 = Fake(tmp); f8.S["bal0"] = {"date": "2026-11-29", "bal": 10000.0}; f8.bal = 9000; fin(f8, T(0)); assert not paused, "no reference balance, no pause"
    f9 = Fake(tmp); f9.S["bal0"] = {"date": "2026-12-01", "bal": 10000.0}; f9.bal = 9000; fin(f9, T(0)); fin(f9, T(1)); assert len(paused) == 1, "finish brake runs once per night"
    json.dump(dict(on=False), open(os.path.join(tmp, "state", "night_brake.json"), "w")); f10 = Fake(tmp); tk(f10, T(0), 60000, 10000.0, -3000.0); assert not f10.msgs and not f10.closed, "switch off"
    open(os.path.join(tmp, "state", "night_brake.json"), "w").write("bad"); f11 = Fake(tmp); tk(f11, T(0), 60000, 10000.0, -250.0); assert f11.msgs, "bad config = defaults"
    print("SELFTEST OK: alerts 2%/3% every 30 min, block 5%, close-all 25% once, closed-loss pause from 1-Dec, switch off, bad config")
def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "test"
    V = open(os.path.join(D, "nightlive.py")).read(); V2 = patch_live(V)
    tmp = tempfile.mkdtemp(prefix="brakepatch_"); p = os.path.join(tmp, "nightlive.py"); open(p, "w").write(V2); py_compile.compile(p, doraise=True)
    selftest(FUNCS)
    if mode != "apply":
        print("test only; nothing changed on the live files"); return
    ts = time.strftime("%m%d%H%M"); shutil.copy(os.path.join(D, "nightlive.py"), os.path.join(D, "nightlive.py.bak" + ts))
    open(os.path.join(D, "nightlive.py"), "w").write(V2); py_compile.compile(os.path.join(D, "nightlive.py"), doraise=True)
    q = os.path.join(D, "state", "night_brake.json")
    if not os.path.exists(q): json.dump(dict(on=True, alert1=0.02, alert2=0.03, block=0.05, closeall=0.25, pause_loss=0.03, pause_from="2026-12-01", alert_every_s=1800, fx=85.0), open(q, "w"))
    print("APPLIED. backup nightlive.py.bak%s ; restart nightlive when flat" % ts)
main()
