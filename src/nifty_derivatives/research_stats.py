"""Paired exploratory inference for option marks and daily variance forecasts.

Mean price-loss differences use date-cluster weighting. Variance uses QLIKE,
paired by session. Moving-block percentile intervals are descriptive, not
confirmatory hypothesis tests. Missing grid slots are retained.
"""
import numpy as np
import pandas as pd

PRICE_MODELS=("atm","quadratic","ssvi","essvi","lattice","heston","bates")
VARIANCE_MODELS=("rolling20","rolling60","ewma94","garch11","kalman_logsv","particle_logsv")

def moving_block_mean(values, block_length, *, repetitions=3000, seed=5107, min_observations=8):
    """Resample contiguous windows from the ordered grid; keep NaNs as holes.

    Non-circular blocks avoid treating endpoints as adjacent. Date/sample
    boundary bias and few effective blocks remain limitations.
    """
    x=np.asarray(values,dtype=float)
    if x.ndim!=1 or np.isinf(x).any():raise ValueError("Expected finite-or-NaN vector")
    if not isinstance(block_length,(int,np.integer)) or block_length<1 or repetitions<1 or min_observations<2:
        raise ValueError("Invalid bootstrap settings")
    n=len(x);count=int(np.isfinite(x).sum())
    result={"mean":float(np.nanmean(x)) if count else None,"observations":count,
            "grid_length":n,"block_length":int(block_length),"repetitions_requested":repetitions,
            "repetitions_valid":0,"ci95":None,"status":"insufficient_observations"}
    if count<min_observations:return result
    if n<2*block_length:
        result["status"]="insufficient_blocks";return result
    rng=np.random.default_rng(seed);k=int(np.ceil(n/block_length));offsets=np.arange(block_length);draws=[]
    for i in range(0,repetitions,256):
        batch=min(256,repetitions-i)
        starts=rng.integers(0,n-block_length+1,size=(batch,k))
        idx=(starts[:,:,None]+offsets).reshape(batch,-1)[:,:n]
        vals=x[idx];c=np.isfinite(vals).sum(axis=1);s=np.nansum(vals,axis=1)
        draws.extend((s[c>0]/c[c>0]).tolist())
    result["repetitions_valid"]=len(draws)
    if len(draws)<.95*repetitions:
        result["status"]="insufficient_valid_bootstrap_draws";return result
    result["ci95"]=[float(v) for v in np.quantile(draws,[.025,.975])]
    result["status"]="sparse_descriptive" if count<20 or count/block_length<10 else "exploratory"
    return result

def _finite(series):
    return np.isfinite(np.asarray(series,dtype=float))

def _positive(series):
    v=np.asarray(series,dtype=float);return np.isfinite(v)&(v>0)

def _reduction(a,b):
    return float(1-a/b) if b>0 else None

def _check_dates(frame):
    dates=pd.to_datetime(frame.date,errors="raise").dt.normalize()
    if dates.isna().any() or (dates.dt.year>=2025).any():raise ValueError("Invalid or sealed final-year date")
    return dates

def _price_grid(diff,dates,frequency):
    unique=pd.DatetimeIndex(dates.unique()).sort_values()
    if frequency=="auto":
        for f in ("Q","M","W"):
            if not unique.to_period(f).duplicated().any():
                frequency=f;break
        else:frequency="observed_dates"
    if frequency=="observed_dates":
        return diff.reindex(unique).to_numpy(),frequency
    if unique.to_period(frequency).duplicated().any():raise ValueError("More than one sampled date per slot")
    slots=pd.period_range(unique.min().to_period(frequency),unique.max().to_period(frequency),freq=frequency)
    return diff.set_axis(diff.index.to_period(frequency)).reindex(slots).to_numpy(),frequency

def price_comparison(frame,model,benchmark,*,scope="pairwise",models=PRICE_MODELS,
                     blocks=(1,2,4),repetitions=3000,seed=5107,frequency="auto"):
    """Paired absolute price error on shared observations. Each date has equal weight."""
    if scope not in ("pairwise","common") or model==benchmark:raise ValueError("Invalid comparison")
    dates=_check_dates(frame);unique=pd.DatetimeIndex(dates.unique()).sort_values()
    observed=_finite(frame.observed);available=observed&_finite(frame[model]);base=observed&_finite(frame[benchmark])
    keep=available&base
    if scope=="common":
        for m in models:keep&=_finite(frame[m])
    n=int(keep.sum())
    out={"scope":scope,"targets":len(frame),"candidate_dates":len(unique),
         "model_available":int(available.sum()),"benchmark_available":int(base.sum()),"paired_targets":n,
         "paired_dates":int(dates[keep].nunique()),"paired_coverage":float(n/len(frame)) if len(frame) else None,
         "row_weighted_model_mae":None,"row_weighted_benchmark_mae":None,"row_weighted_relative_reduction":None,
         "date_weighted_model_mae":None,"date_weighted_benchmark_mae":None,"date_weighted_relative_reduction":None,
         "mean_daily_delta":None,"dates_better":0,"dates_equal":0,"dates_worse":0,"bootstrap_grid":None,"blocks":{}}
    if not n:return out
    y=frame.loc[keep,"observed"].to_numpy(float);a=abs(frame.loc[keep,model].to_numpy(float)-y)
    b=abs(frame.loc[keep,benchmark].to_numpy(float)-y)
    daily=pd.DataFrame({"date":dates[keep].to_numpy(),"a":a,"b":b}).groupby("date").mean()
    diff=daily.a-daily.b;grid,freq=_price_grid(diff,dates,frequency)
    ra,rb=float(a.mean()),float(b.mean());da,db=float(daily.a.mean()),float(daily.b.mean())
    out.update(row_weighted_model_mae=ra,row_weighted_benchmark_mae=rb,row_weighted_relative_reduction=_reduction(ra,rb),
               date_weighted_model_mae=da,date_weighted_benchmark_mae=db,date_weighted_relative_reduction=_reduction(da,db),
               mean_daily_delta=float(diff.mean()),dates_better=int((diff < -1e-12).sum()),
               dates_equal=int((abs(diff)<=1e-12).sum()),dates_worse=int((diff>1e-12).sum()),bootstrap_grid=freq,
               blocks={str(L):moving_block_mean(grid,L,repetitions=repetitions,seed=seed) for L in blocks})
    return out

def variance_comparison(frame,model,benchmark="ewma94",*,scope="common",models=VARIANCE_MODELS,
                        blocks=(10,20,40),repetitions=3000,seed=5107):
    """QLIKE comparison on paired next-squared-return observations.

    Caller supplies the complete validation session grid, not a filtered set
    of common forecasts. No gap compression or forward fill.
    """
    if scope not in ("pairwise","common") or model==benchmark:raise ValueError("Invalid comparison")
    frame=frame.sort_values("date");dates=_check_dates(frame)
    if dates.duplicated().any():raise ValueError("Duplicate variance session")
    y=np.asarray(frame.next_squared_return,float);a=np.asarray(frame[model],float);b=np.asarray(frame[benchmark],float)
    outcome=np.isfinite(y)&(y>=0);available=outcome&_positive(a);base=outcome&_positive(b);keep=available&base
    if scope=="common":
        for m in models:keep&=_positive(frame[m])
        if "common_validation" in frame:keep&=np.asarray(frame.common_validation,dtype=bool)
    n=int(keep.sum())
    out={"scope":scope,"session_grid":len(frame),"eligible_targets":int(outcome.sum()),
         "model_available":int(available.sum()),"benchmark_available":int(base.sum()),"paired_sessions":n,
         "paired_coverage":float(n/outcome.sum()) if outcome.any() else None,"model_qlike":None,"benchmark_qlike":None,
         "mean_paired_delta":None,"sessions_better":0,"sessions_equal":0,"sessions_worse":0,"blocks":{}}
    if not n:return out
    la=np.log(a[keep])+y[keep]/a[keep];lb=np.log(b[keep])+y[keep]/b[keep];diff=la-lb
    series=np.full(len(frame),np.nan);series[keep]=diff
    out.update(model_qlike=float(la.mean()),benchmark_qlike=float(lb.mean()),mean_paired_delta=float(diff.mean()),
               sessions_better=int((diff < -1e-12).sum()),sessions_equal=int((abs(diff)<=1e-12).sum()),
               sessions_worse=int((diff>1e-12).sum()),
               blocks={str(L):moving_block_mean(series,L,repetitions=repetitions,seed=seed) for L in blocks})
    return out
