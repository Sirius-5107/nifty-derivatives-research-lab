"""Causal implied/physical variance forecasting; no trades or fills."""
from dataclasses import dataclass
import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from scipy.special import logsumexp
from .implied import implied_volatility
from .market_data import discount, external_forward
from .research_stats import moving_block_mean
from .variance import future_realized

HORIZON=20
SESSIONS=252
TARGET_DAYS=365*HORIZON/SESSIONS


def causal_ewma(returns, warmup=20, decay=.94):
    """Annual variance, initialized from observed contiguous prefix, reset at gaps."""
    r=np.asarray(returns,float)
    if r.ndim!=1 or np.isinf(r).any() or warmup<1 or not 0<decay<1:
        raise ValueError('Invalid returns or EWMA settings')
    out=np.full(len(r),np.nan); past=[]; var=None
    for i,x in enumerate(r):
        if not np.isfinite(x):
            past=[];var=None;continue
        if var is None:
            past.append(x*x)
            if len(past)<warmup:continue
            var=max(np.mean(past),1e-12)
        else:var=max(decay*var+(1-decay)*x*x,1e-12)
        out[i]=SESSIONS*var
    return out


def atm_variance(group,F,T,D,max_log_distance=.03):
    """Interpolate neighboring valid OTM total variances to log-moneyness zero."""
    if min(F,T,D)<=0 or not np.isfinite([F,T,D]).all():raise ValueError('Invalid input')
    x=group.copy();x['k']=np.log(x.strike/F)
    x=x.loc[x.k.abs().le(max_log_distance)]
    def first(rows):
        for m in rows.itertuples():
            result=implied_volatility(m.close,F,m.strike,T,D,m.option_type)
            if result.status=='ok':return float(m.k),float(result.volatility**2*T)
        return None
    exact=first(x.loc[x.k.abs().le(1e-12)].sort_values('option_type'))
    if exact is not None:return exact[1]/T
    left=first(x.loc[(x.k<0)&x.option_type.eq('PE')].sort_values('k',ascending=False))
    right=first(x.loc[(x.k>0)&x.option_type.eq('CE')].sort_values('k'))
    if left is None or right is None:return None
    return float(np.interp(0,[left[0],right[0]],[left[1],right[1]])/T)


def constant_maturity(group,date,rates,futures,target_days=TARGET_DAYS):
    """Fixed-horizon annualized ATM implied variance proxy, with no extrapolation.

    All qualifying option marks are available on date; neither future prices nor
    target realized variance are consulted. EOD forwards/marks may be asynchronous.
    """
    result={'iv_status':'no_valid_bracket','iv_variance_annual':None,'lower_dte':None,
            'upper_dte':None,'lower_forward':None,'upper_forward':None,'term_decreasing':None}
    if date not in rates.index:result['iv_status']='no_rate';return result
    attempts=[]
    for expiry,g in group.groupby('expiry'):
        days=(expiry-date).days
        if not 7<=days<=90:continue
        D=discount(rates,date,days)
        if D is None:continue
        pairs=g.pivot(index='strike',columns='option_type',values='close').dropna() if g.option_type.nunique()==2 else None
        if pairs is None or len(pairs)<3:continue
        F=external_forward(futures,date,expiry);source='futures'
        if F is None:
            source='parity';values=pairs.index.to_numpy(float)+(pairs.CE-pairs.PE).to_numpy()/D
            F=float(np.median(values))
            if not np.isfinite(F) or F<=0 or np.median(abs(values-F))/F>.003:continue
        attempts.append((days,g,F,D,source))
    lower=sorted((a for a in attempts if a[0]<=target_days),key=lambda a:-a[0]);upper=sorted((a for a in attempts if a[0]>=target_days),key=lambda a:a[0])
    def nearest(seq):
        for d,g,F,D,source in seq:
            v=atm_variance(g,F,d/365,D)
            if v is not None and np.isfinite(v) and v>0:return d,v,source
        return None
    lo,hi=nearest(lower),nearest(upper)
    if lo is None or hi is None:return result
    ld,lv,ls=lo;hd,hv,hs=hi
    v=lv if ld==hd else float(np.interp(target_days,[ld,hd],[lv*ld,hv*hd])/target_days)
    result.update(iv_status='ok',iv_variance_annual=v,lower_dte=ld,upper_dte=hd,
                  lower_forward=ls,upper_forward=hs,term_decreasing=bool(hv*hd<lv*ld))
    return result


def observation_grid(dates,returns,h=HORIZON):
    dates=pd.DatetimeIndex(dates)
    if dates.has_duplicates or not dates.is_monotonic_increasing or (dates.year>2024).any():raise ValueError('Invalid/sealed session grid')
    if len(dates)!=len(returns):raise ValueError('Return/calendar mismatch')
    split=np.where(dates.year<=2021,'development','validation')
    target=pd.Series(dates).shift(-h);y=future_realized(returns,h=h)*SESSIONS
    cross=target.isna().to_numpy() | ((dates.year<=2021)&(target.dt.year.to_numpy()>2021))
    y[cross]=np.nan
    # Weekly first known session. Missing first-day mark does not move schedule.
    weeks=dates.to_period('W-SUN');selected=~weeks.duplicated()
    return pd.DataFrame({'date':dates,'target_date':target,'weekly_selected':selected,'split':split,
                         'realized_variance_annual':y,'ewma_variance_annual':causal_ewma(returns)})


@dataclass(frozen=True)
class GapFit:
    intercept: float
    slope: float
    calibrated_intercept: float
    n: int
    def predict(self,ewma,iv):
        e=np.asarray(ewma,float);q=np.asarray(iv,float)
        with np.errstate(invalid='ignore',divide='ignore',over='ignore'):
            base=e*np.exp(self.calibrated_intercept)
            gap=e*np.exp(self.intercept+self.slope*np.log(q/e))
        return base,gap


def fit_gap(y,ewma,iv):
    """Profile QLIKE intercept, slope bounded a priori [-5,5]. Fit development only."""
    y,e,q=map(lambda a:np.asarray(a,float),(y,ewma,iv))
    if y.shape!=e.shape or y.shape!=q.shape or y.ndim!=1:raise ValueError('Shape mismatch')
    keep=np.isfinite(y)&np.isfinite(e)&np.isfinite(q)&(y>=0)&(e>0)&(q>0)
    y,e,q=y[keep],e[keep],q[keep]
    if len(y)<30 or np.sum(y)<=0:raise ValueError('Insufficient development sample')
    z=np.log(q/e);rel=y/e
    logr=np.full(len(y),-np.inf);positive=rel>0;logr[positive]=np.log(rel[positive])
    def intercept(beta):return logsumexp(logr-beta*z)-np.log(len(y))
    def loss(beta):return intercept(beta)+beta*np.mean(z) # target/forecast term profiles to 1
    f=minimize_scalar(loss,bounds=(-5,5),method='bounded',options={'xatol':1e-10})
    if not f.success or not np.isfinite(f.fun):raise ValueError('Gap calibration failed')
    return GapFit(float(intercept(f.x)),float(f.x),float(intercept(0)),len(y))


FORECASTS=('iv_variance_annual','ewma_variance_annual','calibrated_ewma','gap_forecast')


def score(frame,weekly=True):
    """Matched forecasts and date-block descriptive uncertainty; retain holes."""
    x=frame.loc[frame.weekly_selected] if weekly else frame
    x=x.sort_values('date').copy()
    if weekly and len(x):
        # Leave wholly missing weeks as holes, even if absent from source calendar.
        x=x.set_index(pd.DatetimeIndex(x.date).to_period('W-SUN')).reindex(pd.period_range(x.date.min(),x.date.max(),freq='W-SUN'))
    y=x.realized_variance_annual.to_numpy(float)
    preds={m:x[m].to_numpy(float) for m in FORECASTS}
    target_ok=np.isfinite(y)&(y>=0)
    keep=target_ok.copy()
    for p in preds.values():keep&=np.isfinite(p)&(p>0)
    out={'grid_slots':len(x),'eligible_realized_targets':int(target_ok.sum()),'common_targets':int(keep.sum()),
         'availability':{m:int((target_ok&np.isfinite(p)&(p>0)).sum()) for m,p in preds.items()},'metrics':{},'paired_gap_minus_calibrated_ewma':{}}
    if not keep.any():return out
    loss={}
    for m,p in preds.items():
        a=p[keep];b=y[keep];loss[m]=np.log(a)+b/a;err=a-b
        out['metrics'][m]={'qlike':float(np.mean(loss[m])),'rmse_annual_variance':float(np.sqrt(np.mean(err**2))),
                           'mae_annual_variance':float(np.mean(abs(err))),'mean_bias_annual_variance':float(np.mean(err))}
    delta=np.full(len(y),np.nan);delta[keep]=loss['gap_forecast']-loss['calibrated_ewma']
    blocks=(4,8,12) if weekly else (20,40,60)
    out['paired_gap_minus_calibrated_ewma']={str(b):moving_block_mean(delta,b) for b in blocks}
    out['paired_gap_minus_controls']={}
    for benchmark in ('iv_variance_annual','ewma_variance_annual','calibrated_ewma'):
        diff=np.full(len(y),np.nan);diff[keep]=loss['gap_forecast']-loss[benchmark]
        out['paired_gap_minus_controls'][benchmark]={str(b):moving_block_mean(diff,b) for b in blocks}
    return out
