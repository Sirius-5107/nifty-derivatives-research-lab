"""Pre-entry residual signal, exact same-contract delayed diagnostic."""
import numpy as np
import pandas as pd
from .phase10_intraday import gate,max_bootstrap,stats

KEY=["date","expiry","strike","kind"]
MODELS=("quadratic","ssvi")

def prepare(raw,h):
    if h not in (5,10):raise ValueError("Horizon")
    r=raw.copy()
    r["date"]=pd.to_datetime(r.date);r["target_date"]=pd.to_datetime(r.target_date)
    if r.date.isna().any() or r.date.dt.year.gt(2024).any() or r.target_date.dt.year.gt(2024).any():
        raise ValueError("Reserved/invalid date")
    outcomes=[m+"_future" for m in MODELS]
    invalid=r.target_date.isna()|r.target_date.le(r.date)|(r.date.dt.year.le(2021)!=r.target_date.dt.year.le(2021))
    if (invalid&r[outcomes].notna().any(axis=1)).any():raise ValueError("Invalid outcome chronology")
    orig=["k","dte","vega_fraction"]+[m+"_t" for m in MODELS]
    cols=KEY+["target_date"]+orig+outcomes
    a=r.loc[r.horizon.eq(1),cols];b=r.loc[r.horizon.eq(h),cols]
    f=a.merge(b,on=KEY,how="outer",suffixes=("_1","_h"),validate="one_to_one")
    both=f.target_date_1.notna()&f.target_date_h.notna()
    if (f.loc[both,"target_date_1"]>=f.loc[both,"target_date_h"]).any():raise ValueError("Invalid delay")
    for c in orig:
        a,b=f[c+"_1"],f[c+"_h"];valid=a.notna()&b.notna()
        if not np.allclose(a[valid],b[valid],rtol=1e-9,atol=1e-12):raise ValueError("Origin mismatch: "+c)
        f[c]=a.combine_first(b)
    for m in MODELS:
        f[m+"_move"]=100*(f[m+"_future_h"]-f[m+"_future_1"])
        f[m+"_origin"]=100*f[m+"_t"]
    return f

def rules(f,m):
    a=f[m+"_origin"].to_numpy(float);other=f[("ssvi" if m=="quadratic" else "quadratic")+"_origin"].to_numpy(float)
    d=-np.sign(a);known=np.isfinite(a);dev=f.date.dt.year.le(2021).to_numpy()
    train=np.abs(a[dev&known])
    out={"all_reversion":d,"all_continuation":-d,"static_long":np.where(known,1.,np.nan),"static_short":np.where(known,-1.,np.nan),"cash":np.where(known,0.,np.nan)}
    for quantile in (.5,.75,.9,.95):
        q=np.quantile(train,quantile)
        out[f"extreme_q{quantile:g}_revert"]=gate(d,np.abs(a)>=q,known)
        out[f"extreme_q{quantile:g}_continue"]=gate(-d,np.abs(a)>=q,known)
    same=np.sign(a)==np.sign(other);both=np.isfinite(a+other)
    out["both_model_agree"]=gate(d,same,both)
    out["model_disagreement"]=gate(d,~same,both)
    out["both_model_agree_strong"]=gate(d,same&(np.abs(a)>=np.quantile(train,.75)),both)
    out["model_average_reversion"]=np.where(both,-np.sign(a+other),np.nan)
    out["model_difference_fade"]=np.where(both,-np.sign(a-other),np.nan)
    for k in ("k","vega_fraction","dte"):
        v=np.abs(f[k].to_numpy(float));q=np.quantile(v[dev&np.isfinite(v)],[.25,.75])
        for name,mask in (("high",v>=q[1]),("low",v<=q[0])):
            out[f"{k}_{name}_revert"]=gate(d,mask,known&np.isfinite(v))
    for kind in ("CE","PE"):
        # Kind verified from cache; actual names inspected at runtime below.
        match=f.kind.astype(str).str.upper().isin([kind,"C" if kind=="CE" else "P","CALL" if kind=="CE" else "PUT"]).to_numpy()
        out[kind+"_revert"]=gate(d,match,known)
    # Origin percentile uses only observable cross-section, not later marks.
    ranks=f.assign(abs_r=np.abs(a)).groupby("date").abs_r.rank(pct=True).to_numpy()
    out["cross_section_top_quartile"]=gate(d,ranks>=.75,known&np.isfinite(ranks))
    out["odd_strike_placebo"]=np.where(known,np.where((f.strike.to_numpy()/50).astype(int)%2,1.,-1.),np.nan)
    return out

def run(raw,grid):
    result=[];diffs=[];loc=[]
    for h in (5,10):
        f=prepare(raw,h);val=f.date.dt.year.gt(2021).to_numpy()
        for model in MODELS:
            y=f[model+"_move"].to_numpy(float);origin=f[model+"_origin"].to_numpy(float)
            for name,d in rules(f,model).items():
                ok=val&np.isfinite(y+d)
                if not ok.any():continue
                v=d*y; active=np.abs(d)
                day=pd.Series(v[ok],index=f.date[ok]).groupby(level=0).mean().reindex(grid)
                r={"model":model,"horizon":h,"rule":name,"paired_contracts":int(ok.sum()),"active_contracts":int(active[ok].sum()),
                   "proxy":stats(day),"year":{str(yr):stats(day[day.index.year==yr]) for yr in (2022,2023,2024)}}
                for label,base in (("cash",np.zeros(len(f))),("all_reversion",-np.sign(origin)),("static_long",np.ones(len(f))),("static_short",-np.ones(len(f)))):
                    same=ok&np.isfinite(base)
                    delta=pd.Series(((d-base)*y)[same],index=f.date[same]).groupby(level=0).mean().reindex(grid)
                    r["delta_"+label]=stats(delta)
                    if name not in ("cash","all_reversion","static_long","static_short"):
                        diffs.append(delta.to_numpy());loc.append((len(result),label))
                result.append(r)
    for block in (4,8,12):
        low=max_bootstrap(np.column_stack(diffs),block=block,seed=1102)
        for (i,b),v in zip(loc,low):
            result[i].setdefault("simultaneous_lower",{}).setdefault(str(block),{})[b]=float(v) if np.isfinite(v) else None
    return result
