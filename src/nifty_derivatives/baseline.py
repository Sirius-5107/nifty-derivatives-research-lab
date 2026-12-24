"""Train-only forward extraction and simple per-expiry volatility baselines."""
from dataclasses import dataclass
import numpy as np
from scipy.optimize import least_squares
from .black import black76
from .implied import implied_volatility


@dataclass(frozen=True)
class Mark:
    strike: float
    kind: str
    price: float


@dataclass(frozen=True)
class ForwardEstimate:
    forward: float
    matched_strikes: int
    median_absolute_deviation: float


def _validate(marks):
    marks=tuple(marks)
    keys=set()
    for m in marks:
        if not np.isfinite([m.strike,m.price]).all() or m.strike<=0 or m.price<0 or m.kind not in ("CE","PE"):
            raise ValueError("Invalid option mark")
        key=(m.strike,m.kind)
        if key in keys:
            raise ValueError("Duplicate strike-kind key")
        keys.add(key)
    return marks


def strike_split(marks, folds=3, holdout_fold=1):
    """Deterministic strike-rank split. Both option types at K always share a fold."""
    marks=_validate(marks)
    if folds<2 or not 0<=holdout_fold<folds:
        raise ValueError("Invalid folds")
    strikes=sorted({m.strike for m in marks})
    held={k for i,k in enumerate(strikes) if i%folds==holdout_fold}
    return tuple(m for m in marks if m.strike not in held),tuple(m for m in marks if m.strike in held)


def parity_forward(training_marks,D,min_pairs=3):
    """Externally anchored D, robust median over TRAINING pairs only."""
    if not np.isfinite(D) or D<=0 or min_pairs<1:
        raise ValueError("Invalid discount/pair requirement")
    pairs={}
    for m in _validate(training_marks):
        pairs.setdefault(m.strike,{})[m.kind]=m.price
    vals=np.array([k+(p["CE"]-p["PE"])/D for k,p in pairs.items() if set(p)=={"CE","PE"}])
    if len(vals)<min_pairs:
        raise ValueError("Insufficient training call-put pairs")
    F=float(np.median(vals))
    if F<=0 or not np.isfinite(F):
        raise ValueError("Invalid inferred forward")
    return ForwardEstimate(F,len(vals),float(np.median(abs(vals-F))))


@dataclass(frozen=True)
class Baselines:
    forward: float
    maturity: float
    discount: float
    atm_vol: float
    log_vol_coefficients: tuple[float,float,float] | None
    k_min: float
    k_max: float
    training_count: int
    atm_strike: float
    fit_status: str
    objective_scale: float
    input_mark_count: int
    training_strike_count: int
    excluded_missing_otm: int
    iv_status_counts: tuple[tuple[str,int], ...]

    def volatility(self,strike,model,allow_extrapolation=False):
        if not np.isfinite(strike) or strike<=0:
            raise ValueError("Invalid strike")
        k=float(np.log(strike/self.forward))
        if model=="atm":
            return self.atm_vol
        if model!="quadratic":
            raise ValueError("Unknown baseline")
        if self.log_vol_coefficients is None:
            raise ValueError("Quadratic fit failed")
        if not allow_extrapolation and not self.k_min-1e-12<=k<=self.k_max+1e-12:
            raise ValueError("Strike beyond training support")
        a,b,c=self.log_vol_coefficients
        return float(np.exp(a+b*k+c*k*k))

    def price(self,strike,kind,model,allow_extrapolation=False):
        vol=self.volatility(strike,model,allow_extrapolation)
        return black76(self.forward,strike,self.maturity,vol,self.discount,kind)


def training_otm(training_marks,F,T,D):
    """Shared OTM selection and IV exclusions; all models see the same marks."""
    marks=_validate(training_marks)
    if not np.isfinite([F,T,D]).all() or min(F,T,D)<=0:
        raise ValueError("Invalid forward, maturity or discount")
    # One side per strike (ATM CE preferred; PE fallback when CE missing).
    bystrike={}
    for m in marks:
        bystrike.setdefault(m.strike,{})[m.kind]=m
    chosen=[]
    missing_otm=0
    iv_status={}
    for k,sides in sorted(bystrike.items()):
        desired="CE" if k>=F else "PE"
        if desired not in sides:
            if k==F and sides: desired=next(iter(sides))
            else:
                missing_otm+=1
                continue
        m=sides[desired]
        iv=implied_volatility(m.price,F,k,T,D,m.kind)
        iv_status[iv.status]=iv_status.get(iv.status,0)+1
        if iv.status=="ok":
            chosen.append((m,iv.volatility))
    return chosen,len(marks),len(bystrike),missing_otm,tuple(sorted(iv_status.items()))


def fit_baselines(training_marks,F,T,D,objective_scale=.001):
    """One snapshot/expiry, external or train-only F. OTM marks only for fitting.
    ATM nearest valid implied vol; quadratic log-vol calibrated by soft-L1
    price errors divided by DF, equal contract weight. No test data input.
    """
    if not np.isfinite([F,T,D,objective_scale]).all() or min(F,T,D,objective_scale)<=0:
        raise ValueError("Invalid forward, maturity or scale")
    chosen,input_count,strike_count,missing_otm,iv_status=training_otm(training_marks,F,T,D)
    if not chosen:
        raise ValueError("No identifiable training OTM volatility")
    atm,atmvol=min(chosen,key=lambda mi:(abs(np.log(mi[0].strike/F)),mi[0].strike))
    K=np.array([m.strike for m,_ in chosen]); k=np.log(K/F)
    prices=np.array([m.price for m,_ in chosen]); kind=np.array([m.kind for m,_ in chosen])
    coeff=None
    status="insufficient_training_strikes"
    if len(K)>=3:
        # Broad deterministic coefficient bounds are numerical guards, not tuned empirical filters.
        lb=np.array([np.log(.001),-10.,-25.])
        ub=np.array([np.log(5.),10.,25.])
        initial=np.array([np.clip(np.log(atmvol),lb[0]+1e-8,ub[0]-1e-8),0.,0.])
        def residual(x):
            vol=np.exp(x[0]+x[1]*k+x[2]*k*k)
            return (black76(F,K,T,vol,D,kind)-prices)/(D*F)
        try:
            fit=least_squares(residual,initial,bounds=(lb,ub),loss="soft_l1",f_scale=objective_scale,
                              max_nfev=1500,ftol=1e-12,xtol=1e-12,gtol=1e-12)
            if fit.success and np.isfinite(fit.x).all():
                coeff=tuple(float(x) for x in fit.x)
                status="ok_boundary" if np.any(fit.active_mask) else "ok"
            else: status="optimization_failed"
        except (ValueError,RuntimeError,FloatingPointError,OverflowError):
            status="optimization_failed"
    return Baselines(F,T,D,float(atmvol),coeff,float(k.min()),float(k.max()),len(K),atm.strike,status,objective_scale,
                     input_count,strike_count,missing_otm,iv_status)


def interpolate_total_variance(left,right,target_maturity,log_moneyness,model):
    """Whole-expiry baseline interpolation at fixed log-forward moneyness.
    Only strictly bracketed target maturities; caller supplies target F,D
    independently when repricing. Refuse wing extrapolation for quadratic.
    This does not enforce calendar arbitrage constraints.
    """
    if not np.isfinite([target_maturity,log_moneyness]).all() or not left.maturity<target_maturity<right.maturity:
        raise ValueError("Target maturity must lie strictly between training expiries")
    vl=left.volatility(left.forward*np.exp(log_moneyness),model)
    vr=right.volatility(right.forward*np.exp(log_moneyness),model)
    wl=left.maturity*vl**2; wr=right.maturity*vr**2
    weight=(target_maturity-left.maturity)/(right.maturity-left.maturity)
    return float(np.sqrt(((1-weight)*wl+weight*wr)/target_maturity))
