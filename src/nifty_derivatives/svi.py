"""SVI diagnostic and a sufficient-condition SSVI family (Gatheral-Jacquier 2014)."""
from dataclasses import dataclass
import numpy as np
from scipy.optimize import least_squares
from .baseline import training_otm
from .black import black76


@dataclass(frozen=True)
class RawSVI:
    a: float
    b: float
    rho: float
    m: float
    s: float

    def __post_init__(self):
        if (not np.isfinite([self.a,self.b,self.rho,self.m,self.s]).all()
                or self.b<0 or abs(self.rho)>=1 or self.s<=0
                or self.a+self.b*self.s*np.sqrt(1-self.rho**2)<=0):
            raise ValueError("Invalid raw SVI parameters")

    def derivatives(self,k):
        """Total variance and its first two log-strike derivatives."""
        z=np.asarray(k,dtype=float)-self.m
        h=np.hypot(z,self.s)
        return self.a+self.b*(self.rho*z+h),self.b*(self.rho+z/h),self.b*self.s**2/h**3

    def total_variance(self,k):
        return self.derivatives(k)[0]


def _ssvi_derivatives(k,theta,rho,eta):
    phi=eta/np.sqrt(theta*(1+theta))
    x=phi*np.asarray(k,dtype=float)
    z=x+rho
    h=np.hypot(z,np.sqrt(1-rho**2))
    return (theta/2*(1+rho*x+h),theta*phi/2*(rho+z/h),
            theta*phi**2/2*(1-rho**2)/h**3)


@dataclass(frozen=True)
class SSVI:
    maturities: tuple[float,...]
    theta: tuple[float,...]
    rho: float
    eta: float

    def __post_init__(self):
        t=np.asarray(self.maturities,dtype=float); w=np.asarray(self.theta,dtype=float)
        if (t.ndim!=1 or w.shape!=t.shape or len(t)<2 or not np.isfinite(t).all()
                or not np.isfinite(w).all() or not np.isfinite([self.rho,self.eta]).all()
                or t[0]<=0 or w[0]<=0 or (np.diff(t)<=0).any() or (np.diff(w)<0).any()
                or abs(self.rho)>=1 or self.eta<0 or self.eta**2*(1+abs(self.rho))>=4):
            raise ValueError("SSVI requires increasing maturities, nondecreasing positive theta and strict smile bound")
        object.__setattr__(self,"maturities",tuple(float(x) for x in t))
        object.__setattr__(self,"theta",tuple(float(x) for x in w))

    def theta_at(self,T):
        if not np.isfinite(T) or not self.maturities[0]<=T<=self.maturities[-1]:
            raise ValueError("Maturity beyond fitted interval")
        return np.interp(T,self.maturities,self.theta)

    def derivatives(self,k,T):
        return _ssvi_derivatives(k,self.theta_at(T),self.rho,self.eta)

    def total_variance(self,k,T):
        return self.derivatives(k,T)[0]


@dataclass(frozen=True)
class TrainingSlice:
    maturity: float
    input_marks: int
    eligible_strikes: int
    missing_otm: int
    iv_status_counts: tuple[tuple[str,int],...]
    k_min: float | None
    k_max: float | None


@dataclass(frozen=True)
class Calibration:
    model: RawSVI | SSVI | None
    status: str
    training: tuple[TrainingSlice,...]
    attempts: int
    converged: int
    objective: float | None
    objective_scale: float
    # Optimizer convergence is not a test of model accuracy.
    evaluations: int
    start_costs: tuple[float | None,...] = ()

    def support(self,T):
        times=[s.maturity for s in self.training]
        if not np.isfinite(T) or not times[0]<=T<=times[-1]:
            raise ValueError("Maturity beyond training support")
        i=int(np.searchsorted(times,T))
        slices=self.training[i:i+1] if times[i]==T else self.training[i-1:i+1]
        if any(s.k_min is None for s in slices):
            raise ValueError("No training support")
        return max(s.k_min for s in slices),min(s.k_max for s in slices)

    def price(self,F,K,T,D,kind,allow_wings=False):
        if self.model is None:
            raise ValueError("Calibration failed: "+self.status)
        K=np.asarray(K,dtype=float)
        if not np.isfinite(F) or F<=0 or not np.isfinite(K).all() or (K<=0).any():
            raise ValueError("Invalid forward or strike")
        k=np.log(K/F); lo,hi=self.support(T)
        if not allow_wings and ((k<lo-1e-12)|(k>hi+1e-12)).any():
            raise ValueError("Strike beyond training support")
        w=self.model.total_variance(k,T) if isinstance(self.model,SSVI) else self.model.total_variance(k)
        return black76(F,K,T,np.sqrt(w/T),D,kind)


def _prepare(T,F,D,marks):
    chosen,n,_,missing,status=training_otm(marks,F,T,D)
    K=np.array([m.strike for m,_ in chosen]); k=np.log(K/F)
    price=np.array([m.price for m,_ in chosen]); kind=np.array([m.kind for m,_ in chosen]); iv=np.array([v for _,v in chosen])
    summary=TrainingSlice(T,n,len(K),missing,status,float(k.min()) if len(k) else None,float(k.max()) if len(k) else None)
    return summary,(K,k,price,kind,iv)


def _calibrate(residual,decode,starts,bounds,training,scale):
    if not np.isfinite(scale) or scale<=0:
        raise ValueError("Invalid objective scale")
    best=None; converged=0; evaluations=0; costs=[]
    for start in starts:
        costs.append(None)
        try:
            result=least_squares(residual,start,bounds=bounds,loss="soft_l1",f_scale=scale,
                                 max_nfev=800,ftol=1e-11,xtol=1e-11,gtol=1e-11)
            evaluations+=result.nfev
            if result.success and np.isfinite(result.cost) and np.isfinite(result.x).all():
                model=decode(result.x)
                converged+=1
                costs[-1]=float(result.cost)
                if best is None or result.cost<best[0].cost:
                    best=(result,model)
        except (ValueError,RuntimeError,FloatingPointError,OverflowError):
            continue
    if best is None:
        return Calibration(None,"optimization_failed",training,len(starts),converged,None,scale,evaluations,tuple(costs))
    r,model=best
    return Calibration(model,"ok_boundary" if np.any(r.active_mask) else "ok",training,len(starts),converged,float(r.cost),scale,evaluations,tuple(costs))


def fit_svi(training_marks,F,T,D,objective_scale=.001):
    """Raw five-parameter SVI diagnostic. Positive variance and wing slope guards,
    NOT a butterfly or calendar guarantee. Minimum five identifiable OTM strikes.
    """
    if not np.isfinite(objective_scale) or objective_scale<=0:
        raise ValueError("Invalid objective scale")
    summary,(K,k,price,kind,iv)=_prepare(T,F,D,training_marks)
    if len(K)<5:
        return Calibration(None,"insufficient_training_strikes",(summary,),0,0,None,objective_scale,0)
    def decode(x):
        wmin,strength,rho,m,s=x
        b=2*strength/(1+abs(rho))
        return RawSVI(wmin-b*s*np.sqrt(1-rho**2),b,rho,m,s)
    def residual(x):
        w=decode(x).total_variance(k)
        return (black76(F,K,T,np.sqrt(w/T),D,kind)-price)/(D*F)
    # shortcut: broad fixed numerical guards, revisit only on authorized development data.
    bounds=([1e-8,0.,-.99,-2.,.001],[3.,.999,.99,2.,3.])
    w0=float(np.clip(np.min(iv**2*T),1e-7,2.9))
    starts=[[w0*.8,.03,-.5,0.,.1],[w0*.8,.08,.5,0.,.3],[w0*.95,.005,0.,0.,.5]]
    return _calibrate(residual,decode,starts,bounds,(summary,),objective_scale)


def fit_ssvi(training_slices,objective_scale=.001):
    """Fit one snapshot jointly. Each slice is (T,F,D,training marks), F/D external
    or train-only. All expiries required, >=3 eligible OTM strikes each; no imputation.
    """
    if not np.isfinite(objective_scale) or objective_scale<=0:
        raise ValueError("Invalid objective scale")
    slices=sorted(training_slices,key=lambda s:s[0]); times=tuple(float(s[0]) for s in slices)
    if len(times)<2 or not np.isfinite(times).all() or np.any(np.diff(times)<=0):
        raise ValueError("Require distinct training maturities (at least two)")
    prepared=[_prepare(*s) for s in slices]
    summaries=tuple(p[0] for p in prepared)
    if any(s.eligible_strikes<3 for s in summaries):
        return Calibration(None,"insufficient_training_strikes",summaries,0,0,None,objective_scale,0)
    def decode(x):
        rho,strength=x[:2]
        return SSVI(times,tuple(np.cumsum(x[2:])),rho,2*strength/np.sqrt(1+abs(rho)))
    def residual(x):
        surface=decode(x); errors=[]
        for (T,F,D,_),(_, (K,k,p,kind,_)) in zip(slices,prepared):
            w=surface.total_variance(k,T)
            errors.append((black76(F,K,T,np.sqrt(w/T),D,kind)-p)/(D*F))
        return np.concatenate(errors)
    initial=[float(iv[np.argmin(abs(k))]**2*T) for (T,_,_,_),(_,(_,k,_,_,iv)) in zip(slices,prepared)]
    increments=np.clip(np.diff(np.r_[0.,np.maximum.accumulate(initial)]),1e-8,2.9)
    bounds=([-.99,0.,1e-8]+[0.]*(len(times)-1),[.99,.999]+[3.]*len(times))
    starts=[np.r_[rho,strength,increments] for rho,strength in ((-.5,.35),(.5,.35),(0.,.05))]
    return _calibrate(residual,decode,starts,bounds,summaries,objective_scale)
