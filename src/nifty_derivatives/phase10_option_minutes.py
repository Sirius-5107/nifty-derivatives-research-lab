"""Public CC0 NIFTY option-minute marks. Python standard library only.
No network, prices outside the two pinned archives, or reserved 2025 data.
"""
import calendar
import csv
import hashlib
import io
import math
import re
import zipfile
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from statistics import NormalDist, mean
from functools import lru_cache

OPTION_MD5="717d15361af52d1d654b4909d998967e"
UNDER_MD5="240aecc77a7275ec2f05a092b976bf91"
YEARS=(2017,2018,2019,2020)
MONTHS={name.lower():i for i,name in enumerate(calendar.month_name) if i}
FULL_TIME=tuple(f"{i//60:02}:{i%60:02}" for i in range(9*60+16,15*60+31))
TIMES=set(FULL_TIME)
ORIGINS=("09:30","11:00","13:00","15:15")
PACKAGES={
    "atm_call":((0,"CE",1),),
    "atm_put":((0,"PE",1),),
    "straddle":((0,"CE",1),(0,"PE",1)),
    "strangle_200":((200,"CE",1),(-200,"PE",1)),
    "wing_capped_straddle":((0,"CE",1),(0,"PE",1),(200,"CE",-1),(-200,"PE",-1)),
    "wing_capped_strangle":((100,"CE",1),(-100,"PE",1),(300,"CE",-1),(-300,"PE",-1)),
    "bull_call_vertical":((0,"CE",1),(200,"CE",-1)),
    "bear_put_vertical":((0,"PE",1),(-200,"PE",-1)),
    "call_butterfly":((-200,"CE",1),(0,"CE",-2),(200,"CE",1)),
    "put_butterfly":((-200,"PE",1),(0,"PE",-2),(200,"PE",1)),
    "risk_reversal":((200,"CE",1),(-200,"PE",-1)),
    "synthetic_forward":((0,"CE",1),(0,"PE",-1)),
}
# Per option leg per side: points + premium bps; futures notional bps.
# Scenario costs only, not historical fees or executable bid/ask.
COSTS={"gross":(0.,0.,0.),"low":(.25,10.,1.),"base":(1.,25.,2.),"double":(2.,50.,4.),"stress":(4.,100.,8.)}
NAN=float("nan")

def check_md5(path,expected):
    with open(path,"rb") as f:
        digest=hashlib.file_digest(f,"md5").hexdigest()
    if digest!=expected:raise ValueError("Published archive checksum mismatch")

@lru_cache(maxsize=10000)
def symbol_key(symbol):
    s=str(symbol).upper().replace(" ","")
    m=re.fullmatch(r"(CE|PE)(\d+)",s)
    if m:return int(m[2]),m[1],None
    m=re.fullmatch(r"NIFTY(?:(\d{1,2}[A-Z]{3}\d{2}))?(\d+)(CE|PE)",s)
    if not m:raise ValueError("Unrecognized option symbol "+s)
    return int(m[2]),m[3],datetime.strptime(m[1],"%d%b%y").date() if m[1] else None

def bar(parts,require_volume):
    # 8 and 9 fields are observed in different files. Ignore final OI field.
    if len(parts) not in (8,9):return None
    try:a=tuple(map(float,parts[3:8]))
    except ValueError:return None
    o,h,l,c,v=a
    if not all(map(math.isfinite,a)) or min(o,h,l,c)<=0 or v<0 or (require_volume and v<=0) or h<max(o,l,c) or l>min(o,h,c):return None
    return a

def read_under(path):
    check_md5(path,UNDER_MD5)
    groups=defaultdict(dict)
    with zipfile.ZipFile(path) as outer:
        for y in YEARS:
            with zipfile.ZipFile(io.BytesIO(outer.read(f"Nifty spot and futures data/{y}.zip"))) as sub:
                for sym in ("NIFTY","NIFTY_F1"):
                    with sub.open(f"{y}/{sym}.csv") as raw:
                        reader=csv.reader(io.TextIOWrapper(raw,encoding="utf-8-sig"))
                        for p in reader:
                            if len(p)<3 or p[0]!=sym:raise ValueError("Unexpected underlier row")
                            if not p[1].startswith(str(y)+"/"):raise ValueError("Unexpected underlier year")
                            if p[2] not in TIMES:continue
                            d=date.fromisoformat(p[1].replace("/","-"))
                            g=groups[d,sym]
                            g[p[2]]=None if p[2] in g else bar(p,False)
    return groups

def schedule(groups):
    dates=sorted(set(d for d,_ in groups))
    result=[]
    def mark(d,sym,t):
        return groups.get((d,sym),{}).get(t)
    def fmark(d,t):
        r=mark(d,"NIFTY_F1",t)
        return r[0] if r is not None and r[4]>0 else NAN
    for j,d in enumerate(dates):
        if not 3<=d.day<=20:continue
        for t in ORIGINS:
            i=FULL_TIME.index(t)
            s=[mark(d,"NIFTY",u) for u in FULL_TIME[:i+1]]
            f=[mark(d,"NIFTY_F1",u) for u in FULL_TIME[:i+1]]
            if any(a is None for a in s+f):continue
            spot=s[-1][3];F=f[-1][3];K=int(math.floor(spot/100+.5)*100)
            ret=math.log(spot/s[0][0]);rv=math.sqrt(sum(math.log(b[3]/a[3])**2 for a,b in zip(s,s[1:])))
            basis=math.log(F/spot)-math.log(f[0][0]/s[0][0])
            modes=[("intraday_"+t,d,FULL_TIME[i+2],d,"15:25")]
            if t=="15:15" and j+1<len(dates):
                nd=dates[j+1]
                if nd.year==d.year and nd.month==d.month and nd.day<=20 and (nd-d).days<=4:
                    modes.extend((("overnight",d,"15:17",nd,"09:18"),("next_day",nd,"09:20",nd,"15:25")))
            for mode,ed,et,xd,xt in modes:
                result.append(dict(date=d,mode=mode,origin_time=t,entry_date=ed,entry_time=et,exit_date=xd,exit_time=xt,
                    month=(d.year,d.month),k=K,spot=spot,forward=F,entry_f=fmark(ed,et),exit_f=fmark(xd,xt),
                    ret=ret,rv=rv,basis=basis))
    return result

def source_marks(path,origins,progress=None):
    check_md5(path,OPTION_MD5)
    wanted=defaultdict(set)
    for r in origins:
        w=wanted[r["month"]]
        for legs in PACKAGES.values():
            for shift,side,_ in legs:
                for d,t in ((r["date"],r["origin_time"]),(r["entry_date"],r["entry_time"]),(r["exit_date"],r["exit_time"])):
                    w.add((d.strftime("%Y/%m/%d"),t,r["k"]+shift,side))
    marks={};invalid=set();expiries=defaultdict(set);warnings=[];monthly={}
    def scan(folder,month):
        by_contract=defaultdict(set)
        for d,t,k,s in wanted[month]:by_contract[k,s].add((d,t))
        for file in folder.namelist():
            if not file.lower().endswith((".txt",".csv")):continue
            k,s,explicit=symbol_key(Path(file).stem)
            if explicit is not None and (explicit.year,explicit.month)!=month:
                warnings.append([str(month),file,"expiry_month_mismatch"]);continue
            if explicit is not None:expiries[month].add(explicit)
            keys=by_contract.get((k,s))
            if not keys:continue
            with folder.open(file) as raw:
                for p in csv.reader(io.TextIOWrapper(raw,encoding="utf-8-sig")):
                    if len(p)<3 or (p[1],p[2]) not in keys:continue
                    key=(month,p[1],p[2],k,s)
                    try:sk,ss,se=symbol_key(p[0]);valid=(sk,ss)==(k,s) and (explicit is None or se==explicit)
                    except ValueError:valid=False
                    a=bar(p,True) if valid else None
                    if a is None or key in marks or key in invalid:
                        invalid.add(key);marks.pop(key,None);continue
                    marks[key]=(a[0],a[3])
    with zipfile.ZipFile(path) as outer:
        for yf in outer.namelist():
            year=int(re.search(r"(20\d{2})\.zip$",yf)[1])
            if year not in YEARS:raise ValueError("Unexpected source year")
            with zipfile.ZipFile(io.BytesIO(outer.read(yf))) as yz:
                for f in yz.namelist():
                    month=(year,MONTHS[Path(f).stem.split()[0].lower()])
                    start=len(marks)
                    with zipfile.ZipFile(io.BytesIO(yz.read(f))) as mz:
                        inner=[n for n in mz.namelist() if n.lower().endswith(".zip") and "CSV" in n.upper()]
                        if inner:
                            if len(inner)!=1:raise ValueError("Multiple CSV copies")
                            match=re.search(r"to\s+(\d{2}-\d{2}-\d{2})",inner[0],re.I)
                            if match:expiries[month].add(datetime.strptime(match[1],"%d-%m-%y").date())
                            with zipfile.ZipFile(io.BytesIO(mz.read(inner[0]))) as cz:scan(cz,month)
                        else:scan(mz,month)
                    monthly[str(month)]={"requested":len(wanted[month]),"matched_before_identity_check":len(marks)-start}
                    if progress:progress(month,len(marks))
    mixed={m for m,v in expiries.items() if len(v)>1 or any((e.year,e.month)!=m for e in v)}
    for key in list(marks):
        if key[0] in mixed:del marks[key]
    return marks,dict(requested_keys=sum(map(len,wanted.values())),matched=len(marks),ambiguous_or_invalid=len(invalid),
        mixed_expiry_months=[str(m) for m in sorted(mixed)],source_warnings=warnings,monthly=monthly,
        expiry_labels={str(m):[d.isoformat() for d in sorted(v)] for m,v in expiries.items()}),expiries

def cdf(x):return .5*math.erfc(-x/math.sqrt(2))

def black_delta(price,F,K,T,side):
    if not math.isfinite(price+F+K+T) or min(price,F,K,T)<=0:return NAN
    w=1 if side=="CE" else -1
    def objective(sig):
        d1=(math.log(F/K)+.5*sig*sig*T)/(sig*math.sqrt(T))
        return w*(F*cdf(w*d1)-K*cdf(w*(d1-sig*math.sqrt(T))))-price
    lo,hi=.001,5.
    if objective(lo)*objective(hi)>=0:return NAN
    for _ in range(45):
        mid=(hi+lo)/2
        if objective(mid)>0:hi=mid
        else:lo=mid
    sig=(hi+lo)/2
    return w*cdf(w*(math.log(F/K)+.5*sig*sig*T)/(sig*math.sqrt(T)))

def episodes(origins,marks,expiries):
    for r in origins:
        d=r["date"];month=r["month"];k0=r["k"];labels=expiries.get(month,set())
        expiry=next(iter(labels)) if len(labels)==1 else None
        # Actual folder expiry if provided. Unlabeled DEVELOPMENT months use approximate last Thursday.
        # For validation never invent an expiry for the hedged arm.
        if expiry is None and d.year<=2018 and not labels:
            day=max(a for a in range(1,calendar.monthrange(*month)[1]+1) if calendar.weekday(*month,a)==3)
            expiry=date(*month,day)
        T=(expiry-d).days/365 if expiry is not None else NAN
        def lookup(dd,t,k,side,field):
            val=marks.get((month,dd.strftime("%Y/%m/%d"),t,k,side))
            return NAN if val is None else val[field]
        legs_cache={}
        for family,legs in PACKAGES.items():
            a=[];delta=0.
            for off,side,w in legs:
                k=k0+off
                if (k,side) not in legs_cache:
                    start=lookup(d,r["origin_time"],k,side,1)
                    en=lookup(r["entry_date"],r["entry_time"],k,side,0)
                    ex=lookup(r["exit_date"],r["exit_time"],k,side,0)
                    legs_cache[k,side]=(start,en,ex,black_delta(start,r["forward"],k,T,side))
                start,en,ex,dl=legs_cache[k,side]
                a.append((w,start,en,ex));delta+=w*dl
            available=all(math.isfinite(x[1]) for x in a)
            complete=available and all(math.isfinite(x[2]+x[3]) for x in a)
            for hedged in (False,True):
                hedge=-delta if hedged else 0.
                ok=complete and math.isfinite(hedge) and (not hedged or math.isfinite(r["entry_f"]+r["exit_f"]))
                gross=sum(w*(ex-en) for w,_,en,ex in a) if ok else NAN
                turn=sum(abs(w)*(en+ex) for w,_,en,ex in a) if ok else NAN
                if ok and hedged:gross+=hedge*(r["exit_f"]-r["entry_f"])
                fturn=abs(hedge)*(r["entry_f"]+r["exit_f"]) if ok and hedged else 0.
                scale=1e4/r["spot"]
                row=dict(date=d,family=family,mode=r["mode"],hedged=hedged,origin_available=available,gross=gross*scale,
                   ret=r["ret"],rv=r["rv"],basis=r["basis"],premium=sum(abs(w)*p for w,p,_,_ in a)/r["spot"] if available else NAN)
                for c,(pts,obp,fbp) in COSTS.items():
                    fee=2*pts*sum(abs(x[0]) for x in a)+obp/1e4*turn+fbp/1e4*fturn if ok else NAN
                    row["cost_"+c]=fee*scale
                yield row

def quantile(values,q):
    a=sorted(values);i=(len(a)-1)*q;l=math.floor(i);h=math.ceil(i)
    return a[l]+(i-l)*(a[h]-a[l])

def sign(x):return (x>0)-(x<0) if math.isfinite(x) else NAN

def stats(xs):
    a=[x for x in xs if math.isfinite(x)]
    if not a:return {"n":0}
    return dict(n=len(a),mean=mean(a),win_fraction=sum(x>0 for x in a)/len(a),worst=min(a),
        tail5_mean=mean(sorted(a)[:max(1,math.ceil(.05*len(a)))]))

def hac_lower(values,lag,critical):
    """Newey-West mean lower bound with missing dates retained as zero influence,
    NOT zero outcomes. Normal approximation, exploratory, Bonferroni critical.
    """
    n=sum(math.isfinite(v) for v in values)
    if n<30:return None
    mu=sum(v for v in values if math.isfinite(v))/n
    z=[v-mu if math.isfinite(v) else 0. for v in values]
    ss=sum(v*v for v in z)
    for l in range(1,lag+1):
        ss+=2*(1-l/(lag+1))*sum(a*b for a,b in zip(z[l:],z[:-l]))
    se=math.sqrt(max(0.,ss))/n
    return mu-critical*se if se>1e-12 else None

def rules(g):
    """Fixed development quantiles. Entry/exit availability not used for signal."""
    q={}
    for key in ("rv","premium","absret"):
        x=[abs(r["ret"]) if key=="absret" else r[key] for r in g if r["date"].year<=2018 and r["origin_available"]]
        x=[v for v in x if math.isfinite(v)]
        if len(x)>=20:q[key]=(quantile(x,.25),quantile(x,.75))
    names=["long","short","cash","underlying_momentum","underlying_reversal","basis_follow","basis_fade"]
    names.extend(f"{k}_{n}_{side}" for k in q for n in ("low","high") for side in ("long","short"))
    def direction(row,name):
        if name=="long":return 1
        if name=="short":return -1
        if name=="cash":return 0
        if name=="underlying_momentum":return sign(row["ret"])
        if name=="underlying_reversal":return -sign(row["ret"])
        if name=="basis_follow":return sign(row["basis"])
        if name=="basis_fade":return -sign(row["basis"])
        k,n,side=name.split("_");x=abs(row["ret"]) if k=="absret" else row[k]
        if not math.isfinite(x):return NAN
        active=x<=q[k][0] if n=="low" else x>=q[k][1]
        return (1 if side=="long" else -1) if active else 0
    return [(name,[direction(r,name) for r in g]) for name in names]

def tournament(episode_rows,session_grid=None):
    groups=defaultdict(list)
    for r in episode_rows:groups[r["family"],r["mode"],r["hedged"]].append(r)
    dates=sorted(d for d in (session_grid if session_grid is not None else {r["date"] for r in episode_rows}) if d.year>=2019)
    results=[];comparisons=[]
    for (fam,mode,hedged),g in groups.items():
        g.sort(key=lambda r:r["date"])
        for name,directions in rules(g):
            val=[(r,d) for r,d in zip(g,directions) if r["date"].year>=2019]
            ok=[(r,d) for r,d in val if r["origin_available"] and math.isfinite(d+r["gross"])]
            if not ok:continue
            # Include deliberate abstention as zero. Missing outcomes remain absent.
            row=dict(family=fam,mode=mode,hedged=hedged,rule=name,scheduled=len(val),origin_available=sum(r["origin_available"] for r,d in val),
                paired=len(ok),active=sum(d!=0 for r,d in ok),net={},year_base={},paired_comparisons={})
            for cost in COSTS:
                net=[d*r["gross"]-abs(d)*r["cost_"+cost] for r,d in ok]
                row["net"][cost]=stats(net)
                if cost=="base":
                    row["year_base"]={str(y):stats(v for (r,d),v in zip(ok,net) if r["date"].year==y) for y in (2019,2020)}
                    baselines=(("cash",0),) if name in ("long","short") else (("cash",0),("long",1),("short",-1))
                    if name!="cash":
                        for bn,bd in baselines:
                            delta={r["date"]:(d-bd)*r["gross"]-(abs(d)-abs(bd))*r["cost_base"] for r,d in ok}
                            row["paired_comparisons"][bn]=stats(delta.values())
                            comparisons.append((row,bn,[delta.get(t,NAN) for t in dates]))
            results.append(row)
    # Count every comparison and every sensitivity even when insufficient data.
    m=max(1,len(comparisons)*3);critical=NormalDist().inv_cdf(1-.05/m)
    for row,bn,values in comparisons:
        for lag in (5,10,20):
            row.setdefault("simultaneous_lower_base",{}).setdefault(str(lag),{})[bn]=hac_lower(values,lag,critical)
    return results,dict(comparisons=len(comparisons),lag_grid=[5,10,20],bonferroni_tests=m,critical=critical,
        method="One-sided normal HAC with Bonferroni across all comparisons and lags; approximate and exploratory, not confirmatory.")
