"""Exploratory Dupire pricing on smooth SSVI surfaces, zero carry and rates.

Only fitted positive maturities and an explicitly specified short-end continuation
are supported. All local variances are checked, never capped or silently repaired.
PDE boundaries are finite-domain approximations, not exact extrapolation of prices.
"""
from dataclasses import dataclass
import numpy as np
from scipy.linalg import solve_banded
from .svi import SSVI
from .surface_extensions import PowerSSVI, ExtendedSSVI
from .diagnostics import butterfly_factor


def _knot_parameters(surface):
    """Return theta, psi=theta*phi and q=rho*psi at the positive knots."""
    if not isinstance(surface,(SSVI,PowerSSVI,ExtendedSSVI)):
        raise TypeError('Only smooth SSVI, PowerSSVI and ExtendedSSVI supported')
    ts=np.asarray(surface.maturities,dtype=float); theta=np.asarray(surface.theta,dtype=float)
    if isinstance(surface,ExtendedSSVI):
        l=np.asarray(surface.left,dtype=float); r=np.asarray(surface.right,dtype=float)
        psi=(l+r)/2; q=(r-l)/2
    else:
        exponent=1-surface.gamma if isinstance(surface,PowerSSVI) else .5
        psi=surface.eta*(theta/(1+theta))**exponent
        q=surface.rho*psi
    return ts,theta,psi,q


def _parameters(surface,t):
    ts,theta,psi,q=_knot_parameters(surface)
    if not np.isfinite(t) or not 0<t<=ts[-1]:
        raise ValueError('Local volatility requires 0 < time <= last fitted maturity')
    if t<ts[0]:
        # Continuation not identified by the first observed expiry: scale all
        # three slice parameters linearly to zero (preserves sufficient bounds).
        slopes=np.array([theta[0],psi[0],q[0]])/ts[0]
        return slopes*t,slopes
    # At a knot use its right derivative; only the last knot uses left.
    j=min(np.searchsorted(ts,t,side='right'),len(ts)-1); i=j-1
    dt=ts[j]-ts[i]; theta_slope=(theta[j]-theta[i])/dt
    th=theta[i]+theta_slope*(t-ts[i])
    if isinstance(surface,ExtendedSSVI):
        ps=(psi[j]-psi[i])/dt; qs=(q[j]-q[i])/dt
        return np.array([th,psi[i]+ps*(t-ts[i]),q[i]+qs*(t-ts[i])]),np.array([theta_slope,ps,qs])
    exponent=1-surface.gamma if isinstance(surface,PowerSSVI) else .5
    p=surface.eta*(th/(1+th))**exponent
    ps=p*exponent*theta_slope/(th*(1+th))
    return np.array([th,p,surface.rho*p]),np.array([theta_slope,ps,surface.rho*ps])


def dupire_local_variance(surface,k,t):
    """Return w_t/g at fixed forward log-moneyness, zero carry/rates.

    Analytic piecewise maturity derivative; one-sided at maturity knots. Time
    zero is not evaluated. Invalid total variance, density or calendar slope
    raises; there is no hidden volatility clipping or repair.
    """
    k=np.asarray(k,dtype=float)
    if not np.isfinite(k).all(): raise ValueError('Nonfinite log-moneyness')
    (theta,psi,q),(dt,dp,dq)=_parameters(surface,t)
    rho=q/psi if psi>0 else 0.
    z=psi*k+rho*theta
    h=np.hypot(z,theta*np.sqrt(1-rho*rho))
    w=(theta+q*k+h)/2
    dw=(q+psi*z/h)/2
    ddw=psi**2*theta**2*(1-rho*rho)/(2*h**3)
    wt=(dt+dq*k+(theta*dt+(dt*q+theta*dq)*k+psi*dp*k*k)/h)/2
    g=butterfly_factor(k,w,dw,ddw)
    if (g<=1e-10).any() or (wt<0).any() or not np.isfinite(wt).all():
        raise ValueError('Invalid density factor or negative calendar slope in local volatility')
    lv=wt/g
    if not np.isfinite(lv).all(): raise ValueError('Nonfinite local variance')
    return lv


def _mesh(surface,T,n_space,n_time,log_bound,extra_times=()):
    ts,_,_,_=_knot_parameters(surface)
    if not np.isfinite(T) or not 0<T<=ts[-1] or not isinstance(n_space,int) or n_space<21 or n_space%2==0 or not isinstance(n_time,int) or n_time<2 or not np.isfinite(log_bound) or log_bound<=0:
        raise ValueError('Invalid maturity or grid: odd n_space >=21, n_time >=2, positive log_bound')
    extras=np.asarray(extra_times,dtype=float)
    if extras.ndim!=1 or not np.isfinite(extras).all() or (extras<0).any() or (extras>T).any(): raise ValueError('Extra grid times must lie in [0,T]')
    # Keep explicit maturity and hedge knots. Drop floating duplicate base grid
    # values in their vicinity to avoid effectively zero time steps.
    required=np.unique(np.r_[0.,T,ts[(ts>0)&(ts<T)],extras])
    base=np.linspace(0.,T,n_time+1)
    base=base[np.min(abs(base[:,None]-required[None,:]),axis=1)>1e-13*max(1.,T)]
    times=np.sort(np.r_[required,base]); x=np.linspace(-log_bound,log_bound,n_space)
    if np.diff(times).min()<1e-14*max(1.,T): raise ValueError('Explicit time knots too close numerically')
    if x[1]-x[0]>=2: raise ValueError('Log grid too coarse for monotone diffusion stencil')
    return times,x


def _step(old,x,v,dt,implicit):
    """Theta step using central discretization of .5*v*(d_xx-d_x)."""
    dx=x[1]-x[0]; var=v[1:-1]/2
    lower=var*(1/dx**2+1/(2*dx)); diag=-2*var/dx**2; upper=var*(1/dx**2-1/(2*dx))
    rhs=old[1:-1]+(1-implicit)*dt*(lower*old[:-2]+diag*old[1:-1]+upper*old[2:])
    rhs[0]+=implicit*dt*lower[0]*old[0]; rhs[-1]+=implicit*dt*upper[-1]*old[-1]
    band=np.zeros((3,len(diag))); band[0,1:]=-implicit*dt*upper[:-1]
    band[1]=1-implicit*dt*diag; band[2,:-1]=-implicit*dt*lower[1:]
    out=old.copy(); out[1:-1]=solve_banded((1,1),band,rhs,check_finite=True)
    if not np.isfinite(out).all(): raise ValueError('Nonfinite PDE output')
    return out


def forward_calls(surface,T,strikes,spot0=100.,n_space=401,n_time=160,log_bound=1.5):
    """Solve forward Dupire call PDE; undiscounted prices in spot units.

    Normalized strike x=ln(K/spot0), initial payoff (1-e^x)^+; fixed low/high
    boundaries intrinsic and zero. CN with two initial fully implicit steps.
    Linear log-grid interpolation; no extrapolation outside the finite domain.
    """
    if not np.isfinite(spot0) or spot0<=0: raise ValueError('Positive finite spot0 required')
    K=np.asarray(strikes,dtype=float)
    if not np.isfinite(K).all() or (K<=0).any(): raise ValueError('Positive finite strikes required')
    times,x=_mesh(surface,T,n_space,n_time,log_bound)
    k=np.log(K/spot0)
    if (k<x[0]).any() or (k>x[-1]).any(): raise ValueError('Strike outside finite PDE domain')
    c=np.maximum(1-np.exp(x),0.)
    for i,(a,b) in enumerate(zip(times[:-1],times[1:])):
        v=dupire_local_variance(surface,x,(a+b)/2)
        c=_step(c,x,v,b-a,1. if i<2 else .5)
    return spot0*np.interp(k,x,c)


@dataclass(frozen=True)
class BackwardCallGrid:
    times: np.ndarray
    log_spots: np.ndarray
    prices: np.ndarray
    spot0: float
    strike: float

    def _index(self,t):
        if not np.isfinite(t): raise ValueError('Nonfinite query time')
        i=int(np.argmin(abs(self.times-t)))
        if abs(self.times[i]-t)>1e-12: raise ValueError('Query time must be on PDE grid')
        return i

    def _spots(self,S):
        S=np.asarray(S,dtype=float)
        if not np.isfinite(S).all() or (S<=0).any(): raise ValueError('Positive finite spot required')
        y=np.log(S/self.spot0)
        if (y<self.log_spots[0]).any() or (y>self.log_spots[-1]).any(): raise ValueError('Spot outside finite PDE domain')
        return y

    def price(self,t,S):
        y=self._spots(S); i=self._index(t)
        if i==len(self.times)-1: return np.maximum(np.asarray(S,dtype=float)-self.strike,0.)
        return np.interp(y,self.log_spots,self.prices[i])

    def delta(self,t,S):
        y=self._spots(S); i=self._index(t)
        if i==len(self.times)-1:
            if (np.asarray(S)==self.strike).any(): raise ValueError('Terminal delta undefined at strike')
            return (np.asarray(S)>self.strike).astype(float)
        Sgrid=self.spot0*np.exp(self.log_spots)
        delta=np.gradient(self.prices[i],self.log_spots,edge_order=2)/Sgrid
        return np.interp(y,self.log_spots,delta)


def backward_call_grid(surface,T,strike,spot0=100.,n_space=401,n_time=160,log_bound=1.5,hedge_times=None):
    """Conditional zero-rate call PDE on absolute calendar times and spot.

    Midpoint local variance on each backward step; terminal payoff (S-K)^+.
    Approximate fixed boundaries 0 and Smax-K. Specify hedge_times for exact
    slices, not time extrapolation. Values at all numerical times retained.
    """
    if not np.isfinite([spot0,strike]).all() or min(spot0,strike)<=0: raise ValueError('Positive finite spot and strike required')
    times,y=_mesh(surface,T,n_space,n_time,log_bound,() if hedge_times is None else hedge_times)
    S=spot0*np.exp(y)
    if not S[0]<strike<S[-1]: raise ValueError('Strike must lie strictly inside finite PDE domain')
    price=np.empty((len(times),len(y))); price[-1]=np.maximum(S-strike,0.)
    for i in range(len(times)-2,-1,-1):
        a,b=times[i:i+2]; v=dupire_local_variance(surface,y,(a+b)/2)
        price[i]=_step(price[i+1],y,v,b-a,1. if i>=len(times)-3 else .5)
    return BackwardCallGrid(times,y,price,float(spot0),float(strike))
