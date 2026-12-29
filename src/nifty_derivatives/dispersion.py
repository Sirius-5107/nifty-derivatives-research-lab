"""Variance-dispersion identities, not tradable options portfolio returns."""
import numpy as np

def _weights(w, n):
    w=np.asarray(w,dtype=float)
    if w.shape != (n,) or not np.all(np.isfinite(w)) or np.any(w<0) or not np.isclose(w.sum(),1):
        raise ValueError("Nonnegative normalized point-in-time weights required")
    return w

def index_variance(w, cov):
    cov=np.asarray(cov,dtype=float)
    if cov.ndim!=2 or cov.shape[0]!=cov.shape[1] or not np.isfinite(cov).all():
        raise ValueError("Invalid covariance")
    w=_weights(w,len(cov))
    if not np.allclose(cov,cov.T,rtol=0,atol=1e-10) or np.min(np.linalg.eigvalsh(cov)) < -1e-10:
        raise ValueError("Require symmetric positive-semidefinite covariance")
    return float(w@cov@w)

def implied_average_correlation(w, vols, idx_var):
    vols=np.asarray(vols,dtype=float)
    if vols.ndim!=1 or not np.isfinite(vols).all() or np.any(vols<=0) or not np.isfinite(idx_var) or idx_var<0:
        raise ValueError("Positive vols and nonnegative index variance required")
    w=_weights(w,len(vols))
    a=w*vols
    diag=np.sum(a*a)
    denom=a.sum()**2-diag
    if denom<=1e-14:
        raise ValueError("At least two positive-weight constituents required")
    # Weighted pairwise correlation, not necessarily an equicorrelation matrix.
    rho=(idx_var-diag)/denom
    lo=max(0.,2*a.max()-a.sum())**2
    hi=a.sum()**2
    if idx_var<lo-1e-10 or idx_var>hi+1e-10:
        raise ValueError("Impossible index variance for fixed constituents")
    return float(rho)

def realized_second_moment(w, returns, periods_per_year=252):
    """Zero-mean annualized second moments, using synchronous arithmetic returns."""
    x=np.asarray(returns,dtype=float)
    if x.ndim!=2 or not len(x) or not np.isfinite(x).all():
        raise ValueError("Require complete aligned return matrix")
    if not np.isfinite(periods_per_year) or periods_per_year<=0:
        raise ValueError("Invalid annualization")
    w=_weights(w,x.shape[1])
    cov=x.T@x/len(x)*periods_per_year
    idx=index_variance(w,cov)
    direct=np.mean((x@w)**2)*periods_per_year
    if not np.isclose(idx,direct,rtol=1e-10,atol=1e-12):
        raise ArithmeticError("Index variance identity failed")
    return np.diag(cov).copy(),idx,cov

def dispersion_proxy(w, implied_vols, implied_index_variance, constituent_rv, index_rv):
    """Long constituent variance with w^2 notionals and short index variance.

    Hypothetical payoff per unit index variance notional, no option pricing
    or rebalancing. Positive = implied covariance exceeds realized covariance.
    """
    vols=np.asarray(implied_vols,dtype=float)
    ivcorr=implied_average_correlation(w,vols,implied_index_variance)
    rv=np.asarray(constituent_rv,dtype=float)
    if rv.shape!=vols.shape or not np.isfinite(rv).all() or np.any(rv<=0) or not np.isfinite(index_rv) or index_rv<0:
        raise ValueError("Require positive finite realized constituent variance")
    w=_weights(w,len(vols))
    realized_corr=implied_average_correlation(w,np.sqrt(rv),index_rv)
    diag_implied=float(np.sum(w*w*vols*vols))
    diag_real=float(np.sum(w*w*rv))
    proxy=float((implied_index_variance-diag_implied)-(index_rv-diag_real))
    # Check sign/exposure via independent long-minus-short calculation.
    check=float(np.sum(w*w*(rv-vols*vols))-(index_rv-implied_index_variance))
    if not np.isclose(proxy,check,atol=1e-12):
        raise ArithmeticError("Dispersion identity failed")
    return dict(proxy=proxy,implied_average_correlation=ivcorr,realized_average_correlation=realized_corr)
