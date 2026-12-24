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
