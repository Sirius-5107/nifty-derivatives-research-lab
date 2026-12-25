"""Causal variance estimators. Forecasts as of close t predict the next session.

All internal variances per session; public forecast multiplied by 252 when
used as annual physical-variance proxy. No identification with risk-neutral v0.
NaN input is an actual gap; filters reset, rolling windows require contiguous
observations. Fit model parameters ONLY on the caller's training prefix.
"""
from dataclasses import dataclass
import numpy as np
from scipy.optimize import minimize
from scipy.special import logsumexp

SESSIONS=252
LOG_CHI_MEAN=-1.2703628454614782
LOG_CHI_VAR=np.pi**2/2

def _returns(r):
    x=np.asarray(r,float)
    if x.ndim!=1 or np.isinf(x).any(): raise ValueError("Expected one-dimensional returns with actual NaN gaps")
    return x

def _train(r):
    r=_returns(r); valid=r[np.isfinite(r)]
    if len(valid)<100: raise ValueError("At least 100 training returns")
    v=float(np.mean(valid**2))
    if v<=0:raise ValueError("Degenerate training variance")
    return r,v

def rolling(r,window=20):
    r=_returns(r);out=np.full(len(r),np.nan)
    for i in range(window-1,len(r)):
        a=r[i-window+1:i+1]
        if np.isfinite(a).all():out[i]=max(np.mean(a*a),1e-12)
    return out

def ewma(r,initial,decay=.94):
    r=_returns(r)
    if not 0<decay<1 or not np.isfinite(initial) or initial<=0: raise ValueError("Invalid EWMA")
    v=initial;out=np.full(len(r),np.nan)
    for i,x in enumerate(r):
        if not np.isfinite(x):v=initial;continue
        v=decay*v+(1-decay)*x*x;out[i]=v
    return out

@dataclass(frozen=True)
class Garch:
    omega: float
    alpha: float
    beta: float
    initial: float
    def forecast(self,r):
        v=self.initial;out=np.full(len(r),np.nan)
        for i,x in enumerate(_returns(r)):
            if not np.isfinite(x):v=self.initial;continue
            v=self.omega+self.alpha*x*x+self.beta*v;out[i]=v
        return out

def fit_garch(r):
    r,v=_train(r)
    # Scale standardized returns for optimization, enforce alpha+beta<1.
    z=r/np.sqrt(v)
    def unpack(x): return x[0],x[1],(1-x[1])*x[2]
    def loss(x):
        w,a,b=unpack(x);h=1.;cost=0.
        for R in z:
            if not np.isfinite(R):h=1.;continue
            cost+=np.log(h)+R*R/h;h=w+a*R*R+b*h
        return .5*cost
    fits=[minimize(loss,start,method="L-BFGS-B",bounds=[(1e-6,2),(.0001,.9),(.0001,.999)],options={"maxiter":500})
          for start in ((.03,.08,.97),(.1,.15,.9),(.02,.05,.99))]
    ok=[f for f in fits if f.success and np.isfinite(f.fun)]
    if not ok:raise ValueError("GARCH optimizer failed")
    w,a,b=unpack(min(ok,key=lambda f:f.fun).x)
    return Garch(float(w*v),float(a),float(b),v)

@dataclass(frozen=True)
class LogSV:
    mean: float
    phi: float
    innovation: float  # state innovation standard deviation
    @property
    def stationary_variance(self):return self.innovation**2/(1-self.phi**2)

def fit_logsv(r):
    """Approximate Gaussian QMLE via log-squared-return Kalman likelihood.

    log variance AR(1), Gaussian return conditional on state. Log chi-square
    observation is not actually Gaussian; this is a quasi-likelihood.
    """
    r,v=_train(r); floor=1e-6*v
    z=np.log(np.maximum(r*r,floor))-LOG_CHI_MEAN
    def loss(x):
        mu,phi,sd=x;vv=sd*sd/(1-phi*phi);m=mu;p=vv;cost=0.
        for y in z:
            if not np.isfinite(y):m=mu;p=vv;continue
            e=y-m;s=p+LOG_CHI_VAR;cost+=.5*(np.log(s)+e*e/s)
            gain=p/s;m+=gain*e;p*=1-gain
            m=mu+phi*(m-mu);p=phi*phi*p+sd*sd
        return cost
    center=np.log(v)
    fs=[minimize(loss,[center,phi,sd],method="L-BFGS-B",bounds=[(center-4,center+4),(.01,.995),(.005,1.5)],options={"maxiter":500})
        for phi,sd in ((.9,.2),(.98,.1),(.5,.4))]
    ok=[f for f in fs if f.success and np.isfinite(f.fun)]
    if not ok:raise ValueError("LogSV optimizer failed")
    return LogSV(*map(float,min(ok,key=lambda f:f.fun).x))

def kalman_logsv(r,model,h=1):
    _horizon(h)
    r=_returns(r);mu,phi,sd=model.mean,model.phi,model.innovation;vv=model.stationary_variance
    out=np.full(len(r),np.nan);m=mu;p=vv;floor=1e-6*np.exp(mu+.5*vv)
    for i,x in enumerate(r):
        if not np.isfinite(x):m=mu;p=vv;continue
        y=np.log(max(x*x,floor))-LOG_CHI_MEAN
        gain=p/(p+LOG_CHI_VAR);m+=gain*(y-m);p*=1-gain
        m=mu+phi*(m-mu);p=phi*phi*p+sd*sd
        # Predicted state for t+1; propagate future conditional moments.
        nm,npv=m,p;total=0.
        for _ in range(h):
            total+=np.exp(nm+.5*npv)
            nm=mu+phi*(nm-mu);npv=phi*phi*npv+sd*sd
        out[i]=total/h
    return out

def particle_logsv(r,model,particles=2048,seed=5107,h=1):
    """Bootstrap particle filter with exact Gaussian return observation law.

    Predict state, update weights with observed return, produce next-session
    conditional mean variance; systematic resampling at ESS<N/2.
    No using future observations. Uniform innovation variance assumed.
    """
    _horizon(h)
    if particles<32:raise ValueError("Too few particles")
    r=_returns(r);mu,phi,sd=model.mean,model.phi,model.innovation;vv=model.stationary_variance
    rng=np.random.default_rng(seed);out=np.full(len(r),np.nan);ess=np.full(len(r),np.nan)
    def initial():return rng.normal(mu,np.sqrt(vv),particles),np.full(particles,-np.log(particles))
    x,logw=initial()
    for i,R in enumerate(r):
        if not np.isfinite(R):x,logw=initial();continue
        logw=logw-.5*(x+R*R*np.exp(-x));logw-=logsumexp(logw);w=np.exp(logw)
        ess[i]=1/np.sum(w*w)
        next_mean=mu+phi*(x-mu)
        # Integrate future log-normal transitions analytically per particle.
        nm=next_mean.copy();v=sd*sd;total=0.
        for _ in range(h):
            total+=np.sum(w*np.exp(nm+.5*v))
            nm=mu+phi*(nm-mu);v=phi*phi*v+sd*sd
        out[i]=total/h
        if ess[i]<particles/2:
            cdf=np.cumsum(w);cdf[-1]=1.
            idx=np.searchsorted(cdf,(rng.random()+np.arange(particles))/particles)
            next_mean=next_mean[idx];logw=np.full(particles,-np.log(particles))
        x=next_mean+sd*rng.standard_normal(particles)
    return out,ess

def _horizon(h):
    if not isinstance(h,(int,np.integer)) or isinstance(h,bool) or h<1:
        raise ValueError("Positive integer horizon required")

def future_realized(r,h=1):
    """Target only, never passed to a forecast. t+1 through t+h inclusive."""
    _horizon(h);r=_returns(r);out=np.full(len(r),np.nan)
    for i in range(len(r)-h):
        a=r[i+1:i+h+1]
        if np.isfinite(a).all():out[i]=np.mean(a*a)
    return out

def forecast_horizon(r,initial,garch,sv,h=1,seed=5107):
    """Average variance forecast across h future sessions, no future inputs.
    For nonlinear SV forecasts use expected state-dependent variance at horizon.
    Rolling/EWMA persistence is constant; GARCH mean-reverts to its unconditional
    variance. LogSV filters use a conditional state recursion.
    """
    _horizon(h)
    p,ess=particle_logsv(r,sv,seed=seed,h=h)
    g=garch.forecast(r)
    # E[v_(t+j)|F_t] = long-run variance + persistence^(j-1)*(v_(t+1)-long-run).
    persistence=garch.alpha+garch.beta
    if not 0<=persistence<1:raise ValueError("Stationary GARCH required")
    long_run=garch.omega/(1-persistence)
    gmean=g if h==1 else long_run+(g-long_run)*np.mean(persistence**np.arange(h))
    return {"rolling20":rolling(r,20),"rolling60":rolling(r,60),"ewma94":ewma(r,initial),
            "garch11":gmean,"kalman_logsv":kalman_logsv(r,sv,h=h),"particle_logsv":p},ess


def score_forecasts(target,forecasts,mask):
    y=np.asarray(target,float);m=np.asarray(mask,bool)&np.isfinite(y)
    for p in forecasts.values():m&=np.isfinite(p)&(p>0)
    if not m.any():raise ValueError("No common forecast observations")
    # QLIKE up to target-only constant; stable for zero returns.
    result={"n":int(m.sum())}
    for k,p in forecasts.items():
        p=p[m];t=y[m];e=p-t
        result[k]={"QLIKE":float(np.mean(np.log(p)+t/p)),
                   "variance_MAE_annual":float(np.mean(abs(e))*SESSIONS),
                   "variance_RMSE_annual":float(np.sqrt(np.mean(e*e))*SESSIONS)}
    return result,m
