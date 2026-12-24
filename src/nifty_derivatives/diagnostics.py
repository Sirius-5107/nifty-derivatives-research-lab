"""Static single-expiry price consistency diagnostics (not executable arbitrage)."""
from dataclasses import dataclass
import numpy as np
from .black import price_bounds


@dataclass(frozen=True)
class ShapeCheck:
    bound_violations: int
    monotonic_violations: int
    vertical_spread_violations: int
    convexity_violations: int
    price_count: int
    adjacent_count: int
    triple_count: int


def check_strike_shape(F,T,D,strikes,prices,kind,price_tol=1e-7,slope_tol=1e-10):
    K=np.asarray(strikes,dtype=float); P=np.asarray(prices,dtype=float)
    if K.ndim!=1 or P.shape!=K.shape or not len(K) or not np.isfinite(P).all() or (np.diff(K)<=0).any():
        raise ValueError("Require finite prices with sorted unique strikes")
    lo,hi=price_bounds(F,K,T,D,kind)
    slope=np.diff(P)/np.diff(K)
    mono=slope>slope_tol if kind=="CE" else slope<-slope_tol
    vertical=slope<-D-slope_tol if kind=="CE" else slope>D+slope_tol
    return ShapeCheck(int(((P<lo-price_tol)|(P>hi+price_tol)).sum()),int(mono.sum()),
                      int(vertical.sum()),int((np.diff(slope)<-slope_tol).sum()),len(K),len(slope),max(0,len(slope)-1))


def butterfly_factor(k,w,dw,ddw):
    """Gatheral-Jacquier g(k); a negative value implies negative density."""
    k,w,dw,ddw=np.broadcast_arrays(*[np.asarray(x,dtype=float) for x in (k,w,dw,ddw)])
    if not all(np.isfinite(x).all() for x in (k,w,dw,ddw)) or (w<=0).any():
        raise ValueError("Require finite derivatives and positive total variance")
    return (1-k*dw/(2*w))**2-(dw**2/4)*(1/w+1/4)+ddw/2


def log_moneyness_density(k,w,dw,ddw):
    """Risk-neutral density of log(S_T/F); not a physical-return forecast.
    Never clip negative density; raw SVI may fail. Integrate dk for mass,
    exp(k)*density dk for normalized forward moment.
    """
    g=butterfly_factor(k,w,dw,ddw)
    dminus=-np.asarray(k)/np.sqrt(w)-np.sqrt(w)/2
    return g*np.exp(-dminus**2/2)/np.sqrt(2*np.pi*w)


def calendar_check(total_variances,tol=1e-10):
    """Ordered expiry rows, common log-forward-moneyness columns."""
    w=np.asarray(total_variances,dtype=float)
    if w.ndim!=2 or min(w.shape)<1 or w.shape[0]<2 or not np.isfinite(w).all() or (w<=0).any():
        raise ValueError("Require positive total variances on at least two ordered expiries")
    d=np.diff(w,axis=0)
    return {"violations":int((d<-tol).sum()),"comparisons":int(d.size),"min_increment":float(d.min())}
