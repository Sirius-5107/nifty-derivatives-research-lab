"""Causal constant-maturity IV shape observations and frozen forecast comparison.

Descriptive daily marks only. No option transactions or executable returns.
"""
import numpy as np
import pandas as pd
from .baseline import Mark, parity_forward
from .implied import implied_volatility
from .market_data import eligible, discount, external_forward
from .research_stats import moving_block_mean

K_NODES=(-.05,0.,.05)
MAX_K_GAP=.04
MAX_DTE_GAP=45
HORIZON=5


def weekly_windows(calendar, horizon=HORIZON):
    """First known session of each ISO week, with exact h-session endpoint.

    Cross-period windows are kept as missing outcomes; do not reschedule.
    """
    cal=pd.DatetimeIndex(calendar)
    if cal.empty or cal.has_duplicates or not cal.is_monotonic_increasing or cal.year.max()>2024 or cal.year.min()<2014:
        raise ValueError('Expected strictly increasing sealed 2014-24 calendar')
    week=cal.to_period('W-SUN')
    rows=[]
    for i,d in enumerate(cal):
        if i and week[i]==week[i-1]:continue
        end=cal[i+horizon] if i+horizon<len(cal) else pd.NaT
        period='development' if d.year<=2021 else 'validation'
        if pd.isna(end) or (end.year<=2021)!=(d.year<=2021):end=pd.NaT
        rows.append({'date':d,'target_date':end,'period':period})
    return pd.DataFrame(rows)


def interpolated_iv(x,values,target,max_gap=MAX_K_GAP):
    """Linear IV interpolation on two supported log-forward strikes only."""
    x=np.asarray(x,float);v=np.asarray(values,float)
    if len(x)!=len(v) or len(x)==0 or np.any(np.diff(x)<=0) or not np.isfinite(x).all():return np.nan
    j=int(np.searchsorted(x,target))
    if j<len(x) and np.isclose(x[j],target,rtol=0,atol=1e-12):return float(v[j]) if np.isfinite(v[j]) and v[j]>0 else np.nan
    if j==0 or j==len(x) or x[j]-x[j-1]>max_gap or not np.isfinite(v[j-1:j+1]).all() or min(v[j-1:j+1])<=0:return np.nan
    return float(np.interp(target,x[j-1:j+1],v[j-1:j+1]))


def expiry_nodes(g,F,T,D):
    """OTM strike bracket. Only invert endpoints selected before seeing IV.

    Require both wings for skew but allow ATM-only data for term structure.
    """
    g=g.loc[(g.option_type.eq('CE')&g.strike.ge(F)) | (g.option_type.eq('PE')&g.strike.lt(F))].sort_values('strike')
    k=np.log(g.strike.to_numpy(float)/F)
    values=np.full(len(g),np.nan)
    nodes={}
    needs=set()
    for target in K_NODES:
        j=int(np.searchsorted(k,target))
        if j<len(k) and np.isclose(k[j],target,rtol=0,atol=1e-12):needs.add(j)
        elif 0<j<len(k) and k[j]-k[j-1]<=MAX_K_GAP:needs.update((j-1,j))
    for j in needs:
        r=g.iloc[j]
        iv=implied_volatility(float(r.close),F,float(r.strike),T,D,r.option_type)
        if iv.status=='ok':values[j]=iv.volatility
    for target in K_NODES:nodes[target]=interpolated_iv(k,values,target)
    return nodes


def maturity_nodes(slices,target,keys,max_gap=MAX_DTE_GAP):
    """Same bracketing maturities for every requested node, using total variance.

    No maturity extrapolation; do not interpolate through unusable support.
    """
    choices=sorted((d,v,basis) for d,v,basis in slices if all(np.isfinite(v[k]) and v[k]>0 for k in keys))
    exact=[(d,v,b) for d,v,b in choices if d==target]
    if exact:return dict((k,exact[0][1][k]) for k in keys),exact[0][2]
    left=[r for r in choices if r[0]<target];right=[r for r in choices if r[0]>target]
    if not left or not right:return None,'missing_bracket'
    dl,vl,bl=left[-1];dr,vr,br=right[0]
    if dr-dl>max_gap:return None,'maturity_gap'
    w=(target-dl)/(dr-dl)
    return {k:float(np.sqrt(((1-w)*dl*vl[k]**2+w*dr*vr[k]**2)/target)) for k in keys},bl if bl==br else 'mixed'


def snapshot_shape(frame,date,rates,futures):
    """Use only date's eligible marks, lag-available discount and forward.

    Prefer eligible independent same-expiry future; otherwise same-day median
    parity with min five pairs and <=30bp MAD. No price or forward imputation.
    """
    x=eligible(frame)
    slices=[];failures=0
    for expiry,g in x.groupby('expiry'):
        days=(expiry-date).days
        if not 7<=days<=120:continue
        D=discount(rates,date,days)
        if D is None:continue
        if g.strike.nunique()<12:continue
        pair_count=g.groupby('strike').option_type.nunique().eq(2).sum()
        if pair_count<5:continue
        try:
            F=external_forward(futures,date,expiry)
            basis='future'
            if F is None:
                marks=tuple(Mark(float(r.strike),r.option_type,float(r.close)) for r in g.itertuples(index=False))
                f=parity_forward(marks,D,min_pairs=5)
                F=f.forward;basis='parity'
                if f.median_absolute_deviation/F>.003:raise ValueError('parity dispersion')
            nodes=expiry_nodes(g,F,days/365,D)
            slices.append((days,nodes,basis))
        except (ValueError,RuntimeError,FloatingPointError,OverflowError):failures+=1
    near,near_basis=maturity_nodes(slices,30,(0.,))
    far,far_basis=maturity_nodes(slices,60,(0.,))
    wing,wing_basis=maturity_nodes(slices,30,(-.05,.05))
    term=far[0.]-near[0.] if near is not None and far is not None else np.nan
    skew=wing[-.05]-wing[.05] if wing is not None else np.nan
    return {'skew':skew,'term':term,'skew_basis':wing_basis,'term_basis':near_basis+'|'+far_basis,
            'atm30':near[0.] if near is not None else np.nan,'atm60':far[0.] if far is not None else np.nan,
            'slice_count':len(slices),'slice_failures':failures}


def frozen_ar_forecast(frame,feature):
    """Train intercept/slope on development pairs; fixed validation predictions."""
    x=frame[feature].to_numpy(float);y=frame[feature+'_target'].to_numpy(float)
    development=frame.period.eq('development').to_numpy()&np.isfinite(x)&np.isfinite(y)
    if development.sum()<30:raise ValueError('Insufficient development pairs')
    xd,yd=x[development],y[development]
    a,b=np.linalg.lstsq(np.column_stack([np.ones(len(xd)),xd]),yd,rcond=None)[0]
    baseline=float(np.mean(yd))
    return {'n_development':int(development.sum()),'intercept':float(a),'slope':float(b),'dev_target_mean':baseline}, {'ar1':a+b*x,'persistence':x,'dev_mean':np.full(len(x),baseline)}


def shape_comparison(frame,feature):
    params,preds=frozen_ar_forecast(frame,feature)
    x=frame[feature].to_numpy(float);y=frame[feature+'_target'].to_numpy(float)
    validation=frame.period.eq('validation').to_numpy()
    common=validation&np.isfinite(x)&np.isfinite(y)
    result={'fit':params,'attempted_validation':int(validation.sum()),'available_validation_signal':int((validation&np.isfinite(x)).sum()),'paired_validation':int(common.sum()),'metrics':{},'paired':{},'by_year':{}}
    for name,p in preds.items():
        err=p[common]-y[common]
        direction=np.sign(p[common]-x[common]); actual=np.sign(y[common]-x[common]); active=direction!=0
        result['metrics'][name]={'mae_iv_points':float(np.mean(abs(err))*100) if len(err) else None,'rmse_iv_points':float(np.sqrt(np.mean(err**2))*100) if len(err) else None,
                                 'directional_predictions':int(active.sum()),'directional_abstentions':int((~active).sum()),
                                 'directional_accuracy_on_predictions':float(np.mean(direction[active]==actual[active])) if active.any() else None}
    for benchmark in ('persistence','dev_mean'):
        # preserve missing weekly slots, not filtered consecutive observations
        a=preds['ar1'];b=preds[benchmark]
        delta=np.where(common,(abs(a-y)-abs(b-y))*100,np.nan)[validation]
        squared=np.where(common,((a-y)**2-(b-y)**2)*10000,np.nan)[validation]
        result['paired'][benchmark]={'mae_delta_blocks':{str(n):moving_block_mean(delta,n) for n in (2,4,8)},'mse_delta_blocks':{str(n):moving_block_mean(squared,n) for n in (2,4,8)}}
    for yr in range(2022,2025):
        m=common&frame.date.dt.year.eq(yr).to_numpy()
        result['by_year'][str(yr)]={'n':int(m.sum()),**{name:float(np.mean(abs(p[m]-y[m]))*100) if m.any() else None for name,p in preds.items()}}
    for name,pred in preds.items():frame[feature+'_forecast_'+name]=np.where(validation&np.isfinite(x),pred,np.nan)
    return result
