"""Causal per-unit futures hedge deltas with explicit smile conventions.

These adapters consume one already fitted *decision-session* snapshot. They do
not choose the contract, read a later observation, fit models or execute trades.
All derivatives hold date, maturity and discount fixed. The simulation caller
must enforce its own execution lag, lots, spreads, failure policy and funding.
"""
from dataclasses import dataclass
import numpy as np

from .black import black76, forward_greeks
from .implied import implied_volatility
from .dynamics import HestonParams, BatesParams, delta as dynamic_delta


HEDGE_MODELS = ("atm", "quadratic", "ssvi", "essvi", "heston", "bates")


@dataclass(frozen=True)
class HedgeDelta:
    """Positive/negative *option* sensitivity, not a signed portfolio target.

    A long position of Q option units requires -Q*futures_delta underlying
    futures units (before rounding to exchange lots). The two finite-difference
    diagnostics refer to the option's own forward, before the carry chain rule.
    """
    futures_delta: float
    forward_delta: float
    model_price: float
    implied_vol: float | None
    convention: str
    chain_rule: float
    finite_difference: float
    fd_disagreement: float
    outside_black_bounds: bool


def _inputs(target, mark, hedge_forward, relative_bump):
    F, K, T, D = map(float, (target.F, mark.strike, target.T, target.D))
    if (not np.isfinite([F, K, T, D, relative_bump]).all()
            or min(F, K, T, D) <= 0 or mark.kind not in ("CE", "PE")
            or not 1e-6 <= relative_bump <= 1e-2):
        raise ValueError("Invalid hedge inputs or relative derivative bump")
    if hedge_forward is None:
        ratio = 1.0
    else:
        hedge_forward = float(hedge_forward)
        if not np.isfinite(hedge_forward) or hedge_forward <= 0:
            raise ValueError("Hedge futures forward must be positive and finite")
        ratio = F / hedge_forward
        if not np.isfinite(ratio) or ratio <= 0:
            raise ValueError("Invalid option-to-hedge forward ratio")
    return F, K, T, D, mark.kind, ratio


def _bracket(times, T):
    """Exact maturity or interior bracket; no short/long dated extrapolation."""
    times = tuple(sorted(times))
    if not times or T < times[0] or T > times[-1]:
        raise ValueError("Maturity beyond training support")
    i = int(np.searchsorted(times, T))
    return (times[i],) if times[i] == T else times[i-1:i+1]


def _check_k(k, lo, hi):
    if (lo is None or hi is None or not np.isfinite([lo, hi]).all()
            or not lo - 1e-12 <= k <= hi + 1e-12):
        raise ValueError("Log-moneyness beyond training support")


def _base_sigma_slope(fit, name, F, K, T):
    """Return volatility and d sigma / d log(K/F), at fixed calibration."""
    k = np.log(K/F)
    if not fit:
        raise ValueError("No fitted baseline")
    ts = _bracket(fit, T)
    values = []
    for t in ts:
        b = fit[t]
        _check_k(k, b.k_min, b.k_max)
        vol = b.volatility(b.forward*np.exp(k), name)
        if name == "atm":
            slope = 0.
        else:
            _, beta, gamma = b.log_vol_coefficients
            slope = vol*(beta+2*gamma*k)
        values.append((vol, slope))
    if len(ts) == 1:
        return values[0]
    # Interpolate variance (not vol) as in the existing baseline pricer.
    u = (T-ts[0])/(ts[1]-ts[0])
    (vl, sl), (vr, sr) = values
    w = (1-u)*ts[0]*vl**2+u*ts[1]*vr**2
    w_k = (1-u)*2*ts[0]*vl*sl+u*2*ts[1]*vr*sr
    sigma = np.sqrt(w/T)
    return sigma, w_k/(2*T*sigma)


def _check_surface_support(fit, F, K, T):
    if fit.model is None:
        raise ValueError("No fitted surface or dynamic model")
    training = {s.maturity: s for s in fit.training}
    times = _bracket(training, T)
    k = np.log(K/F)
    for t in times:
        summary = training[t]
        _check_k(k, summary.k_min, summary.k_max)


def _surface_sigma_slope(fit, F, K, T):
    _check_surface_support(fit, F, K, T)
    w, w_k, _ = fit.model.derivatives(np.log(K/F), T)
    if not np.isfinite([w, w_k]).all() or w <= 0:
        raise ValueError("Unidentifiable fitted smile volatility")
    sigma = np.sqrt(w/T)
    return sigma, w_k/(2*T*sigma)


def _black_greeks(F, K, T, D, sigma, kind):
    if not np.isfinite(sigma) or sigma <= 0:
        raise ValueError("Invalid hedge volatility")
    return forward_greeks(F, K, T, float(sigma), -np.log(D)/T, kind)


def _market_iv(value, F, K, T, D, kind):
    iv = implied_volatility(value, F, K, T, D, kind)
    if iv.status != "ok" or iv.volatility is None or iv.volatility <= 0:
        raise ValueError("Black implied volatility unavailable: "+iv.status)
    return float(iv.volatility)


def _result(F, K, D, kind, ratio, relative_bump, val, sigma, delta,
            convention, reprice, *, fd_atol=5e-5, fd_rtol=5e-4):
    # Two central differences with step halving. Also independently compare the
    # analytic derivative to both estimates, rather than clipping outliers.
    h = relative_bump*F
    d1 = (reprice(F+h)-reprice(F-h))/(2*h)
    d2 = (reprice(F+h/2)-reprice(F-h/2))/h
    diff = max(abs(d1-d2), abs(delta-d1), abs(delta-d2))
    tol = fd_atol+fd_rtol*max(abs(delta), abs(d2))
    if (not np.isfinite([val, delta, d1, d2, diff, ratio*delta]).all()
            or diff > tol):
        raise ValueError("Hedge delta finite-difference check did not converge")
    lo, hi = (0., D) if kind == "CE" else (-D, 0.)
    # Static quadratic smiles do not guarantee shape. Explicitly flag an
    # out-of-bound model derivative instead of silently clipping its hedge.
    outside = bool(delta < lo-tol or delta > hi+tol)
    return HedgeDelta(float(ratio*delta), float(delta), float(val),
                      None if sigma is None else float(sigma), convention,
                      float(ratio), float(d2), float(diff), outside)


def hedge_delta(fits, name, target, mark, convention=None, hedge_forward=None,
                relative_bump=1e-4):
    """Delta of a model fitted on the decision date; mark.price is never read.

    target supplies the option-expiry forward F, maturity T and discount D.
    Defaults: atm=sticky_strike; quadratic/ssvi/essvi=sticky_moneyness (fixed
    calibrated smile against log(K/F), NOT fixed strike or literal fixed delta);
    heston/bates=fixed_state (all stochastic model parameters and latent v0 held).
    Explicit sticky_strike freezes the fitted Black IV at the original strike.
    Lattice not supported: its piecewise slope can jump at a strike knot.

    Default hedge instrument is the same-expiry forward. For an actual different
    maturity future, pass its decision-date price `hedge_forward=H` explicitly.
    This assumes proportional shocks, F/H fixed locally, so dV/dH=(dV/dF)*F/H.
    Cross-expiry basis risk is not removed; no carry forecast or beta is inferred.
    A frozen-state dynamic delta is not a minimum-variance or variance-hedged delta.
    """
    F, K, T, D, kind, ratio = _inputs(target, mark, hedge_forward, relative_bump)
    if name not in HEDGE_MODELS or name not in fits:
        raise ValueError("Unsupported or unavailable hedge model: "+str(name))
    dynamic = name in ("heston", "bates")
    default = "fixed_state" if dynamic else ("sticky_strike" if name == "atm" else "sticky_moneyness")
    convention = default if convention is None else convention
    permitted = ("sticky_strike", "fixed_state") if dynamic else ("sticky_strike", "sticky_moneyness")
    if convention not in permitted:
        raise ValueError("Unsupported hedge convention for model")
    fit = fits[name]
    if dynamic:
        _check_surface_support(fit, F, K, T)
        expected = HestonParams if name == "heston" else BatesParams
        if not isinstance(fit.model, expected):
            raise ValueError("Wrong dynamic model type")
        val = float(fit.price(F, K, T, D, kind))
        if convention == "fixed_state":
            def reprice(bumped):
                _check_surface_support(fit, bumped, K, T)
                return fit.price(bumped, K, T, D, kind)
            delta = float(dynamic_delta(fit.model, F, K, T, D, kind))
            # IV is diagnostic only for the fixed-state delta; it can fail in
            # deep tails without invalidating a well-converged Fourier delta.
            iv = implied_volatility(val, F, K, T, D, kind)
            sigma = float(iv.volatility) if iv.status == "ok" else None
        else:
            sigma = _market_iv(val, F, K, T, D, kind)
            delta = _black_greeks(F, K, T, D, sigma, kind).delta
            reprice = lambda bumped: black76(bumped, K, T, sigma, D, kind)
    else:
        def sigma_slope(bumped):
            if name in ("atm", "quadratic"):
                return _base_sigma_slope(fit, name, bumped, K, T)
            return _surface_sigma_slope(fit, bumped, K, T)
        sigma, sigma_k = sigma_slope(F)
        val = black76(F, K, T, sigma, D, kind)
        greek = _black_greeks(F, K, T, D, sigma, kind)
        if convention == "sticky_strike":
            delta = greek.delta
            reprice = lambda bumped: black76(bumped, K, T, sigma, D, kind)
        else:
            # Log-moneyness derivative dk/dF=-1/F. A skew adds the vega term.
            delta = greek.delta-greek.vega*sigma_k/F
            reprice = lambda bumped: black76(bumped, K, T, sigma_slope(bumped)[0], D, kind)
    return _result(F, K, D, kind, ratio, relative_bump, val, sigma, delta,
                   convention, reprice)


def observed_iv_delta(target, mark, hedge_forward=None, relative_bump=1e-4):
    """Strong Black comparator, invert this decision-day option's observed mark.

    This is intentionally NOT an independent held-out price prediction. The
    execution caller must use the prior observed session's option mark (and
    forward/rates) to form the hedge decision; never pass the fill day's mark.
    No smile support is inferred; unidentifiable market implied vols raise.
    """
    F, K, T, D, kind, ratio = _inputs(target, mark, hedge_forward, relative_bump)
    sigma = _market_iv(mark.price, F, K, T, D, kind)
    val = black76(F, K, T, sigma, D, kind)
    delta = _black_greeks(F, K, T, D, sigma, kind).delta
    return _result(F, K, D, kind, ratio, relative_bump, val, sigma, delta,
                   "observed_iv_sticky_strike",
                   lambda bumped: black76(bumped, K, T, sigma, D, kind))
