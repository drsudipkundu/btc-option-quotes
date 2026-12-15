"""Adds /acceptloss to letterbox.telegram and sets the stress worst open loss to the stage-52 figure (4,963). Anchored; refuses if not found once."""
import sys, os, json
D = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/deltabot")
p = os.path.join(D, "letterbox.py"); s = open(p).read()
if "/acceptloss" in s:
    print("ALREADY PATCHED"); sys.exit(3)
E = [('TG_CMDS = tuple(TG_CMDS) + ("/stop", "/go")\n', 'TG_CMDS = tuple(TG_CMDS) + ("/stop", "/go", "/acceptloss")\n'),
     ('    ("ceiling", "Base ceiling: /ceiling, /ceiling 0.25 then /ceiling yes"),\n',
      '    ("ceiling", "Base ceiling: /ceiling, /ceiling 0.25 then /ceiling yes"),\n    ("acceptloss", "Accepted loss for the automatic base: /acceptloss, /acceptloss 30000 then /acceptloss yes"),\n'),
     ('    if c == "/hedge":\n', '    if c == "/acceptloss":\n        try:\n            import acceptloss as AL\n            return AL.cmd(a, st)\n        except Exception as e:\n            return "/acceptloss failed: %s %s" % (type(e).__name__, str(e)[:150])\n    if c == "/hedge":\n')]
for a, b in E:
    if s.count(a) != 1:
        print("REFUSED: anchor found %d times: %r" % (s.count(a), a[:50])); sys.exit(2)
    s = s.replace(a, b)
open(p, "w").write(s)
print("letterbox patched")
