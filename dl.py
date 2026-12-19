# Public Delta India 5-min last-trade candles for ETH daily options (strikes missing from the old download). Read-only public data.
import pandas as pd,requests,time,sys
from concurrent.futures import ThreadPoolExecutor
n=pd.read_csv('need.csv.gz'); k,m=int(sys.argv[1]),int(sys.argv[2]); n=n.iloc[k::m]
S=requests.Session(); U='https://api.india.delta.exchange/v2/history/candles'; bad=[]
def g(r):
    a=max(int(r.L)//300*300,int(r.E)-22*3600)
    for i in range(8):
        try:
            x=S.get(U,params=dict(resolution='5m',symbol=r.symbol,start=a,end=int(r.E)),timeout=20)
            if x.status_code==200: return [(r.symbol,c['time'],c['open'],c['high'],c['low'],c['close'],c.get('volume') or 0) for c in (x.json().get('result') or [])]
            time.sleep(3+5*i)
        except Exception: time.sleep(3+3*i)
    bad.append(r.symbol); return []
R=[]; t=time.time()
with ThreadPoolExecutor(3) as p:
    for i,o in enumerate(p.map(g,n.itertuples())):
        R+=[c for c in o if c[6]>0]
        if i%500==0: print(i,len(n),len(R),len(bad),round(time.time()-t),flush=True)
pd.DataFrame(R,columns=['symbol','t','o','h','l','c','v']).to_parquet(f'out_{k}.parquet',compression='zstd'); pd.Series(bad,dtype=str).to_csv(f'bad_{k}.csv'); print('rows',len(R),'bad',len(bad))
