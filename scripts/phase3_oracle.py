"""Independent QuantLib European-option oracle for Phase 3 synthetic validation.

ACT/365F whole-day synthetic maturities. Given F and D, use S0=F*D,
q=0, r=-log(D)/T, so the oracle sees the same forward and discount.
No data files are read. QuantLib is an optional validation dependency.
"""
import sys
import json
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
if (ROOT/'.phase1_deps').exists():
    sys.path.insert(0,str(ROOT/'.phase1_deps'))
try:
    import QuantLib as ql
except ImportError:
    ql=None

from nifty_derivatives.dynamics import HestonParams, BatesParams, price, price_fixed


def oracle_available():
    return ql is not None


def ql_prices(model,F,strikes,T,D,kinds):
    """Calculate a chain with an independent QuantLib process and engine."""
    if ql is None:
        raise RuntimeError('QuantLib is required for the independent oracle')
    strikes,kinds=np.broadcast_arrays(np.asarray(strikes,dtype=float),np.asarray(kinds))
    days=round(T*365)
    if (not np.isfinite([F,T,D]).all() or min(F,T,D)<=0 or days<1
            or abs(T-days/365)>1e-12 or not np.isfinite(strikes).all()
            or (strikes<=0).any() or not np.isin(kinds,('CE','PE')).all()):
        raise ValueError('Oracle requires positive inputs and whole-day ACT/365 maturity')
    base=ql.Date(4,1,2021); end=base+days
    saved=ql.Settings.instance().evaluationDate
    dc=ql.Actual365Fixed()
    ql.Settings.instance().evaluationDate=base
    r=-np.log(D)/T
    try:
        rf=ql.YieldTermStructureHandle(ql.FlatForward(base,float(r),dc))
        dividend=ql.YieldTermStructureHandle(ql.FlatForward(base,0.,dc))
        spot=ql.QuoteHandle(ql.SimpleQuote(float(F*D)))
        h=model.heston if isinstance(model,BatesParams) else model
        params=(h.v0,h.kappa,h.theta,h.xi,h.rho)
        if isinstance(model,BatesParams):
            process=ql.BatesProcess(rf,dividend,spot,*params,model.intensity,model.jump_mean,model.jump_vol)
            engine=ql.BatesEngine(ql.BatesModel(process),1e-11,10000)
        elif isinstance(model,HestonParams):
            process=ql.HestonProcess(rf,dividend,spot,*params)
            engine=ql.AnalyticHestonEngine(ql.HestonModel(process),1e-11,10000)
        else:
            raise TypeError('Expected a Heston or Bates model')
        out=[]
        for strike,kind in zip(strikes.flat,kinds.flat):
            payoff=ql.PlainVanillaPayoff(ql.Option.Call if kind=='CE' else ql.Option.Put,float(strike))
            option=ql.VanillaOption(payoff,ql.EuropeanExercise(end))
            option.setPricingEngine(engine)
            value=float(option.NPV())
            if not np.isfinite(value):
                raise RuntimeError('Non-finite independent oracle price')
            out.append(value)
        out=np.array(out).reshape(strikes.shape)
        return float(out) if out.ndim==0 else out
    finally:
        ql.Settings.instance().evaluationDate=saved


def ql_price(model,F,K,T,D,kind):
    return ql_prices(model,F,K,T,D,kind)


def oracle_cases():
    """Deterministic bounded grid fixed before model comparison."""
    regular=HestonParams(.04,2.,.04,.3,-.65)
    feller_failure=HestonParams(.025,.9,.055,.75,-.6)
    positive_leverage=HestonParams(.09,.6,.04,.65,.45)
    low_variance=HestonParams(.0144,4.,.025,.45,-.85)
    zero_leverage=HestonParams(.08,1.1,.09,.3,0.)
    return {
        'heston_regular':regular,
        'heston_feller_failure':feller_failure,
        'heston_positive_leverage':positive_leverage,
        'heston_low_variance':low_variance,
        'heston_zero_leverage':zero_leverage,
        'bates_negative_jump':BatesParams(regular,.7,-.10,.18),
        'bates_positive_jump':BatesParams(positive_leverage,2.2,.12,.15),
        'bates_stress':BatesParams(feller_failure,1.8,-.20,.25),
    }


def oracle_report():
    """Independent price errors over 8 regimes and matched 5x5x2 chain grid.

    High-accuracy reference is QuantLib's adaptive quadrature. No parameter
    recovery or empirical result is implied. Also record fixed-grid repricing
    deviations, which may nominate a stricter calibration grid.
    """
    if ql is None:
        return {'status':'unavailable','quantlib_version':None,'comparisons':0,'regimes':{}}
    F=25000.; ratios=np.array([.70,.9,1.,1.1,1.35]); Ks=F*np.tile(ratios,2)
    sides=np.array(['CE']*len(ratios)+['PE']*len(ratios))
    all_errors=[];all_scaled=[];all_fixed=[];regimes={};failures=[]
    for name,model in oracle_cases().items():
        errors=[];scaled=[];fixed_err=[];case_failures=[];worst=None
        for days in (14,30,120,365,730):
            T=days/365.; D=np.exp(-.065*T)
            try:
                ref=ql_prices(model,F,Ks,T,D,sides)
                actual=np.array([price(model,F,k,T,D,side) for k,side in zip(Ks,sides)])
                coarse=np.array([price_fixed(model,F,k,T,D,side) for k,side in zip(Ks,sides)])
                if not np.isfinite([actual,coarse]).all():
                    raise FloatingPointError('Non-finite candidate price')
                difference=abs(actual-ref); calibration_error=abs(coarse-ref)
                local_worst=int(np.argmax(difference)); newmax=float(difference[local_worst])
                if worst is None or newmax>worst['abs_error_points']:
                    worst={'days':days,'strike_ratio':float(Ks[local_worst]/F),'kind':str(sides[local_worst]),
                           'abs_error_points':newmax,'candidate':float(actual[local_worst]),'oracle':float(ref[local_worst])}
                errors.extend(difference);scaled.extend(difference/(D*np.maximum(F,Ks)));fixed_err.extend(calibration_error)
            except (ValueError,RuntimeError,FloatingPointError,OverflowError) as e:
                case_failures.append({'days':days,'message':str(e)})
        h=model.heston if isinstance(model,BatesParams) else model
        regimes[name]={'comparisons':len(errors),'attempted':50,'feller_margin':2*h.kappa*h.theta-h.xi*h.xi,
                       'max_abs_error_points':float(max(errors)) if errors else None,
                       'max_scaled_error':float(max(scaled)) if scaled else None,
                       'max_fixed_error_points':float(max(fixed_err)) if fixed_err else None,
                       'mae_points':float(np.mean(errors)) if errors else None,'worst_price':worst,'failures':case_failures}
        failures.extend({'model':name,**x} for x in case_failures)
        all_errors.extend(errors);all_scaled.extend(scaled);all_fixed.extend(fixed_err)
    return {'status':'complete' if not failures else 'incomplete','quantlib_version':ql.__version__,
            'comparisons':len(all_errors),'attempted':400,'failed_chains':failures,'regimes':regimes,
            'max_abs_price_difference':float(max(all_errors)) if all_errors else None,
            'max_scaled_price_difference':float(max(all_scaled)) if all_scaled else None,
            'max_fixed_price_difference':float(max(all_fixed)) if all_fixed else None,
            'mae_points':float(np.mean(all_errors)) if all_errors else None}


if __name__=='__main__':
    print(json.dumps(oracle_report(),indent=2,allow_nan=False))
