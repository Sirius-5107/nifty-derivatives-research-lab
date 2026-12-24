"""Exploratory static surfaces: not a replacement for the frozen Phase 2 model.
See docs/PHASE2_EXTENSIONS.md for constraints and assumptions.
"""
from dataclasses import dataclass
import numpy as np
from scipy.optimize import least_squares, differential_evolution, linprog
from scipy.sparse import coo_matrix
from .svi import _prepare, fit_ssvi, _calibrate
from .black import black76


def slice_derivatives(k,theta,psi,rho):
    k=np.asarray(k,dtype=float)
    z=psi*k+rho*theta
    h=np.hypot(z,theta*np.sqrt(1-rho**2))
    return ((theta+rho*psi*k+h)/2,psi*(rho+z/h)/2,
            psi**2*theta**2*(1-rho**2)/(2*h**3))


def _knots(T,theta):
    t=np.asarray(T,dtype=float); w=np.asarray(theta,dtype=float)
    if (t.ndim!=1 or w.shape!=t.shape or len(t)<2 or not np.isfinite(t).all() or not np.isfinite(w).all()
        or t[0]<=0 or w[0]<=0 or (np.diff(t)<=0).any() or (np.diff(w)<0).any()):
        raise ValueError('Invalid maturity or ATM variance curve')
    return t,w


def _at(T,t,y):
    if not np.isfinite(T) or not t[0]<=T<=t[-1]: raise ValueError('No maturity extrapolation')
    return np.interp(T,t,y)


@dataclass(frozen=True)
class PowerSSVI:
    maturities: tuple
    theta: tuple
    rho: float
    eta: float
    gamma: float

    def __post_init__(self):
        _knots(self.maturities,self.theta)
        if not np.isfinite([self.rho,self.eta,self.gamma]).all() or abs(self.rho)>=1 or self.eta<0 or not 0<=self.gamma<=.5 or self.eta**2*(1+abs(self.rho))>=4:
            raise ValueError('Invalid power-SSVI parameters')

    def derivatives(self,k,T):
        theta=_at(T,self.maturities,self.theta)
        psi=self.eta*(theta/(1+theta))**(1-self.gamma)
        return slice_derivatives(k,theta,psi,self.rho)

    def total_variance(self,k,T): return self.derivatives(k,T)[0]


@dataclass(frozen=True)
class ExtendedSSVI:
    maturities: tuple
    theta: tuple
    left: tuple                 # psi*(1-rho), twice the left asymptotic slope
    right: tuple                # psi*(1+rho), twice the right asymptotic slope

    def __post_init__(self):
        _,t=_knots(self.maturities,self.theta)
        l=np.asarray(self.left,dtype=float); r=np.asarray(self.right,dtype=float)
        if l.shape!=t.shape or r.shape!=t.shape or not np.isfinite([l,r]).all() or (l<=0).any() or (r<=0).any():
            raise ValueError('Invalid positive wing parameters')
        psi=(l+r)/2
        if ((np.diff(l)<-1e-12).any() or (np.diff(r)<-1e-12).any() or (np.diff(psi/t)>1e-10).any()
            or (np.maximum(l,r)>=4).any() or (psi*np.maximum(l,r)>=4*t).any()):
            raise ValueError('eSSVI sufficient calendar/butterfly condition failed')

    def parameters(self,T):
        theta=_at(T,self.maturities,self.theta); l=_at(T,self.maturities,self.left); r=_at(T,self.maturities,self.right)
        return theta,(l+r)/2,(r-l)/(l+r)

    def derivatives(self,k,T): return slice_derivatives(k,*self.parameters(T))
    def total_variance(self,k,T): return self.derivatives(k,T)[0]


def _decode_extended(x,times):
    # Monotone wings below 4, theta large enough to enforce decreasing phi=psi/theta
    # and the strict butterfly bound. Fractions plus nonnegative variance slack.
    x=np.asarray(x).reshape(-1,3); left=[]; right=[]; theta=[]
    for u,v,a in x:
        l=(left[-1] if left else 0.); r=(right[-1] if right else 0.)
        l+=(3.99-l)*u; r+=(3.99-r)*v
        psi=(l+r)/2
        lower=psi*max(l,r)/4*1.00001
        if theta: lower=max(lower,theta[-1]*psi/((left[-1]+right[-1])/2))
        left.append(l); right.append(r); theta.append(lower+a)
    return ExtendedSSVI(tuple(times),tuple(theta),tuple(left),tuple(right))


def _encode_extended(surface):
    out=[]; pl=pr=pt=0.
    for t,l,r in zip(surface.theta,surface.left,surface.right):
        psi=(l+r)/2; lower=psi*max(l,r)/4*1.00001
        if pt: lower=max(lower,pt*psi/((pl+pr)/2))
        out.extend([(l-pl)/(3.99-pl),(r-pr)/(3.99-pr),max(t-lower,1e-9)])
        pl,pr,pt=l,r,t
    return np.array(out)


def _from_restricted(s):
    theta=np.asarray(s.theta); psi=s.eta*np.sqrt(theta/(1+theta))
    # Flat limit gets a tiny, nonzero smile for the eSSVI parameterization.
    psi=np.maximum(psi,1e-7)
    return ExtendedSSVI(s.maturities,s.theta,tuple(psi*(1-s.rho)),tuple(psi*(1+s.rho)))


@dataclass(frozen=True)
class SurfaceFit:
    model: object | None
    status: str
    method: str
    cost: float | None
    evaluations: int
    start_costs: tuple
    training: tuple

    def price(self,F,K,T,D,kind):
        if self.model is None: raise ValueError('No fitted surface')
        # No strike extrapolation on model comparisons.
        times=[s.maturity for s in self.training]
        if not times[0]<=T<=times[-1]: raise ValueError('No maturity extrapolation')
        i=int(np.searchsorted(times,T)); support=self.training[i:i+1] if times[i]==T else self.training[i-1:i+1]
        if not np.isfinite([F,K,T,D]).all() or min(F,K,T,D)<=0: raise ValueError('Invalid pricing inputs')
        k=np.log(K/F)
        if k<max(s.k_min for s in support)-1e-12 or k>min(s.k_max for s in support)+1e-12: raise ValueError('Outside common training support')
        if isinstance(self.model,CallLattice): return self.model.price(F,K,T,D,kind)
        return black76(F,K,T,np.sqrt(self.model.total_variance(k,T)/T),D,kind)


def _inputs(slices):
    slices=tuple(sorted(slices,key=lambda x:x[0])); times=tuple(s[0] for s in slices)
    if len(times)<2 or not np.isfinite(times).all() or (np.diff(times)<=0).any(): raise ValueError('Distinct increasing maturities required')
    data=[_prepare(*s) for s in slices]; summaries=tuple(s for s,_ in data)
    return slices,times,data,summaries


def _residual(model,slices,data):
    return np.concatenate([(black76(F,K,T,np.sqrt(model.total_variance(k,T)/T),D,kind)-prices)/(D*F)
         for (T,F,D,_),(_, (K,k,prices,kind,_)) in zip(slices,data)])


def _soft_cost(r,scale):
    # Equivalent to scipy soft-L1, stable for small residuals.
    z=(r/scale)**2
    return float(scale**2*np.sum(z/(np.sqrt(1+z)+1)))


def fit_power(slices,scale=.001,seed=None):
    slices,times,data,summary=_inputs(slices)
    if any(s.eligible_strikes<3 for s in summary): return SurfaceFit(None,'insufficient_data','power_scipy',None,0,(),summary)
    s=seed or fit_ssvi(slices,scale).model
    if s is None: return SurfaceFit(None,'restricted_seed_failed','power_scipy',None,0,(),summary)
    inc=np.diff(np.r_[0.,s.theta]); strength=np.clip(s.eta*np.sqrt(1+abs(s.rho))/2,0.,.999)
    def decode(x): return PowerSSVI(times,tuple(np.cumsum(x[3:])),x[0],2*x[1]/np.sqrt(1+abs(x[0])),x[2])
    starts=[np.r_[s.rho,strength,g,inc] for g in (.5,.25,0.)]
    bounds=([-.99,0.,0.,1e-8]+[0.]*(len(times)-1),[.99,.999,.5]+[3.]*len(times))
    fit=_calibrate(lambda x:_residual(decode(x),slices,data),decode,starts,bounds,summary,scale)
    return SurfaceFit(fit.model,fit.status,'power_scipy',fit.objective,fit.evaluations,fit.start_costs,summary)


def _extended_problem(slices,scale,seed=None):
    slices,times,data,summary=_inputs(slices)
    if any(s.eligible_strikes<5 for s in summary): return slices,times,data,summary,None,None
    ref=seed or fit_ssvi(slices,scale).model
    if ref is None: return slices,times,data,summary,None,None
    x=_encode_extended(_from_restricted(ref)); lo=np.tile([1e-9,1e-9,1e-9],len(times)); hi=np.tile([.999,.999,3.],len(times))
    return slices,times,data,summary,np.clip(x,lo+1e-10,hi-1e-10),(lo,hi)


def fit_extended(slices,method='scipy',scale=.001,seed=None):
    if method not in ('scipy','de','torch'): raise ValueError('Unknown method')
    if not np.isfinite(scale) or scale<=0: raise ValueError('Invalid scale')
    slices,times,data,summary,x,bounds=_extended_problem(slices,scale,seed)
    if x is None: return SurfaceFit(None,'insufficient_data_or_seed_failure',method,None,0,(),summary)
    lo,hi=bounds; decode=lambda z:_decode_extended(z,times); residual=lambda z:_residual(decode(z),slices,data)
    starts=[x,np.clip(x*np.tile([.8,1.2,1.05],len(times)),lo+1e-10,hi-1e-10),np.clip(x*np.tile([1.2,.8,1.05],len(times)),lo+1e-10,hi-1e-10)]
    extra=0; provenance=(); status_prefix=''
    if method=='de':
        # Deliberately finite global search budget in a local box around the nested seed.
        # No claim of global optimum; retain seed as comparator.
        de_bounds=list(zip(lo,np.minimum(hi,np.maximum(6*x,lo+np.tile([.02,.02,.02],len(times))))))
        de=differential_evolution(lambda z:_soft_cost(residual(z),scale),de_bounds,seed=5107,maxiter=35,popsize=5,polish=False,x0=x,tol=1e-6)
        extra=de.nfev; provenance=(float(de.fun),); starts=[x,de.x]; status_prefix='de_converged_' if de.success else 'de_budget_'
    elif method=='torch':
        return _torch_extended(slices,times,data,summary,x,bounds,scale)
    fit=_calibrate(residual,decode,starts,bounds,summary,scale)
    return SurfaceFit(fit.model,status_prefix+fit.status,method,fit.objective,fit.evaluations+extra,provenance+fit.start_costs,summary)


def _torch_extended(slices,times,data,summary,x,bounds,scale):
    """Autodiff PyTorch L-BFGS on the same price loss, independent final Black check."""
    import torch
    dtype=torch.float64; tensor=lambda y:torch.as_tensor(y,dtype=dtype)
    lo,hi=map(tensor,bounds); frac=(tensor(x)-lo)/(hi-lo); z=torch.logit(frac.clamp(1e-8,1-1e-8)).detach().requires_grad_(True)
    rows=[(tensor(k),tensor(prices/(D*F)),tensor(kind=='CE')) for (_,F,D,_),(_,(_,k,prices,kind,_)) in zip(slices,data)]
    optimizer=torch.optim.LBFGS([z],lr=1.,max_iter=250,max_eval=350,tolerance_grad=1e-12,tolerance_change=1e-15,line_search_fn='strong_wolfe')
    evaluations=0
    def closure():
        nonlocal evaluations
        optimizer.zero_grad(); params=(lo+(hi-lo)*torch.sigmoid(z)).reshape(-1,3)
        l=r=t=None; residuals=[]
        for (u,v,a),(k,p,call) in zip(params,rows):
            pl,pr,pt=l,r,t
            l=3.99*u if pl is None else pl+(3.99-pl)*u
            r=3.99*v if pr is None else pr+(3.99-pr)*v
            psi=(l+r)/2; rho=(r-l)/(r+l); floor=psi*torch.maximum(l,r)/4*1.00001
            t=floor+a if pt is None else torch.maximum(floor,pt*psi/((pl+pr)/2))+a
            w=(t+rho*psi*k+torch.hypot(psi*k+rho*t,t*torch.sqrt(1-rho*rho)))/2
            d1=-k/torch.sqrt(w)+torch.sqrt(w)/2; d2=d1-torch.sqrt(w)
            # OTM marks only; direct CDF adequate for this exploratory normalized-price objective.
            c=torch.special.ndtr(d1)-torch.exp(k)*torch.special.ndtr(d2)
            put=torch.exp(k)*torch.special.ndtr(-d2)-torch.special.ndtr(-d1)
            residuals.append((call*c+(1-call)*put-p)/scale)
        q=torch.cat(residuals).square(); loss=scale**2*torch.sum(q/(torch.sqrt(1+q)+1)); loss.backward(); evaluations+=1
        return loss
    try:
        optimizer.step(closure)
        result=(lo+(hi-lo)*torch.sigmoid(z)).detach().numpy(); model=_decode_extended(result,times)
        cost=_soft_cost(_residual(model,slices,data),scale)
        start_cost=_soft_cost(_residual(_decode_extended(x,times),slices,data),scale)
        # Return actual torch output only; don't pretend local fallback or convergence.
        return SurfaceFit(model,'torch_candidate_not_convergence_certified','torch',cost,evaluations,(start_cost,cost),summary)
    except (RuntimeError,ValueError,FloatingPointError):
        return SurfaceFit(None,'torch_failed','torch',None,evaluations,(),summary)


@dataclass(frozen=True)
class CallLattice:
    maturities: tuple
    strikes: tuple   # x=K/F, rows normalized call prices C/(D*F)
    calls: tuple

    def __post_init__(self):
        t=np.asarray(self.maturities); x=np.asarray(self.strikes); c=np.asarray(self.calls)
        if (len(t)<2 or len(x)<3 or c.shape!=(len(t),len(x)) or not np.isfinite(c).all() or not np.isfinite(t).all() or not np.isfinite(x).all()
            or t[0]<=0 or (np.diff(t)<=0).any() or x[0]!=0 or x[-1]<=1 or (np.diff(x)<=0).any()): raise ValueError('Invalid lattice')
        slopes=np.diff(c,axis=1)/np.diff(x)
        if (np.max(abs(c[:,0]-1))>1e-7 or np.max(abs(c[:,-1]))>1e-7 or (slopes>1e-7).any() or (slopes<-1-1e-7).any()
            or (np.diff(slopes,axis=1)<-1e-7).any() or (np.diff(c,axis=0)<-1e-7).any()): raise ValueError('Invalid lattice shape')

    def normalized_call(self,x,T):
        if not np.isfinite(x) or x<0: raise ValueError('Invalid normalized strike')
        return _at(T,self.maturities,[np.interp(x,self.strikes,c) for c in self.calls])

    def price(self,F,K,T,D,kind):
        if not np.isfinite([F,K,T,D]).all() or min(F,K,T,D)<=0 or kind not in ('CE','PE'): raise ValueError('Invalid price inputs')
        x=K/F; c=self.normalized_call(x,T)
        return D*F*(c if kind=='CE' else c-1+x)

    def distribution(self,T):
        """Exact atomic marginal: slope jumps, incl both endpoints."""
        c=np.array([self.normalized_call(x,T) for x in self.strikes]); slopes=np.diff(c)/np.diff(self.strikes)
        return np.diff(np.r_[-1.,slopes,0.])


def fit_lattice(slices,knots=61):
    """Sparse linear program (HiGHS): L1 normalized OTM loss, convexity,
    vertical spreads and calendars. Finite support at x=0 and fixed right cap.
    Arbitrage-free normalized call interpolation, not a smooth IV/density model.
    """
    slices,times,data,summary=_inputs(slices)
    if knots<5 or any(s.eligible_strikes<3 for s in summary): return SurfaceFit(None,'insufficient_data','highs_lattice',None,0,(),summary)
    kmin=min(s.k_min for s in summary); kmax=max(s.k_max for s in summary)
    x=np.unique(np.r_[0.,np.linspace(np.exp(kmin),np.exp(kmax),knots),max(3.,2*np.exp(kmax))]); n=len(x); m=len(times)
    obs=sum(s.eligible_strikes for s in summary); cols=m*n+obs
    ri=[]; ci=[]; va=[]; rhs=[]
    def row(terms,limit):
        for col,value in terms: ri.append(len(rhs));ci.append(col);va.append(value)
        rhs.append(limit)
    for i in range(m):
        at=lambda j:i*n+j
        for j in range(n-1):
            row([(at(j+1),1),(at(j),-1)],0.)
            row([(at(j),1),(at(j+1),-1)],x[j+1]-x[j])
        for j in range(1,n-1):
            a=x[j]-x[j-1]; b=x[j+1]-x[j]
            row([(at(j),1/a+1/b),(at(j-1),-1/a),(at(j+1),-1/b)],0.)
        if i:
            for j in range(n): row([((i-1)*n+j,1),(at(j),-1)],0.)
    idx=m*n
    for i,((T,F,D,_),(_, (K,k,p,kind,_))) in enumerate(zip(slices,data)):
        for z,price,side in zip(K/F,p/(D*F),kind):
            j=int(np.searchsorted(x,z,side='right')-1); q=(z-x[j])/(x[j+1]-x[j]); target=price+(1-z if side=='PE' else 0.)
            row([(i*n+j,1-q),(i*n+j+1,q),(idx,-1)],target)
            row([(i*n+j,-(1-q)),(i*n+j+1,-q),(idx,-1)],-target);idx+=1
    matrix=coo_matrix((va,(ri,ci)),shape=(len(rhs),cols)).tocsr()
    bounds=([(1.,1.)]+[(0.,1.)]*(n-2)+[(0.,0.)])*m+[(0.,None)]*obs
    result=linprog(np.r_[np.zeros(m*n),np.ones(obs)],A_ub=matrix,b_ub=rhs,bounds=bounds,method='highs',options={'primal_feasibility_tolerance':1e-9,'dual_feasibility_tolerance':1e-9})
    if not result.success: return SurfaceFit(None,'lp_failed:'+str(result.status),'highs_lattice',None,result.nit,(),summary)
    model=CallLattice(times,tuple(x),tuple(tuple(v) for v in result.x[:m*n].reshape(m,n)))
    return SurfaceFit(model,'ok','highs_lattice',float(result.fun),result.nit,(),summary)


def local_variance(surface,k,T):
    """Exploratory Dupire diagnostic w_T/g at fixed log-forward moneyness.
    Undefined at expiry knots (piecewise interpolation), outside bracket and
    where density factor is too small. No dynamic simulation or hedge claim.
    """
    from .diagnostics import butterfly_factor
    ts=np.asarray(surface.maturities)
    if not np.isfinite(T) or not ts[0]<T<ts[-1] or np.min(abs(ts-T))<1e-10:
        raise ValueError('Local variance undefined at maturity knots or outside bracket')
    h=min(1e-5,np.min(abs(ts-T))/4)
    g=butterfly_factor(k,*surface.derivatives(k,T))
    dw=(surface.total_variance(k,T+h)-surface.total_variance(k,T-h))/(2*h)
    if (g<=1e-10).any() or (dw<-1e-9).any(): raise ValueError('Nonpositive density or negative calendar derivative')
    return dw/g
