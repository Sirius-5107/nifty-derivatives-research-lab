"""Fixed broad cached-feature tournament. Not trading; no market-price input."""
import numpy as np
import pandas as pd
from .phase10_intraday import max_bootstrap,stats,gate

FAMILIES=("variance","atm","skew","term")
END_YEAR=2024
DEV_END=2021

def features(shape,var):
    from collections import Counter
    for frame, cols in ((shape,["atm30_target","skew_target","term_target"]),(var,["realized_variance_annual"])):
        d=pd.to_datetime(frame.date);t=pd.to_datetime(frame.target_date)
        if d.isna().any() or d.dt.year.gt(END_YEAR).any() or t.dt.year.gt(END_YEAR).any() or d.duplicated().any():
            raise ValueError("Bad/sealed input dates or duplicate origin")
        invalid=t.isna()|t.le(d)|(d.dt.year.le(DEV_END)!=t.dt.year.le(DEV_END))
        if (invalid&frame[cols].notna().any(axis=1)).any():raise ValueError("Invalid target or split")
    s=shape[["date","target_date","atm30","skew","term","atm30_target","skew_target","term_target"]].copy()
    s["date"]=pd.to_datetime(s.date);s["shape_target_date"]=pd.to_datetime(s.pop("target_date"))
    v=var[["date","target_date","iv_variance_annual","ewma_variance_annual","realized_variance_annual"]].copy()
    v["date"]=pd.to_datetime(v.date);v["var_target_date"]=pd.to_datetime(v.pop("target_date"))
    if set(v.date)!=set(s.date):raise ValueError("Feature origin calendars differ")
    x=s.merge(v,on="date",validate="one_to_one").sort_values("date").reset_index(drop=True)
    x["atm"]=100*x.atm30
    x["skew"]=100*x["skew"];x["term"]=100*x["term"]
    x["iv"]=1e4*x.iv_variance_annual;x["ewma"]=1e4*x.ewma_variance_annual
    x["gap"]=x.iv-x.ewma
    x["ratio"]=np.where(x.ewma>0,x.iv/x.ewma,np.nan)
    x["variance_proxy"]=x.iv-1e4*x.realized_variance_annual
    for k,original in (("atm","atm30"),("skew","skew"),("term","term")):
        x[k+"_proxy"]=100*x[original+"_target"]-x[k]
    return x

def causal_features(x):
    """Every statistic uses past origin values only; no future outcomes or fill."""
    out={}
    for k in ("atm","skew","term","iv","ewma","gap","ratio"):
        a=x[k].astype(float)
        roll=a.shift(1).rolling(52,min_periods=26)
        center=roll.mean();sd=roll.std()
        z=(a-center)/sd.where(sd>1e-12)
        past_med=roll.median()
        out[k]=dict(z=z.to_numpy(),mean=(a-center).to_numpy(),median=(a-past_med).to_numpy(),
                    momentum1=(a-a.shift(1)).to_numpy(),momentum4=(a-a.shift(4)).to_numpy(),
                    ewm=(a-a.shift(1).ewm(span=26,min_periods=13).mean()).to_numpy())
    return out

def rule_map(x,family):
    c=causal_features(x);out={}
    def add(n,d):out[n]=np.asarray(d,float)
    def pair(n,a):
        add(n+"_follow",np.sign(a));add(n+"_fade",-np.sign(a))
    own="gap" if family=="variance" else family
    for k,fc in c.items():
        # Broad cross-predictors; economically agnostic opposite signs
        # intentionally counted as separate hypotheses.
        for m in ("z","momentum1","momentum4"):
            pair(k+"_"+m,fc[m])
    for m in ("median","ewm"):pair(own+"_"+m,c[own][m])
    z=c[own]["z"];base=-np.sign(z) if family!="variance" else np.ones(len(x))
    for threshold in (.5,1.,1.5,2.):
        for m,signal in (("follow",np.sign(z)),("fade",-np.sign(z))):
            add(f"own_absz{threshold:g}_{m}",gate(signal,np.abs(z)>=threshold,np.isfinite(z)))
    ivz=c["iv"]["z"];skz=c["skew"]["z"];termz=c["term"]["z"]
    for k,a in (("iv",ivz),("skew",skz),("term",termz)):
        add(k+"_risk_high_gate",gate(base,a>1,np.isfinite(base+a)))
        add(k+"_risk_low_gate",gate(base,a<0,np.isfinite(base+a)))
    for k in ("skew","term","atm"):
        m=c[k]["z"];add(k+"_agreement_gate",gate(base,np.sign(m)==np.sign(base),np.isfinite(base+m)))
    allz=np.column_stack([c[k]["z"] for k in ("iv","skew","term")])
    complete=np.isfinite(allz).all(1);vote=np.sign(np.sign(allz).sum(1))
    add("cross_surface_vote",np.where(complete,vote,np.nan));add("cross_surface_anti_vote",np.where(complete,-vote,np.nan))
    add("odd_week_placebo",np.where(x.date.dt.isocalendar().week.to_numpy(dtype=int)%2,1.,-1.))
    add("month_mod3_placebo",np.where(x.date.dt.month%3==0,1.,-1.))
    if family=="variance":
        gap=x.gap.to_numpy(float);ratio=x.ratio.to_numpy(float)
        for q in (0.,25.,50.,100.):
            add(f"premium_gt_{q:g}",gate(np.ones(len(x)),gap>q,np.isfinite(gap)))
        add("premium_flip",np.sign(gap))
        for q in (1.,1.25,1.5):add(f"ratio_gt_{q:g}",gate(np.ones(len(x)),ratio>q,np.isfinite(ratio)))
    add("static_positive",np.ones(len(x)));add("static_negative",-np.ones(len(x)));add("cash",np.zeros(len(x)))
    return out

def run(x):
    val=x.date.dt.year.gt(DEV_END).to_numpy()
    result=[];diffs=[];loc=[]
    for k in FAMILIES:
        y=x[k+"_proxy"].to_numpy(float)
        for name,d in rule_map(x,k).items():
            known=val&np.isfinite(d+y)
            if not known.any():continue
            v=d*y;v[~known]=np.nan
            active=np.abs(d[known]);score=v[known]
            r={"family":k,"rule":name,"unit":"squared IV points" if k=="variance" else "IV points",
               "scheduled":int(val.sum()),"paired":int(known.sum()),"active":int(active.sum()),"proxy":stats(score),
               "per_active_proxy":float(score.sum()/active.sum()) if active.sum() else None,
               "year":{str(year):stats(v[x.date.dt.year.eq(year)]) for year in (2022,2023,2024)}}
            for b,base in (("cash",0),("static_positive",1),("static_negative",-1)):
                delta=np.where(known,(d-base)*y,np.nan)
                r["delta_"+b]=stats(delta[known])
                if name not in ("cash","static_positive","static_negative"):
                    diffs.append(delta[val]);loc.append((len(result),b))
            result.append(r)
    for block in (4,8,12):
        lower=max_bootstrap(np.column_stack(diffs),block=block,seed=1010)
        for (i,base),v in zip(loc,lower):
            result[i].setdefault("simultaneous_lower",{}).setdefault(str(block),{})[base]=float(v) if np.isfinite(v) else None
    return result
