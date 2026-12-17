import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import s53 as X
n = bad = 0
def chk(name, c):
    global n, bad
    n += 1
    if not c: bad += 1; print("FAIL", name)
class B:
    lab = "T"
    def __init__(s): s.S = dict(night="2026-12-17", rich_mult=1.5, flags_night=dict(mult=1.5)); s.msgs = []
    def notify(s, a, b): s.msgs.append(a)
ON, OFF = dict(on=True, pmin=20), dict(on=False, pmin=20)
b = B(); q, t = X.flag_cap(b, "trend", dict(bid=13.0), 0.15, 0.225, "x", ON)
chk("thin premium: boost removed", abs(q - 0.15) < 1e-9 and b.S["rich_mult"] == 1.0 and b.S["flags_night"]["mult"] == 1.0 and b.S["pmin_night"] == "2026-12-17" and len(b.msgs) == 1 and "thin premium" in t)
b = B(); q, t = X.flag_cap(b, "trend", dict(bid=25.0), 0.15, 0.225, "x", ON); chk("rich premium: boost kept", q == 0.225 and b.S["rich_mult"] == 1.5 and not b.msgs)
b = B(); q, t = X.flag_cap(b, "trend", dict(bid=20.0), 0.15, 0.225, "x", ON); chk("bid exactly 20: boost kept", q == 0.225)
b = B(); q, t = X.flag_cap(b, "trend", dict(bid=13.0), 0.15, 0.075, "x", ON); chk("no-flag half size never raised", q == 0.075 and not b.msgs)
b = B(); q, t = X.flag_cap(b, "trend", dict(bid=13.0), 0.15, 0.15, "x", ON); chk("planned size untouched", q == 0.15 and not b.msgs)
b = B(); q, t = X.flag_cap(b, "extra", dict(bid=13.0), 0.05, 0.075, "x", ON); chk("other legs untouched", q == 0.075)
b = B(); q, t = X.flag_cap(b, "trend", dict(bid=13.0), 0.15, 0.225, "x", OFF); chk("switch off: nothing", q == 0.225 and b.S["rich_mult"] == 1.5)
chk("boost sale blocked on thin premium", X.boost_ok(dict(bid=12), ON) is False)
chk("boost sale allowed on rich premium", X.boost_ok(dict(bid=30), ON) is True)
chk("boost sale allowed when off", X.boost_ok(dict(bid=12), OFF) is True)
c, t = X.calm_cap(0.75, 0.30, dict(calm_h=0.35, calm_k=4), "heat"); chk("calm night cap x4", abs(c - 3.0) < 1e-9 and "calm night" in t)
c, t = X.calm_cap(0.5, 0.35, dict(calm_h=0.35, calm_k=4), ""); chk("HV14 at the line: normal cap", c == 0.5)
c, t = X.calm_cap(0.5, 0.94, dict(calm_h=0.35, calm_k=4), ""); chk("active night: normal cap", c == 0.5)
c, t = X.calm_cap(0.5, 0.30, dict(), ""); chk("no setting: normal cap", c == 0.5)
c, t = X.calm_cap(0.5, 0.30, dict(calm_h=0, calm_k=4), ""); chk("calm_h 0 = off", c == 0.5)
c, t = X.calm_cap(0.5, None, dict(calm_h=0.35, calm_k=4), ""); chk("no HV14: normal cap", c == 0.5)
print("%d tests, %d failed" % (n, bad)); sys.exit(1 if bad else 0)
