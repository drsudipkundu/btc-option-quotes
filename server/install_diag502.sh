#!/bin/bash
# 15-Dec-2026 19:15 (Sudip: find WHY the server gets 502 from Delta while the phone app works). READ-ONLY diagnosis:
# changes nothing, restarts nothing. Prints: DNS + server public IP, 12 timed tries (60 s) of Delta public endpoints,
# the private balance call through the bot's own client, server clock vs Delta, NTP state, and the 502 history in the logs.
cd ~/deltabot
echo "== time now: $(date -u '+%F %T UTC') / $(TZ=Asia/Kolkata date '+%H:%M:%S IST')"
echo "== server public IP: $(curl -s -m 8 https://api.ipify.org || echo '?')"
echo "== DNS api.india.delta.exchange:"; getent ahosts api.india.delta.exchange | awk '{print $1}' | sort -u | head -6 | tr '\n' ' '; echo
for i in $(seq 1 12); do
  for u in https://api.india.delta.exchange/v2/tickers/BTCUSD https://api.india.delta.exchange/v2/settings https://cdn.india.deltaex.org/v2/tickers/BTCUSD; do
    r=$(curl -s -o /tmp/d502.body -m 15 -w '%{http_code} %{time_total}s ip=%{remote_ip}' "$u" 2>&1); sv=$(grep -o -m1 'cloudflare\|awselb[^<]*\|nginx[^<]*' /tmp/d502.body | head -1)
    echo "$(date -u +%T) $(echo $u | cut -d/ -f3,5) -> $r $sv"
  done
  sleep 5
done
echo "== response headers of one call:"; curl -s -D - -o /dev/null -m 15 https://api.india.delta.exchange/v2/tickers/BTCUSD | egrep -i '^(HTTP|server|date|cf-ray|x-amz|via)' 
echo "== private call (wallet balances) through the bot's own client:"
timeout 60 ./venv/bin/python - <<'PY' 2>&1 | tail -5
import time, json
try:
    import nightlive as NL
    c = NL.client() if hasattr(NL, 'client') else None
except Exception as e:
    c = None; print('client import:', type(e).__name__, str(e)[:120])
try:
    import delta_rest as DR
    c = c or DR.Client()
except Exception:
    pass
if c is None:
    print('could not build the bot client here (skipped)')
else:
    for i in range(3):
        t = time.time()
        try:
            r = c.get_balances() if hasattr(c, 'get_balances') else c.request('GET', '/v2/wallet/balances')
            print('private OK %.1fs' % (time.time() - t))
        except Exception as e:
            print('private FAIL %.1fs %s %s' % (time.time() - t, type(e).__name__, str(e)[:160]))
        time.sleep(3)
PY
echo "== clock:"; timedatectl 2>/dev/null | egrep -i 'synchron|NTP|Local time'; (chronyc tracking 2>/dev/null || ntpq -p 2>/dev/null || systemctl status systemd-timesyncd 2>/dev/null | head -5) | head -8
echo "== Delta Date header vs server:"; dh=$(curl -sI -m 10 https://api.india.delta.exchange/v2/tickers/BTCUSD | grep -i '^date:' | cut -d' ' -f2-); echo "Delta: $dh | server: $(date -u '+%a, %d %b %Y %T GMT')"
echo "== watchdog problems today (count by hour UTC):"; grep "$(date -u +%Y-%m-%d)" logs/watchdog.log 2>/dev/null | egrep -i '502|cannot reach|clock' | cut -c1-13 | sort | uniq -c | tail -12
echo "== last 8 watchdog problem lines:"; egrep -i '502|cannot reach|clock|timeout' logs/watchdog.log 2>/dev/null | tail -8 | cut -c1-160
echo "== nightwatch ApiError lines today:"; grep -h "$(date -u +%Y-%m-%d)" logs/nightwatch*.log 2>/dev/null | grep -ci 'apierror\|502'
echo "DIAG502 DONE (read-only, nothing changed)"
