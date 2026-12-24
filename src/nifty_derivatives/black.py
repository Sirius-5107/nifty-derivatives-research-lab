"""Stable discounted Black-76 pricing and explicit forward/spot Greek conventions.

All prices are per underlying unit; volatility and rates are annual decimals.
Maturity uses ACT/365F years. The discounted-forward numeraire convention
keeps dividends/carry separate from option valuation.
"""
from dataclasses import dataclass
from datetime import date, datetime
import numpy as np
from scipy.special import ndtr, log_ndtr


def _scalar(a):
    return float(a) if np.ndim(a) == 0 else a


def _broadcast(F,K,T,sigma,D,kind):
    vals = np.broadcast_arrays(*[np.asarray(x,dtype=float) for x in (F,K,T,sigma,D)], np.asarray(kind))
    F,K,T,sigma,D,kind = vals
    if not all(np.isfinite(x).all() for x in (F,K,T,sigma,D)):
        raise ValueError("Inputs must be finite")
    if (F<=0).any() or (K<=0).any() or (D<=0).any() or (T<0).any() or (sigma<0).any():
        raise ValueError("F,K,D positive; T and sigma nonnegative")
    if not np.isin(kind, ["CE","PE"]).all():
        raise ValueError("kind must be CE or PE")
    if ((T==0)&(D!=1)).any():
        raise ValueError("At expiry the discount factor must equal one")
    return F,K,T,sigma,D,kind


def _log_difference(a,b):
    """exp(a)-exp(b) when a>=b; stable for close log-probabilities."""
    with np.errstate(over="ignore",under="ignore",invalid="ignore",divide="ignore"):
        diff = np.minimum(b-a,0.)
        result = np.exp(a)*(-np.expm1(diff))
    return np.where(np.isneginf(a),0.,result)


def black76(F,K,T,sigma,D,kind):
    """Discounted European option value. NumPy broadcastable, scalar in/out."""
    F,K,T,sigma,D,kind = _broadcast(F,K,T,sigma,D,kind)
    w = sigma*np.sqrt(T)
    if not np.isfinite(w).all():
        raise ValueError("Total volatility overflow")
    active = w>0
    safe_w=np.where(active,w,1.)
    log_fk=np.log(F)-np.log(K)
    d1=log_fk/safe_w+.5*safe_w
    d2=log_fk/safe_w-.5*safe_w
    # Calculate the OTM leg only, recovering ITM with exact parity.
    c_otm=_log_difference(np.log(F)+log_ndtr(d1),np.log(K)+log_ndtr(d2))
    p_otm=_log_difference(np.log(K)+log_ndtr(-d2),np.log(F)+log_ndtr(-d1))
    otm=np.where(F<=K,c_otm,p_otm)
    otm=np.where(active,np.maximum(otm,0.),0.)
    intrinsic=np.where(kind=="CE",np.maximum(F-K,0.),np.maximum(K-F,0.))
    return _scalar(D*(intrinsic+otm))


def price_bounds(F,K,T,D,kind):
    F,K,T,_,D,kind=_broadcast(F,K,T,0.,D,kind)
    lo=D*np.where(kind=="CE",np.maximum(F-K,0.),np.maximum(K-F,0.))
    hi=np.where(T==0,lo,D*np.where(kind=="CE",F,K))
    return _scalar(lo),_scalar(hi)


def black_scholes(S,K,T,sigma,r,q,kind):
    """BSM via F=S*exp((r-q)T), D=exp(-rT); supports continuous dividend yield."""
    S,K,T,sigma,r,q=np.broadcast_arrays(*[np.asarray(x,dtype=float) for x in (S,K,T,sigma,r,q)])
    if not all(np.isfinite(x).all() for x in (S,K,T,sigma,r,q)) or (S<=0).any():
        raise ValueError("Invalid spot/rates")
    with np.errstate(over="ignore",under="ignore"):
        F=S*np.exp((r-q)*T); D=np.exp(-r*T)
    return black76(F,K,T,sigma,D,kind)


@dataclass(frozen=True)
class Greeks:
    delta: float
    gamma: float
    vega: float
    theta: float
    rho: float


def _greek_inputs(F,K,T,sigma,r,kind):
    if not all(np.isfinite([F,K,T,sigma,r])) or min(F,K,T,sigma)<=0 or kind not in ("CE","PE"):
        raise ValueError("Greeks require positive F,K,T,sigma and finite rate; undefined at degenerate limits")
    D=np.exp(-r*T)
    w=sigma*np.sqrt(T)
    d1=(np.log(F)-np.log(K))/w + .5*w
    d2=d1-w
    pdf=np.exp(-.5*d1*d1)/np.sqrt(2*np.pi)
    return D,d1,d2,pdf


def forward_greeks(F,K,T,sigma,r,kind):
    """Derivatives w.r.t. F; theta=-dV/dT fixed F,r; rho=dV/dr fixed F.
    Vega/rho per unit decimal (divide by 100 for one vol/rate percentage point).
    """
    D,d1,d2,pdf=_greek_inputs(F,K,T,sigma,r,kind)
    val=black76(F,K,T,sigma,D,kind)
    delta=D*(ndtr(d1) if kind=="CE" else -ndtr(-d1))
    vega=D*F*pdf*np.sqrt(T)
    return Greeks(float(delta),float(D*pdf/(F*sigma*np.sqrt(T))),float(vega),
                  float(r*val-D*F*pdf*sigma/(2*np.sqrt(T))),float(-T*val))


def spot_greeks(S,K,T,sigma,r,q,kind):
    """BSM derivatives w.r.t S, fixed r,q; theta=-dV/dT, rho varies r at fixed S,q."""
    if not np.isfinite(S) or S<=0 or not np.isfinite(q):
        raise ValueError("Invalid spot/dividend rate")
    F=S*np.exp((r-q)*T)
    D,d1,d2,pdf=_greek_inputs(F,K,T,sigma,r,kind)
    forward=forward_greeks(F,K,T,sigma,r,kind)
    carry=F/S
    # Chain rule: F(T,r,S) changes when T,r,S changes.
    return Greeks(forward.delta*carry,forward.gamma*carry**2,forward.vega,
                  forward.theta-forward.delta*F*(r-q),
                  forward.rho+forward.delta*F*T)


def act365f(trade_date,expiry_date):
    """Date-only convention. Reject timestamps rather than invent intraday expiry time."""
    if not all(isinstance(x,date) and not isinstance(x,datetime) for x in (trade_date,expiry_date)):
        raise TypeError("Pass date objects (not datetime timestamps)")
    days=(expiry_date-trade_date).days
    if days<0:
        raise ValueError("Expiry precedes valuation date")
    return days/365.
