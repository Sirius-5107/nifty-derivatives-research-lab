"""Cross-strike relative-value predictive statistics, not trade P&L.

Use the same target strike exclusion set at origin and endpoint: neither call
nor put at any held strike may contribute to the contemporaneous fitted smile.
The external forward and lagged discount factor are required independently.
"""
from dataclasses import dataclass
import numpy as np
import pandas as pd
from scipy.optimize import least_squares
from .black import black76, price_bounds
from .svi import SSVI
from .research_stats import moving_block_mean

HORIZONS=(1,5,10)
VEGA_FLOOR=.04  # Vega divided by discounted forward, per decimal IV.
K_MAX=.08


def batch_iv(price,F,K,T,D,kind):
    """Bounded vector inversion; no clipping invalid marks to a price bound."""
    price=np.asarray(price,float);K=np.asarray(K,float);kind=np.asarray(kind)
    low,high=price_bounds(F,K,T,D,kind)
    tol=np.maximum(1e-12,32*np.finfo(float).eps*D*np.maximum(F,K))
    a=np.zeros_like(K);b=np.full_like(K,64.)  # total standard deviation
    valid=np.isfinite(price)&(price>low+tol)&(price<high-tol)
    for _ in range(48):
        mid=(a+b)/2
        below=black76(F,K,1.,mid,D,kind)<price
        a=np.where(below,mid,a);b=np.where(below,b,mid)
    return np.where(valid,(a+b)/(2*np.sqrt(T)),np.nan)


def enrich(g,F,T,D):
    x=g.copy();K=x.strike.to_numpy(float);side=x.option_type.to_numpy()
    x['k']=np.log(K/F)
    x['iv']=batch_iv(x.close.to_numpy(),F,K,T,D,side)
    w=x.iv.to_numpy()*np.sqrt(T)
    with np.errstate(invalid='ignore',divide='ignore'):
        d1=-x.k.to_numpy()/w+.5*w
        x['vega_fraction']=np.exp(-.5*d1*d1)*np.sqrt(T/(2*np.pi))
    x['otm']=np.where(K>=F,side=='CE',side=='PE')
    return x


def held_strikes(origin):
    """Deterministic rank-fold fixed on origin-listed eligible strikes."""
    return frozenset(sorted(set(origin.strike))[1::3])


def origin_targets(x,held):
    return x.loc[x.strike.isin(held)&x.otm&x.k.abs().le(K_MAX)&x.iv.notna()&x.vega_fraction.ge(VEGA_FLOOR)]


@dataclass(frozen=True)
class Training:
    F:float;T:float;D:float;K:np.ndarray;k:np.ndarray;price:np.ndarray;kind:np.ndarray;iv:np.ndarray


def training(x,F,T,D,held):
    g=x.loc[~x.strike.isin(held)&x.otm&x.k.abs().le(.25)&x.iv.notna()].sort_values('strike')
    if len(g)>41:g=g.iloc[np.unique(np.linspace(0,len(g)-1,41,dtype=int))]
    if len(g)<5:raise ValueError('training_coverage')
    return Training(F,T,D,g.strike.to_numpy(),g.k.to_numpy(),g.close.to_numpy(),g.option_type.to_numpy(),g.iv.to_numpy())


def quadratic_fit(s):
    def residual(coef):
        iv=np.exp(coef[0]+coef[1]*s.k+coef[2]*s.k*s.k)
        return (black76(s.F,s.K,s.T,iv,s.D,s.kind)-s.price)/(s.D*s.F)
    ans=least_squares(residual,[np.log(np.clip(s.iv[np.argmin(abs(s.k))],.00101,4.99)),0.,0.],
                      bounds=([np.log(.001),-10.,-25.],[np.log(5.),10.,25.]),loss='soft_l1',f_scale=.001,max_nfev=300)
    if not ans.success:raise ValueError('quadratic_fit')
    return ans.x


def ssvi_fit(slices):
    """Same constrained SSVI shape and price objective as Phase 2; vector IV preparation."""
    ss=sorted(slices,key=lambda s:s.T);times=tuple(s.T for s in ss)
    if len(ss)<2 or len(set(times))!=len(times):raise ValueError('ssvi_maturity_coverage')
    def model(x):return SSVI(times,tuple(np.cumsum(x[2:])),x[0],2*x[1]/np.sqrt(1+abs(x[0])))
    def residual(x):
        m=model(x)
        return np.concatenate([(black76(s.F,s.K,s.T,np.sqrt(m.total_variance(s.k,s.T)/s.T),s.D,s.kind)-s.price)/(s.D*s.F) for s in ss])
    initial=np.maximum.accumulate([s.iv[np.argmin(abs(s.k))]**2*s.T for s in ss]);increments=np.clip(np.diff(np.r_[0.,initial]),1e-8,2.9)
    bounds=([-.99,0.,1e-8]+[0.]*(len(ss)-1),[.99,.999]+[3.]*len(ss))
    best=None
    for rho,strength in ((-.5,.35),(.5,.35),(0.,.05)):
        fit=least_squares(residual,np.r_[rho,strength,increments],bounds=bounds,loss='soft_l1',f_scale=.001,max_nfev=300)
        if fit.success and (best is None or fit.cost<best.cost):best=fit
    if best is None:raise ValueError('ssvi_fit')
    return model(best.x)


def residual_values(target,s,quad,ssvi):
    """Contemporaneous market IV minus fitted IV (decimal vol), interior support."""
    k=target.k.to_numpy();iv=target.iv.to_numpy();ok=(k>=s.k.min())&(k<=s.k.max())&np.isfinite(iv)&(target.vega_fraction.to_numpy()>=VEGA_FLOOR)
    result={}
    q=np.exp(quad[0]+quad[1]*k+quad[2]*k*k)
    result['quadratic']=np.where(ok,iv-q,np.nan)
    result['ssvi']=np.where(ok,iv-np.sqrt(ssvi.total_variance(k,s.T)/s.T),np.nan) if ssvi is not None else np.full(len(k),np.nan)
    return result


def endpoints(grid,index,h):
    """Never bridge split boundaries or use the sealed year."""
    if index+h>=len(grid):return None
    a,b=grid[index],grid[index+h]
    if a.year>=2025 or b.year>=2025 or ((a.year<=2021)!=(b.year<=2021)):return None
    return b


def weekly_dates(grid):
    iso=grid.isocalendar()
    return grid[~pd.MultiIndex.from_arrays([iso.year,iso.week]).duplicated()]


def design(x,include_signal,model):
    k=x.k.to_numpy();d=x.dte.to_numpy()/30.;put=x.kind.eq('PE').to_numpy(float)
    cols=[np.ones(len(x)),k,abs(k),d,put]
    if include_signal:cols.append(x[f'{model}_t'].to_numpy())
    return np.column_stack(cols)


def analyze(obs,attempts):
    """Equal-date WLS train-only models, validation date-cluster scores, block CIs."""
    report={}
    for h in HORIZONS:
        dates=pd.DatetimeIndex(attempts.loc[(attempts.horizon==h)&(attempts.date.dt.year>=2022),'date'])
        for model in ('quadratic','ssvi'):
            rows=obs.loc[(obs.horizon==h)&obs[f'{model}_t'].notna()&obs[f'{model}_future'].notna()].copy()
            dev=rows.loc[rows.date.dt.year<=2021];val=rows.loc[rows.date.dt.year>=2022].copy()
            name=f'{model}/{h}'
            result={'development_rows':len(dev),'development_dates':dev.date.nunique(),'validation_rows':len(val),
                    'validation_dates':val.date.nunique(),'scheduled_validation_dates':len(dates)}
            report[name]=result
            if dev.date.nunique()<10 or val.empty:continue
            wt=1/np.sqrt(dev.groupby('date').date.transform('size').to_numpy());target=dev[f'{model}_future'].to_numpy()
            pred={};coef={}
            for arm,signal in (('carry_only',False),('carry_and_signal',True)):
                X=design(dev,signal,model);b=np.linalg.lstsq(X*wt[:,None],target*wt,rcond=None)[0]
                coef[arm]=b.tolist();pred[arm]=design(val,signal,model)@b
            y=val[f'{model}_future'].to_numpy();r=val[f'{model}_t'].to_numpy()
            pred.update(persistence=r,zero=np.zeros(len(val)))
            result['coefficients_development']=coef;result['signal_coefficient']=float(coef['carry_and_signal'][-1])
            metrics={}; loss={}
            for arm,p in pred.items():
                val['ae']=abs(y-p);val['se']=(y-p)**2
                daily=val.groupby('date')[['ae','se']].mean();loss[arm]=daily.ae
                metrics[arm]={'mae_vol_points':float(daily.ae.mean()*100),'rmse_vol_points':float(np.sqrt(daily.se.mean())*100)}
            result['metrics']=metrics
            result['paired_mae_difference_vol_points']={arm:{str(b):moving_block_mean(((loss['carry_and_signal']-loss[arm])*100).reindex(dates).to_numpy(),b) for b in (4,8,13)} for arm in ('carry_only','zero','persistence')}
            val['directional_convergence']=np.sign(r)*(r-y)*100
            val['abs_reduction']=(abs(r)-abs(y))*100;val['magnitude_narrowed']=(abs(y)<abs(r)).astype(float)
            val['baseline_signal_direction']=np.sign(r)*(y-pred['carry_only'])*100
            daily=val.groupby('date')[['directional_convergence','abs_reduction','magnitude_narrowed','baseline_signal_direction']].mean()
            result['convergence']=daily.mean().to_dict()
            result['convergence_block_ci']={key:moving_block_mean(daily[key].reindex(dates).to_numpy(),8) for key in daily}
            result['by_year']={str(yr):{'dates':len(g),'directional_convergence':float(g.directional_convergence.mean()),'magnitude_narrowed':float(g.magnitude_narrowed.mean())} for yr,g in daily.groupby(daily.index.year)}
    return report
