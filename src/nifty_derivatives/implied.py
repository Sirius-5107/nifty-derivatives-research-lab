"""Bounded implied-volatility inversion with explicit failures (no clipping)."""
from dataclasses import dataclass
import math
import numpy as np
from scipy.optimize import brentq
from .black import black76, price_bounds


@dataclass(frozen=True)
class IVResult:
    volatility: float | None
    status: str
    repricing_error: float | None = None


def implied_volatility(price,F,K,T,D,kind):
    """Invert in total volatility sigma*sqrt(T) via Brent, using OTM extrinsic value.
    At the lower bound sigma=0 but not identifiable within price precision.
    Upper bound has no finite IV; expired prices do not identify IV.
    """
    try:
        if not math.isfinite(price):
            return IVResult(None,"invalid_input")
        lo,hi=price_bounds(F,K,T,D,kind)
        # Scale-aware floating precision only, not an empirical tick filter.
        tol=max(1e-12,32*np.finfo(float).eps*D*max(F,K))
        if price<lo-tol or price>hi+tol:
            return IVResult(None,"outside_bounds")
        if T==0:
            return IVResult(None,"expired")
        if price<=lo+tol:
            return IVResult(None,"lower_bound_unidentifiable")
        if price>=hi-tol:
            return IVResult(None,"upper_bound_unidentifiable")
        # Solve on OTM leg to avoid cancellation in deep ITM prices.
        target=price-lo
        otm="CE" if F<=K else "PE"
        def residual(w):
            return black76(F,K,1.,w,D,otm)-target
        upper=1.
        while residual(upper)<0 and upper<64.:
            upper*=2.
        if residual(upper)<0:
            return IVResult(None,"no_bracket")
        w=brentq(residual,0.,upper,xtol=1e-13,rtol=1e-14,maxiter=200)
        sigma=w/math.sqrt(T)
        error=black76(F,K,T,sigma,D,kind)-price
        return IVResult(sigma,"ok",error)
    except (ValueError,TypeError,OverflowError,FloatingPointError,RuntimeError):
        return IVResult(None,"invalid_or_solver_failure")
