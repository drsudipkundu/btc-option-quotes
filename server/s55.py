"""STAGE 55 (18-Dec-2026, Sudip 15:29 / 15:33 / 15:35 "Build"): the SECOND HALF of the v7 split no longer depends on the first half.
On a moved night the first half is sold at 23:30 as before. The second half then goes on as planned (1/4 of it at each 2 %
adverse gap until 02:30, then the whole rest at 02:30) whether the first half is still open, partly or fully squared off.
 - No first half filled that night -> NO second half (it can never be a first entry).
 - 02:30 is the last time: an order not filled may be tried again until last_hm (02:40); after that the rest is dropped for the night
   (before: tried until 06:00).
 - Still stopped by: crash-guard insurance bought, a /cut (not a named one), /exit, /killv7, the loss brakes, pause / halt,
   /caution once the first half is bought back, night / size limits. The "wait until the earlier sale is protected" rule stays.
 - The night is not closed in the books while the second half is still due, so its profit is counted in the same night.
Switch, read every tick (no restart): state/night_v7.json  "delink": true, "last_hm": 240.   "delink": false = stage 54 behaviour.
"""
C = 0.001


def on(cfg):
    return bool(cfg.get("on") and cfg.get("delink"))


def night_split(self):
    V = self.S.get("v7")
    return V if V and V.get("night") and V.get("night") == self.S.get("night") else None


def first_half_open(self, V):
    return any(l["dir"] == "S" and l["side"] == V["side"] and l.get("kind") not in ("ins", "wing") for l in self.open_legs())


def stop_reason(self, V, hm, cfg):
    """why the second half may not go on (None = it may)"""
    S = self.S
    if float(V.get("sold") or 0) < C - 1e-9:
        return "the first half was never sold: no second half tonight"
    if any(l.get("kind") == "ins" for l in S.get("legs", [])):
        return "crash guard insurance bought: no more parts tonight"
    if S.get("cut_night") == S.get("night"):
        return "a /cut was done tonight: no more parts"
    if self.cfg.get("caution") and not first_half_open(self, V):
        return "/caution is on and the first half is bought back: no more parts tonight"
    last = int(cfg.get("last_hm", 240))
    if last <= hm < 2300:
        return "second half not fully sold by %02d:%02d IST: the remaining %.3f BTC is dropped for tonight" % (
            last // 100, last % 100, float(V["Q"]) - float(V.get("sold") or 0))
    return None


def waiting(self, now, cfg):
    """True while NOTHING is open but tonight's second half is still due (the night must stay open)"""
    if not on(cfg):
        return False
    S, V = self.S, night_split(self)
    if not V or V.get("dead") or S.get("finished") == S.get("night") or self.open_legs() or not S.get("legs"):
        return False
    if float(V["Q"]) - float(V.get("sold") or 0) < C - 1e-9:
        return False
    if now.timestamp() < float(S.get("brake_block_until") or 0) or now.timestamp() > float(S.get("exp") or 0) - 3600:
        return False
    why = stop_reason(self, V, now.hour * 100 + now.minute, cfg)
    if why:
        V["dead"], V["why"] = True, why
        self.notify("%s v7 split stopped" % self.lab, why)
        self.save()
        return False
    if not V.get("flat_told"):
        V["flat_told"] = True
        self.notify("%s first half closed - second half stays on" % self.lab,
                    "sold %.3f of %.3f BTC so far. The rest goes on as planned: %d part(s) left at each %.1f %% move against us, whatever is left at %02d:%02d IST." % (
                        float(V.get("sold") or 0), float(V["Q"]), max(0, int(V["steps"]) - int(V["done"])), float(cfg["trigger"]) * 100,
                        int(cfg["leftover_hm"]) // 100, int(cfg["leftover_hm"]) % 100))
        self.save()
    return True


def unfinished(self, cfg):
    """True when nothing is open but tonight's split night is not closed in the books yet (keeps the main loop awake)"""
    S = self.S
    return bool(on(cfg) and night_split(self) and S.get("legs") and not S.get("finished") and not self.open_legs())


def stop(self, why):
    """your /exit, /killv7 or the close-all: the second half ends too"""
    V = night_split(self)
    if V and not V.get("dead"):
        V["dead"], V["why"] = True, why
        self.save()


def flat_tick(self, now, spot, ch, ind, blocked, topup):
    """one look while nothing is open: only the second half may sell; everything else rests as on a closed night"""
    S = self.S
    ch = [o for o in ch if o["exp"] == S["exp"]]
    O = S.get("oppf")
    if O and O.get("night") == S.get("night") and not O.get("done"):      # as before: the opposite leg's tries end when the book is flat
        O["done"] = True
    if blocked or not ind or not ch:
        return False
    return bool(topup(now, spot, ch, now.strftime("%Y-%m-%d")))
