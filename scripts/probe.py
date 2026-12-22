import collections, json, time, urllib.request, datetime as dt
def get(url, body=None):
    r=urllib.request.Request(url, json.dumps(body).encode() if body else None, {"Content-Type":"application/json","User-Agent":"research-client"})
    try:
        return json.load(urllib.request.urlopen(r,timeout=60))
    except Exception as e:
        print("ERR",url,body,repr(e)); return None
H="https://api.hyperliquid.xyz/info"
f=get("https://api.alternative.me/fng/?limit=0&format=json")
if f: print("FNG",len(f["data"]),f["data"][:2],f["data"][-1],f["metadata"])
now=int(time.time()*1000)
c=get(H,{"type":"candleSnapshot","req":{"coin":"BTC","interval":"1d","startTime":0,"endTime":now}})
if c: print("CANDLE",len(c),c[0],c[-1])
fu=get(H,{"type":"fundingHistory","coin":"BTC","startTime":0})
if fu: print("FUND",len(fu),fu[0],fu[-1])
l=get("https://stats-data.hyperliquid.xyz/Mainnet/leaderboard")
if l:
    rows=l["leaderboardRows"]; print("LB",list(l),len(rows),json.dumps(rows[0]),json.dumps(rows[-1]))
    vol=sorted(float(dict(r["windowPerformances"])["allTime"]["vlm"]) for r in rows)
    mv=sorted(float(dict(r["windowPerformances"])["month"]["vlm"]) for r in rows)
    av=sorted(float(r["accountValue"]) for r in rows)
    q=lambda x:[round(x[int(p*(len(x)-1))]) for p in (0,.1,.25,.5,.75,.9,1)]
    print("allvol",q(vol),"monthvol",q(mv),"acct",q(av))
    import random; random.seed(1)
    s=[r for r in rows if float(dict(r["windowPerformances"])["month"]["vlm"])>0]; print("active",len(s))
    for r in random.sample(s,25):
        x=get(H,{"type":"userFills","user":r["ethAddress"]}); time.sleep(6)
        if x:
            t=[i["time"] for i in x]; print(len(x),"span days",round((now-min(t))/864e5),"active days",len({i//86400000 for i in t}),collections.Counter(i["dir"] for i in x).most_common(4),{i["feeToken"] for i in x})
    print("FILL",x[:2])
    a=r["ethAddress"]
    b=get(H,{"type":"userFillsByTime","user":a,"startTime":now-365*86400000}) or []
    if b: print("BYTIME n",len(b),"first",b[0]["time"],"last",b[-1]["time"])
