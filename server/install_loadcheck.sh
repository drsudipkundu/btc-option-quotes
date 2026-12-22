#!/bin/bash
# 22-Dec-2026 12:12 (Sudip "Yes"): WHY is the server overloaded since 21-Dec? READ-ONLY: changes nothing, restarts nothing,
# places no order. Takes about 3 minutes. Prints CPU / steal / memory / swap, CPU and memory per service, top programs,
# warnings per day, and how long signed reads of Delta take (Delta refuses a signature older than about 5 seconds).
export LC_ALL=C
cd ~/deltabot || exit 1
echo "== $(TZ=Asia/Kolkata date '+%d-%b %H:%M IST') cpus $(nproc) | $(uptime | sed 's/^ *//')"
echo "== memory MB:"; free -m | cut -c1-80
echo "== vmstat 10 x 3 s (r=waiting to run, si/so=swap, us/sy/id/wa/st=% cpu, st = held back by Amazon):"
vmstat 3 11 | tail -10 | awk '{r+=$1;b+=$2;si+=$7;so+=$8;us+=$13;sy+=$14;id+=$15;wa+=$16;st+=$17} END{printf "avg r %.1f b %.1f si %.0f so %.0f | us %.0f sy %.0f idle %.0f wait %.0f steal %.0f\n",r/NR,b/NR,si/NR,so/NR,us/NR,sy/NR,id/NR,wa/NR,st/NR}'
timeout 200 nice -n 10 python3 - <<'PY'
import subprocess as S, time, os, re
def o(*a):
    try: return S.run(a, capture_output=True, text=True, timeout=40).stdout
    except Exception as e: return ''
U = [l.split()[0] for l in o('systemctl','list-units','--type=service','--state=running','--no-legend','--plain').splitlines() if l.strip()]
def snap():
    d = {}
    for b in o('systemctl','show','-p','Id,CPUUsageNSec,MemoryCurrent,NRestarts,ActiveEnterTimestamp',*U).split('\n\n'):
        k = dict(x.split('=',1) for x in b.splitlines() if '=' in x)
        if 'Id' in k: d[k['Id']] = k
    return d
n = lambda x: int(x) if x and x.isdigit() and len(x) < 19 else 0
a = snap(); t = time.time(); time.sleep(90); b = snap(); dt = time.time()-t
R = sorted(((n(b[k].get('CPUUsageNSec'))-n(a[k].get('CPUUsageNSec')))/1e7/dt, k) for k in b if k in a)[::-1]
print('== per service: %% of one cpu over %.0f s | memory MB | restarts | started' % dt)
for p, k in R[:18]: print('%5.1f%% %5.0f %3s %s %s' % (p, n(b[k].get('MemoryCurrent'))/1e6, b[k].get('NRestarts'), k.replace('.service',''), b[k].get('ActiveEnterTimestamp','')[4:20]))
print('running services', len(U), '| sum %.0f%% | memory sum %.0f MB' % (sum(p for p,_ in R), sum(n(v.get('MemoryCurrent')) for v in b.values())/1e6))
PY
echo "== top programs by memory (MB, name):"
ps -eo rss,comm,args --sort=-rss --no-headers | head -8 | awk '{s="";for(i=3;i<=NF;i++)if($i ~ /\.(py|sh)$/){s=$i;break} printf "%.0f %s %s | ",$1/1024,$2,s} END{print ""}'
echo "== programs seen started by cron (every-10-min group):"; crontab -l 2>/dev/null | grep -v '^#' | awk '{m=$1; s="";for(i=6;i<=NF;i++)if($i ~ /[a-z0-9_]+\.(py|sh)/){s=$i;break} n=split(s,a,"/"); printf "%s %s ; ",m,a[n]} END{print ""}' | cut -c1-900
echo "== load warnings per day:"; grep -h 'load average' logs/watchdog.log 2>/dev/null | grep -o '202[0-9]-[0-9-]*' | sort | uniq -c | tail -10 | awk '{printf "%s:%s  ",$2,$1} END{print ""}'
echo "== expired_signature per log:"; grep -c 'expired_signature' logs/*.log 2>/dev/null | grep -v ':0$' | head -8
echo "== out-of-memory kills:"; (dmesg 2>/dev/null || true) | grep -ci 'out of memory'
echo "== disk:"; df -h / | tail -1; du -sm bnbook crashbook 2>/dev/null | tr '\n' ' '; echo
echo "== 12 signed read-only calls (wallet), seconds:"
timeout 150 ./venv/bin/python - <<'PY' 2>&1 | tail -4
import time, delta_api as D
T=[]; bad=0
for i in range(12):
    t=time.time()
    try: D.private('GET','/v2/wallet/balances')
    except Exception as e: bad+=1; err=type(e).__name__+' '+str(e)[:90]
    T.append(round(time.time()-t,2)); time.sleep(4)
print(T,'failed',bad, err if bad else '')
PY
echo "== end $(uptime | sed 's/.*load/load/')"
echo "LOADCHECK DONE (read-only, nothing changed)"
