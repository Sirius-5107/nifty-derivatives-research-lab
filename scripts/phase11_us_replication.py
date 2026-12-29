"""Frozen US ETF replication; local parquet only, no network or parameter search."""
import sys
def guard(event,args):
    if (event.startswith("socket.") and event!="socket.gethostname") or event in ("subprocess.Popen","os.system","os.startfile"):
        raise OSError("Offline replication")
if __name__=="__main__": sys.addaudithook(guard)
import calendar
import datetime as dt
import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import NormalDist
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from nifty_derivatives.phase10_option_minutes import black_delta, quantile, stats, hac_lower
NAN=float("nan")
YEARS=range(2017,2021)
SYMBOLS=("SPY","QQQ")
# Same underlying-relative friction: 1 NIFTY point per 10,000 notional at base.
COSTS={"gross":(0,0,0),"low":(.25,10,1),"base":(1,25,2),"double":(2,50,4),"stress":(4,100,8)}
# Minute OPEN marks; origin uses CLOSE; relative offsets replicated.
# Full session coverage required, including last RTH minute, not inferred quotes.
ORIGIN_MIN={"intraday":585,"next_day":945,"overnight":945}
FAMILIES={"intraday":("synthetic_forward","risk_reversal","atm_call","atm_put"),
          "next_day":("synthetic_forward","risk_reversal","atm_call","atm_put"),
          "overnight":("straddle",)}
def stamp(d,m):
    return pd.Timestamp(dt.datetime.combine(d,dt.time(m//60,m%60)),tz="America/New_York").tz_convert("UTC")
def full_under(path,symbol):
    f=pd.read_parquet(path)
    if set(f.symbol)!={symbol}: raise ValueError("Underlying symbol mismatch")
    f=f[(f.ts.dt.year>=2017)&(f.ts.dt.year<=2020)].copy()
    t=f.ts.dt.tz_convert("America/New_York")
    f["d"]=t.dt.date;f["m"]=t.dt.hour*60+t.dt.minute
    f=f[f.m.between(570,959)]
    observed=sorted(set(f.d))
    out={}
    for d,g in f.groupby("d"):
        if len(g)!=390 or g.m.nunique()!=390 or not np.isfinite(g[["open","close"]]).all().all() or (g[["open","close"]]<=0).any().any():continue
        out[d]=g.sort_values("m").set_index("m")
    return out,observed
def monthly_expiry(d,observed):
    friday=dt.date(d.year,d.month,1)
    friday+=dt.timedelta(days=(4-friday.weekday())%7+14)
    return max(x for x in observed if x<=friday and (friday-x).days<=3)
def schedule(under,observed):
    rows=[]
    for i,d in enumerate(observed):
        if d not in under or not 3<=d.day<=20:continue
        expiry=monthly_expiry(d,observed)
        for mode,m in ORIGIN_MIN.items():
            if mode=="intraday":ed=xd=d;em=m+2;xm=955
            else:
                if i+1==len(observed):continue
                nd=observed[i+1]
                if nd not in under or nd.month!=d.month or nd.day>20 or (nd-d).days>4:continue
                ed=d if mode=="overnight" else nd;xd=nd
                em=947 if mode=="overnight" else 575;xm=573 if mode=="overnight" else 955
            if xd>=expiry:continue
            u=under[d];s=float(u.loc[m,"close"]);ret=math.log(s/float(u.loc[570,"open"]))
            rows.append(dict(d=d,mode=mode,expiry=expiry,s=s,ret=ret,ot=stamp(d,m),et=stamp(ed,em),xt=stamp(xd,xm),
                             se=float(under[ed].loc[em,"open"]),sx=float(under[xd].loc[xm,"open"])))
    return rows
def good(g):
    return (np.isfinite(g[["open","close","high","low","volume"]]).all(axis=1)&
            (g[["open","close","high","low","volume"]]>0).all(axis=1)&
            (g.high>=g[["open","close","low"]].max(axis=1))&(g.low<=g[["open","close","high"]].min(axis=1)))
def load_marks(folder,symbol,rows):
    byyear=defaultdict(list)
    for r in rows:byyear[r["expiry"].year].append(r)
    marks={};audit={}
    for y,rs in sorted(byyear.items()):
        path=folder/f"{y}.parquet"
        ts=sorted({r[k] for r in rs for k in ("ot","et","xt")})
        ex=sorted({r["expiry"] for r in rs})
        wanted={(r["expiry"],r[k]) for r in rs for k in ("ot","et","xt")}
        pf=pq.ParquetFile(path)
        dates=pa.array(ex,type=pa.date32()); times=pa.array(ts,type=pa.timestamp("us",tz="UTC"))
        parts=[]
        for b in pf.iter_batches(batch_size=262144):
            mask=pc.and_(pc.is_in(b.column("expiry"),value_set=dates),pc.is_in(b.column("ts"),value_set=times))
            a=b.filter(mask)
            if a.num_rows:parts.append(a)
        if not parts: raise ValueError(f"{symbol} {y}: no wanted option bars")
        g=pa.Table.from_batches(parts).to_pandas()
        if set(g.underlying)!={symbol} or not set(g.right)<={"C","P"}:raise ValueError("Unexpected contract identifier")
        g=g[[ (e,t) in wanted for e,t in zip(g.expiry,g.ts)]]
        n=len(g)
        keys=["expiry","ts","strike","right"]
        g=g[~g.duplicated(keys,keep=False)&good(g)&np.isfinite(g.strike)&(g.strike>0)]
        for (e,t),h in g.groupby(["expiry","ts"],sort=False):
            marks[e,t]={(float(k),s):(float(o),float(c)) for k,s,o,c in zip(h.strike,h.right,h.open,h.close)}
        audit[str(y)]={"archive_rows":pf.metadata.num_rows,"candidate_marks":n,"valid_marks":len(g)}
        print(symbol,y,audit[str(y)],flush=True)
    return marks,audit
def choose(r,marks):
    origin=marks.get((r["expiry"],r["ot"]),{})
    calls={k for k,s in origin if s=="C"};puts={k for k,s in origin if s=="P"}
    if not calls&puts:return {}
    s=r["s"];k=min(calls&puts,key=lambda k:(abs(k-s),k))
    # 200 NIFTY points on 10,000 notional = 2% wing; fixed, not fitted.
    up=min((x for x in calls if x>k),key=lambda x:(abs(x-(k+.02*s)),x),default=None)
    down=min((x for x in puts if x<k),key=lambda x:(abs(x-(k-.02*s)),x),default=None)
    return {"synthetic_forward":((k,"C",1),(k,"P",-1)),
            "risk_reversal":((up,"C",1),(down,"P",-1)) if up is not None and down is not None else (),
            "atm_call":((k,"C",1),),"atm_put":((k,"P",-1),),
            "straddle":((k,"C",-1),(k,"P",-1))}
def episode(r,family,legs,marks):
    o=marks.get((r["expiry"],r["ot"]),{});a=marks.get((r["expiry"],r["et"]),{});b=marks.get((r["expiry"],r["xt"]),{})
    z=dict(r,family=family,available=bool(legs),complete=False)
    if not legs:return z
    T=(stamp(r["expiry"],960)-r["ot"]).total_seconds()/(365*86400)
    delta=sum(w*black_delta(o[k,s][1],r["s"],k,T,"CE" if s=="C" else "PE") for k,s,w in legs)
    # Synthetic forward delta exactly one under the same Black approximation.
    if family=="synthetic_forward":delta=1.
    z["delta"]=delta
    if not all((k,s) in a and (k,s) in b for k,s,w in legs):return z
    scale=1e4/r["s"];z["complete"]=True
    z["gross"]=sum(w*(b[k,s][0]-a[k,s][0]) for k,s,w in legs)*scale
    z["premium_turn"]=sum(abs(w)*(a[k,s][0]+b[k,s][0]) for k,s,w in legs)*scale
    z["legs"]=sum(abs(w) for k,s,w in legs)
    z["etf_gross"]=(r["sx"]-r["se"])*scale
    z["etf_turn"]=(r["sx"]+r["se"])*scale
    return z
def evaluate(symbol,episodes,dates):
    results=[];comps=[]
    groups=defaultdict(list)
    for z in episodes:groups[z["mode"],z["family"]].append(z)
    for (mode,fam),g in sorted(groups.items()):
        dev=[abs(z["ret"]) for z in g if z["d"].year<=2018 and z["available"]]
        threshold=quantile(dev,.25 if mode=="intraday" else .75) if len(dev)>=20 else None
        # Short ATM put and short straddle weights already encoded.
        for hedged in ([False,True] if mode=="overnight" else [False]):
            rows=[z for z in g if z["d"].year>=2019];out=[]
            for z in rows:
                if not z["complete"]:continue
                delta=z["delta"]
                if hedged and not math.isfinite(delta):continue
                if mode!="overnight" and threshold is None:continue
                active=mode=="overnight" or (abs(z["ret"])<=threshold if mode=="intraday" else abs(z["ret"])>=threshold)
                hedge=-delta if hedged else 0.
                vals={}
                for c,(pts,obp,fbp) in COSTS.items():
                    optioncost=2*pts*z["legs"]+obp/1e4*z["premium_turn"]
                    etfcost=fbp/1e4*z["etf_turn"]
                    raw=z["gross"]-optioncost+hedge*z["etf_gross"]-abs(hedge)*etfcost
                    dnet=(delta*z["etf_gross"]-abs(delta)*etfcost) if math.isfinite(delta) else NAN
                    vals[c]={"net":raw*active,"unconditional":raw,"opposite":-z["gross"]-optioncost-hedge*z["etf_gross"]-abs(hedge)*etfcost,
                             "etf":(z["etf_gross"]-etfcost)*active,
                             "etf_always":z["etf_gross"]-etfcost,
                             "delta_etf":0. if hedged else dnet*active}
                out.append((z["d"],active,vals))
            result=dict(symbol=symbol,mode=mode,family=fam,hedged=hedged,threshold=threshold,development_origins=len(dev),scheduled=len(rows),origin_available=sum(z["available"] for z in rows),paired=len(out),active=sum(a for _,a,_ in out),costs={},years={},comparisons={})
            for c in COSTS:
                z=[v[c] for _,_,v in out]
                result["costs"][c]={k:stats(v[k] for v in z) for k in ("net","etf","delta_etf","unconditional","etf_always")}
                if c=="base":
                    result["years"]={str(y):stats(v[c]["net"] for d,a,v in out if d.year==y) for y in (2019,2020)}
                    # Require superiority to cash, conditional matched ETF and unconditioned direction; delta residual on exact delta support.
                    bases=["cash","opposite"]
                    if mode!="overnight":bases+=["unconditional","etf","etf_always","delta_etf"]
                    elif not hedged:bases+=["delta_etf"]
                    for bn in bases:
                        diff={d:v[c]["net"]-(0 if bn=="cash" else v[c][bn]) for d,a,v in out}
                        result["comparisons"][bn]=stats(diff.values())
                        comps.append((result,bn,[diff.get(d,NAN) for d in dates]))
            results.append(result)
    return results,comps
def main():
    allresults=[];allcomps=[];audit={}
    for sym in SYMBOLS:
        folder=ROOT/"data/external/us_replication"/sym
        u,dates=full_under(folder/"underlying.parquet",sym)
        rows=schedule(u,dates)
        print(sym,"observed sessions",len(dates),"full",len(u),"origins",len(rows),flush=True)
        marks,a=load_marks(folder,sym,rows)
        eps=[]
        for r in rows:
            legs=choose(r,marks)
            for fam in FAMILIES[r["mode"]]:
                eps.append(episode(r,fam,legs.get(fam,()),marks))
        results,comps=evaluate(sym,eps,[d for d in dates if d.year>=2019])
        audit[sym]={"observed_sessions":len(dates),"full_sessions":len(u),"scheduled_origins":len(rows),"option_files":a}
        allresults+=results;allcomps+=comps
    crit=NormalDist().inv_cdf(1-.05/(3*len(allcomps)))
    for r,bn,x in allcomps:
        r.setdefault("lower",{})[bn]={str(l):hac_lower(x,l,crit) for l in (5,10,20)}
    out=ROOT/"outputs/phase11";out.mkdir(parents=True,exist_ok=True)
    payload={"audit":audit,"costs":COSTS,"comparisons":len(allcomps),"critical":crit,"results":allresults}
    (out/"us_replication.json").write_text(json.dumps(payload,indent=2,allow_nan=False),encoding="utf-8")
    for r in allresults:
        print(r["symbol"],r["mode"],r["family"],r["hedged"],r["paired"],r["active"],"base",r["costs"]["base"]["net"].get("mean"),"stress",r["costs"]["stress"]["net"].get("mean"),"etf",r["costs"]["base"]["etf"].get("mean"),"delta",r["costs"]["base"]["delta_etf"].get("mean"))
    print("adjusted survivors",[(r["symbol"],r["mode"],r["family"],r["hedged"]) for r in allresults if r["paired"]>=30 and r["active"]>=20 and all(v is not None and v>0 for g in r["lower"].values() for v in g.values())])
if __name__=="__main__":main()
