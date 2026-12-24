"""Heston/Bates characteristic-function pricing and synthetic snapshot calibration.
Forward numeraire convention, annual variance parameters; all prices per index point.
"""
from dataclasses import dataclass, replace
from functools import lru_cache
import numpy as np
from scipy.special import ndtr
from scipy.optimize import least_squares
from numpy.polynomial.legendre import leggauss
from .black import black76, price_bounds
from .svi import _prepare


@dataclass(frozen=True)
class HestonParams:
    v0: float
    kappa: float
    theta: float
    xi: float
    rho: float

    def __post_init__(self):
        if (not np.isfinite([self.v0,self.kappa,self.theta,self.xi,self.rho]).all() or min(self.v0,self.kappa,self.theta)<=0
                or self.xi<0 or abs(self.rho)>=1):
            raise ValueError('Invalid Heston parameters')

    @property
    def feller_ratio(self):
        return 2*self.kappa*self.theta/self.xi**2 if self.xi else float('inf')


@dataclass(frozen=True)
class BatesParams:
    heston: HestonParams
    intensity: float
    jump_mean: float    # log jump mean; multiplier exp(Y), Y~N(jump_mean,jump_vol^2)
    jump_vol: float

    def __post_init__(self):
        if not isinstance(self.heston,HestonParams) or not np.isfinite([self.intensity,self.jump_mean,self.jump_vol]).all() or min(self.intensity,self.jump_vol)<0:
            raise ValueError('Invalid Bates parameters')
        if not np.isfinite(np.exp(self.jump_mean+.5*self.jump_vol**2)):
            raise ValueError('Jump mean multiplier overflow')


def _heston(model):
    if isinstance(model,BatesParams): return model.heston
    if isinstance(model,HestonParams): return model
    raise TypeError('Expected HestonParams or BatesParams')


def expected_integrated_variance(model,T):
    """Expected diffusive integrated variance, excluding jump quadratic variation."""
    p=_heston(model)
    if not np.isfinite(T) or T<0: raise ValueError('Invalid maturity')
    return p.theta*T+(p.v0-p.theta)*(-np.expm1(-p.kappa*T))/p.kappa


def _log_cf_components(model,z,T):
    """Log CF = A(z,T)+B(z,T)*v0; stable little-trap form, rationalized b-d."""
    p=_heston(model); z=np.asarray(z,dtype=complex)
    if not np.isfinite(T) or T<0 or not np.isfinite(z).all(): raise ValueError('Invalid CF argument')
    q=z*z+1j*z
    if p.xi==0:
        factor=-np.expm1(-p.kappa*T)/p.kappa
        A=-.5*q*p.theta*(T-factor); B=-.5*q*factor
    else:
        b=p.kappa-1j*p.rho*p.xi*z
        d=np.sqrt(b*b+p.xi*p.xi*q)
        # q=0 exact characteristic normalization; avoid removable 0/0 at -i.
        special=q==0
        denom=np.where(special,1.,b+d)
        bd=-p.xi**2*q/denom
        g=bd/denom
        e=-np.expm1(-d*T)
        A=p.kappa*p.theta/p.xi**2*(bd*T-2*np.log1p(g*e/(1-g)))
        B=bd/p.xi**2*e/(1-g+g*e)
    if isinstance(model,BatesParams) and model.intensity:
        mu,s=model.jump_mean,model.jump_vol
        A=A+model.intensity*T*(np.expm1(1j*z*mu-.5*s*s*z*z)-1j*z*np.expm1(mu+.5*s*s))
    return A,B


def characteristic(model,z,T):
    """Characteristic function of log(S_T/F), not a spot-level forecast."""
    A,B=_log_cf_components(model,z,T)
    return np.exp(A+B*_heston(model).v0)


@lru_cache(maxsize=16)
def _quadrature(cutoff,order=24):
    if cutoff<32 or order<8: raise ValueError('Invalid integration grid')
    base=[0.,1.,4.,16.,32.]
    edges=np.array(base+list(np.arange(64.,cutoff,32.))+([float(cutoff)] if cutoff>32 else []))
    z,w=leggauss(order); left=edges[:-1]; right=edges[1:]; half=(right-left)/2
    u=(left[:,None]+right[:,None])/2+half[:,None]*z
    return u.ravel(),(half[:,None]*w).ravel()


def _inputs(F,K,T,D,kind):
    K=np.asarray(K,dtype=float); kind=np.broadcast_to(np.asarray(kind),K.shape)
    if (not np.isfinite([F,T,D]).all() or not np.isfinite(K).all() or min(F,D)<=0 or T<0 or (K<=0).any()
        or not np.isin(kind,['CE','PE']).all() or (T==0 and D!=1)):
        raise ValueError('Invalid pricing input')
    return K,kind


def _fixed(model,F,K,T,D,kind,cutoff,derivative=False):
    K,kind=_inputs(F,K,T,D,kind); p=_heston(model)
    if T==0:
        if derivative: raise ValueError('Expiry delta not uniquely defined at strike')
        return black76(F,K,0.,0.,D,kind)
    w=expected_integrated_variance(model,T); sigma=np.sqrt(w/T); k=np.log(K/F)
    base=(D*(ndtr(-k/np.sqrt(w)+np.sqrt(w)/2)-(kind=='PE')) if derivative else black76(F,K,T,sigma,D,kind))
    u,weight=_quadrature(cutoff); z=u-.5j
    cv=np.exp(-.5*w*(z*z+1j*z)); cf=characteristic(model,z,T)
    integrand=(cv-cf)*weight/(u*u+.25)
    if derivative: integrand=integrand*(.5+1j*u)
    oscillation=np.exp(-1j*k.reshape(-1,1)*u)
    corr=(oscillation@integrand).real.reshape(K.shape)
    result=base+(D*np.sqrt(K/F) if derivative else D*np.sqrt(F*K))*corr/np.pi
    if not np.isfinite(result).all(): raise ValueError('Nonfinite Fourier result')
    return float(result) if K.ndim==0 else result


def price_fixed(model,F,K,T,D,kind,cutoff=1024):
    """Fast fixed-grid candidate for calibration; independent cutoff validation required."""
    return _fixed(model,F,K,T,D,kind,cutoff)


def price(model,F,K,T,D,kind,cutoff=1024,tol=2e-8):
    """Adaptive cutoff convergence check. Tolerance is relative to D*max(F,K).
    Reject substantial no-arbitrage bound failures rather than clipping them into a fit.
    """
    K,kind=_inputs(F,K,T,D,kind)
    if not np.isfinite(tol) or tol<=0 or cutoff<64 or cutoff>8192: raise ValueError('Invalid integration tolerance/budget')
    if T==0: return black76(F,K,0.,0.,D,kind)
    prev=price_fixed(model,F,K,T,D,kind,cutoff//2); cur=price_fixed(model,F,K,T,D,kind,cutoff)
    scale=D*np.maximum(F,K)
    while np.any(abs(cur-prev)>tol*scale) and cutoff<8192:
        prev=cur;cutoff=min(8192,cutoff*2);cur=price_fixed(model,F,K,T,D,kind,cutoff)
    if np.any(abs(cur-prev)>tol*scale): raise ValueError('Fourier cutoff did not converge')
    lo,hi=price_bounds(F,K,T,D,kind)
    if np.any(np.asarray(cur)<lo-tol*scale) or np.any(np.asarray(cur)>hi+tol*scale): raise ValueError('Fourier price outside bounds')
    out=np.clip(cur,lo,hi)  # numerical tolerance only, never hides a material bound violation
    return float(out) if K.ndim==0 else out


def delta(model,F,K,T,D,kind,cutoff=1024):
    """Forward derivative at fixed variance and parameters (not minimum-variance delta)."""
    return _fixed(model,F,K,T,D,kind,cutoff,derivative=True)


def _state_sensitivity(model,F,K,T,variance,D=1.,kind='CE',cutoff=256,batch_size=512,tol=2e-5,max_cutoff=8192,return_info=False,quantity='delta'):
    """Heterogeneous conditional state deltas with per-path cutoff refinement.
    Check successive grids and bounds; unresolved near-zero states are explicit failures.
    Refinement is a convergence diagnostic, not a rigorous truncation error bound.
    """
    F,V=np.broadcast_arrays(np.asarray(F,dtype=float),np.asarray(variance,dtype=float)); shape=F.shape
    if (not np.isfinite([K,T,D,tol]).all() or min(K,T,D,tol)<=0 or not np.isfinite([F,V]).all() or (F<=0).any() or (V<0).any()
        or kind not in ('CE','PE') or batch_size<1 or cutoff<64 or not cutoff<=max_cutoff<=8192): raise ValueError('Invalid delta state')
    f=F.ravel();v=V.ravel();out=np.empty_like(f); p=_heston(model)
    factor=-np.expm1(-p.kappa*T)/p.kappa
    def evaluate(indices,upper):
        u,weight=_quadrature(upper); z=u-.5j; A,B=_log_cf_components(model,z,T)
        values=np.empty(len(indices));mult=weight/(u*u+.25)
        for i in range(0,len(indices),batch_size):
            j=indices[i:i+batch_size]; k=np.log(K/f[j]); w=p.theta*T+(v[j]-p.theta)*factor
            cf=np.exp(A+v[j,None]*B); cv=np.exp(-.5*w[:,None]*(z*z+1j*z))
            d1=-k/np.sqrt(w)+np.sqrt(w)/2
            if quantity=='delta':
                diff=(cv-cf)*(.5+1j*u);base=D*(ndtr(d1)-(kind=='PE'));scale=D*np.sqrt(K/f[j])
            else:
                diff=-.5*(z*z+1j*z)*factor*cv-B*cf
                base=D*f[j]*np.exp(-.5*d1*d1)/np.sqrt(2*np.pi)*factor/(2*np.sqrt(w));scale=D*np.sqrt(K*f[j])
            correction=np.sum((np.exp(-1j*k[:,None]*u)*diff*mult).real,axis=1)
            values[i:i+len(j)]=base+scale*correction/np.pi
        return values
    remaining=np.arange(len(f));upper=cutoff;previous=evaluate(remaining,cutoff//2);refinements=0;max_change=0.
    lo,hi=(-D,0.) if kind=='PE' else (0.,D)
    while len(remaining):
        current=evaluate(remaining,upper);changes=abs(current-previous)
        ok=np.isfinite(current)&(changes<=tol*D*(1 if quantity=='delta' else f[remaining]))
        if quantity=='delta':ok &= (current>=lo-tol*D)&(current<=hi+tol*D)
        out[remaining[ok]]=current[ok]
        if np.any(ok): max_change=max(max_change,float(changes[ok].max()))
        remaining=remaining[~ok];previous=current[~ok]
        if not len(remaining): break
        if upper>=max_cutoff:
            raise ValueError(f'Conditional {quantity} cutoff unresolved for {len(remaining)} of {len(f)} states at {upper}')
        refinements+=len(remaining);upper=min(upper*2,max_cutoff)
    values=out.reshape(shape)
    info={'max_cutoff':upper,'refined_state_evaluations':refinements,'max_accepted_change':max_change,'states':len(f)}
    return (values,info) if return_info else values


def delta_states(model,F,K,T,variance,D=1.,kind='CE',cutoff=256,batch_size=512,tol=2e-5,max_cutoff=8192,return_info=False):
    """Conditional forward delta at fixed variance, adaptive state quadrature."""
    return _state_sensitivity(model,F,K,T,variance,D,kind,cutoff,batch_size,tol,max_cutoff,return_info,'delta')


def variance_sensitivity_states(model,F,K,T,variance,D=1.,kind='CE',cutoff=256,tol=2e-5):
    """Derivative of value with respect to current variance (not volatility)."""
    return _state_sensitivity(model,F,K,T,variance,D,kind,cutoff,tol=tol,quantity='variance')


def heston_min_variance_delta(model,F,K,T,variance,D=1.,kind='CE',tol=2e-5):
    """Instantaneous diffusion projection: delta + rho*xi/F*dV/dv.
    Zero carry for simulated spot hedge; not a complete Bates jump-risk hedge.
    """
    if not isinstance(model,HestonParams): raise TypeError('Diffusion-only Heston projection; Bates jump term excluded')
    d=delta_states(model,F,K,T,variance,D,kind,tol=tol)
    v=variance_sensitivity_states(model,F,K,T,variance,D,kind,tol=tol)
    return d+model.rho*model.xi/np.asarray(F)*v


@dataclass(frozen=True)
class DynamicFit:
    model: HestonParams | BatesParams | None
    status: str
    training: tuple
    attempts: int
    successful_starts: int
    start_costs: tuple
    evaluations: int
    objective: float | None
    max_cutoff_error: float | None
    jacobian_condition: float | None
    objective_scale: float

    def price(self,F,K,T,D,kind):
        if self.model is None: raise ValueError('No fitted model')
        return price(self.model,F,K,T,D,kind)


def fit_dynamics(training_slices,model='heston',objective_scale=.001,warm_start=None,cutoff=512,max_nfev=220):
    """Same OTM normalized-price soft-L1 loss as Phase 2, 3 deterministic starts.
    Only an explicitly supplied prior eligible snapshot may be used as warm start.
    Feller ratio is a diagnostic; do not constrain it in fitting.
    """
    if model not in ('heston','bates') or not np.isfinite(objective_scale) or objective_scale<=0 or max_nfev<1:
        raise ValueError('Invalid fit specification')
    slices=tuple(sorted(training_slices,key=lambda s:s[0])); times=[s[0] for s in slices]
    if len(times)<2 or not np.isfinite(times).all() or (np.diff(times)<=0).any(): raise ValueError('Distinct training maturities required')
    data=[_prepare(*s) for s in slices]; summary=tuple(s for s,_ in data)
    npar=5 if model=='heston' else 8
    if any(s.eligible_strikes<3 for s in summary) or sum(s.eligible_strikes for s in summary)<npar+2:
        return DynamicFit(None,'insufficient_training_data',summary,0,0,(),0,None,None,None,objective_scale)
    # Variance, kappa, theta, vol-of-vol, rho; jump intensity, log mean, log vol.
    lo=np.array([.001,.05,.001,.01,-.95]+([0.,-.7,.01] if model=='bates' else []))
    hi=np.array([1.,12.,1.,2.5,.95]+([5.,.35,.65] if model=='bates' else []))
    def decode(x):
        p=HestonParams(*map(float,x[:5]));return BatesParams(p,*map(float,x[5:])) if model=='bates' else p
    def encode(p):
        h=_heston(p);x=[h.v0,h.kappa,h.theta,h.xi,h.rho]
        if model=='bates':
            if not isinstance(p,BatesParams): raise ValueError('Warm start must match model family')
            x.extend([p.intensity,p.jump_mean,p.jump_vol])
        elif isinstance(p,BatesParams): raise ValueError('Warm start must match model family')
        return np.array(x)
    first=data[0][1];last=data[-1][1];v0=first[-1][np.argmin(abs(first[1]))]**2;theta=last[-1][np.argmin(abs(last[1]))]**2
    starts=[np.r_[v0,k,theta,xi,rho,([lam,mu,sd] if model=='bates' else [])] for k,xi,rho,lam,mu,sd in [(1.2,.25,-.5,.3,-.12,.10),(3.,.65,-.7,1.2,-.20,.18),(.5,.45,.2,.7,.02,.25)]]
    if warm_start is not None: starts.insert(0,encode(warm_start))
    # Cache the quadrature oscillations for each strike/maturity, leaving only CF per optimizer evaluation.
    u,weights=_quadrature(cutoff); z=u-.5j; rows=[]
    for (T,F,D,_),(_, (K,k,prices,kind,_)) in zip(slices,data):
        rows.append((T,F,D,K,kind,prices,np.exp(-1j*k[:,None]*u)*(weights/(u*u+.25)),np.sqrt(K/F)/np.pi))
    def residual(x):
        p=decode(x);errs=[]
        for T,F,D,K,kind,prices,osc,root in rows:
            w=expected_integrated_variance(p,T);cf=characteristic(p,z,T);cv=np.exp(-.5*w*(z*z+1j*z))
            normalized=black76(F,K,T,np.sqrt(w/T),D,kind)/(D*F)+root*(osc@(cv-cf)).real
            errs.append(normalized-prices/(D*F))
        err=np.concatenate(errs)
        if not np.isfinite(err).all(): raise ValueError('Nonfinite fit residual')
        return err
    fits=[];costs=[];evaluations=0
    for start in starts:
        try:
            r=least_squares(residual,np.clip(start,lo+1e-9,hi-1e-9),bounds=(lo,hi),loss='soft_l1',f_scale=objective_scale,x_scale='jac',max_nfev=max_nfev,ftol=1e-10,xtol=1e-10,gtol=1e-11)
            evaluations+=r.nfev
            if r.success and np.isfinite(r.cost): fits.append(r);costs.append(float(r.cost))
            else: costs.append(None)
        except (ValueError,RuntimeError,FloatingPointError,OverflowError): costs.append(None)
    if not fits: return DynamicFit(None,'optimization_failed',summary,len(starts),0,tuple(costs),evaluations,None,None,None,objective_scale)
    best=min(fits,key=lambda r:r.cost);p=decode(best.x);max_error=0.
    try:
        for T,F,D,K,kind,prices,_,_ in rows:
            final=price(p,F,K,T,D,kind,cutoff=max(1024,cutoff*2));fast=price_fixed(p,F,K,T,D,kind,cutoff=cutoff)
            max_error=max(max_error,float(np.max(abs(final-fast)/(D*np.maximum(F,K)))))
    except ValueError:
        return DynamicFit(None,'integration_check_failed',summary,len(starts),len(fits),tuple(costs),evaluations,float(best.cost),None,None,objective_scale)
    s=np.linalg.svd(best.jac,compute_uv=False);cond=float(s[0]/s[-1]) if s[-1]>1e-15 else None
    if max_error>2e-7: return DynamicFit(None,'integration_check_failed',summary,len(starts),len(fits),tuple(costs),evaluations,float(best.cost),max_error,cond,objective_scale)
    return DynamicFit(p,'ok_boundary' if np.any(best.active_mask) else 'ok',summary,len(starts),len(fits),tuple(costs),evaluations,float(best.cost),max_error,cond,objective_scale)
