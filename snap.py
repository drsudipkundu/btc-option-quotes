import requests,time,pandas as pd
R=[]
for i in range(14):
    try:
        for u in ('ETH','BTC'):
            for t in ('call_options','put_options'):
                x=requests.get('https://api.india.delta.exchange/v2/tickers',params=dict(contract_types=t,underlying_asset_symbols=u),timeout=30).json()['result']
                for r in x:
                    q=r.get('quotes') or {}; R.append((int(time.time()),r['symbol'],r.get('strike_price'),r.get('close'),r.get('mark_price'),r.get('spot_price'),q.get('best_bid'),q.get('best_ask'),q.get('bid_size'),q.get('ask_size'),q.get('mark_iv'),r.get('oi'),r.get('oi_value_usd'),r.get('volume')))
    except Exception as e: print(e)
    print(i,len(R),flush=True); time.sleep(420)
pd.DataFrame(R,columns='ts symbol strike last mark spot bid ask bs as_ iv oi oi_usd vol'.split()).astype({'strike':float}).to_csv('snap.csv.gz',index=False)
