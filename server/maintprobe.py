"""13-Dec-2026 stage 46: READ-ONLY maintenance probe (Sudip 09:41: "check in detail whether strategies work").
Cron every minute; does something only from 20 min before to 40 min after a known maintenance window
(state/maint.json). Two samples a minute, 30 s apart: public BTCUSD ticker and option list over REST
(HTTP code / error / mark price / how long it took) + the system_status feed status.
Writes logs/maint_probe.csv. No account access, no orders."""
import os, sys, json, time, csv, urllib.request, datetime as dt

HOME = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HOME)
import maintwatch as M

OUT = os.path.join(HOME, "logs", "maint_probe.csv")
API = "https://api.india.delta.exchange"


def get(path):
    t0 = time.time()
    try:
        r = urllib.request.urlopen(urllib.request.Request(API + path, headers={"User-Agent": "maintprobe"}), timeout=10)
        body = r.read(200000); code = r.status
        return code, round(time.time() - t0, 2), body, ""
    except urllib.error.HTTPError as e:
        return e.code, round(time.time() - t0, 2), e.read(300), "HTTPError"
    except Exception as e:
        return 0, round(time.time() - t0, 2), b"", type(e).__name__


def sample():
    now = M.now_ist()
    c1, s1, b1, e1 = get("/v2/tickers/BTCUSD")
    mark = ""
    try:
        mark = json.loads(b1)["result"]["mark_price"]
    except Exception:
        pass
    c2, s2, b2, e2 = get("/v2/tickers?contract_types=call_options,put_options")
    n_opt = ""
    try:
        n_opt = len(json.loads(b2)["result"])
    except Exception:
        pass
    try:
        msgs = M.read_feed(seconds=3)
        st = ";".join(sorted({str(m.get("status")) + "/" + str(m.get("event", "")) for m in msgs if isinstance(m, dict) and m.get("type") == "system_status"}))
    except Exception as e:
        st = "feed error " + type(e).__name__
    row = [now.strftime("%Y-%m-%d %H:%M:%S"), c1, s1, e1, mark, c2, s2, e2, n_opt, st,
           (b1[:120].decode("utf8", "replace").replace("\n", " ") if c1 != 200 else "")]
    new = not os.path.exists(OUT)
    with open(OUT, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["time_ist", "ticker_http", "ticker_s", "ticker_err", "mark", "options_http", "options_s", "options_err", "n_options", "feed", "body_if_error"])
        w.writerow(row)


def main():
    S = M.load(M.ST_F, {})
    wins = M.active_windows(S.get("windows", {}), M.load(M.MAN_F, {}), time.time())
    ts = time.time()
    if not any(a - 1200 <= ts <= b + 2400 for a, b, _ in wins) and "--now" not in sys.argv:
        return
    sample()
    time.sleep(28)
    sample()


if __name__ == "__main__":
    main()
