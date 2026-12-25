"""Snapshot and earlier-snapshot conditional pricing, with grouped holdouts.

Forward inference uses training call/put pairs or an independent same-expiry
futures close. Held option marks are never used in the fit. EOD observations
are not synchronous quotes, nor do these statistical valuations imply fills.
"""
from dataclasses import dataclass
import time
import numpy as np
from .baseline import Mark, strike_split, parity_forward, fit_baselines, training_otm, interpolate_total_variance
from .black import black76
from .svi import fit_ssvi
from .surface_extensions import fit_extended, fit_lattice
from .dynamics import fit_dynamics

MODELS=("atm","quadratic","ssvi","essvi","lattice","heston","bates")

@dataclass(frozen=True)
class Chain:
    expiry: object
    T: float
    D: float
    marks: tuple
    independent_forward: float | None = None

@dataclass(frozen=True)
class Slice:
    expiry: object
    T: float
    D: float
    F: float
    training: tuple
    target: tuple
    forward_source: str
    parity_pairs: int
    parity_mad_fraction: float | None

def prep(chain, mode="strike", max_training_strikes=41):
    if mode not in ("strike","all","target"): raise ValueError("Invalid split mode")
    # Group all calls/puts at the same K before any price fit.
    if mode=="strike": train,target=strike_split(chain.marks)
    elif mode=="all": train,target=chain.marks,()
    else: train,target=(),chain.marks
    if chain.independent_forward is not None:
        F=chain.independent_forward
        if not np.isfinite(F) or F<=0: raise ValueError("Invalid independent forward")
        source="external_same_expiry_close"; npairs=0; mad=None
    elif mode!="target":
        f=parity_forward(train,chain.D,min_pairs=3)
        F=f.forward;npairs=f.matched_strikes;mad=f.median_absolute_deviation/F;source="training_parity"
        if mad>.003: raise ValueError("Training parity MAD above 30 bps")
    else: raise ValueError("Target requires independent forward")
    # moneyness support fixed a priori, independent of held-out prices.
    keep=lambda m: abs(np.log(m.strike/F))<=.25
    train=tuple(m for m in train if keep(m));target=tuple(m for m in target if keep(m))
    strikes=sorted({m.strike for m in train})
    if len(strikes)>max_training_strikes:
        keep_k={strikes[i] for i in np.unique(np.linspace(0,len(strikes)-1,max_training_strikes,dtype=int))}
        train=tuple(m for m in train if m.strike in keep_k)
    if mode!="target" and len(training_otm(train,F,chain.T,chain.D)[0])<3:
        raise ValueError("Insufficient identifiable training OTM marks")
    return Slice(chain.expiry,chain.T,chain.D,float(F),train,target,source,npairs,mad)

def fit_snapshot(slices, models=MODELS):
    rows=[(s.T,s.F,s.D,s.training) for s in sorted(slices,key=lambda s:s.T)]
    fits={};status={};elapsed={}
    # Separate per-expiry failure from joint failure. No silent fallback.
    base={}
    for T,F,D,marks in rows:
        try: base[T]=fit_baselines(marks,F,T,D)
        except ValueError: pass
    for m in ("atm","quadratic"):
        if m in models:
            fits[m]=base
            status[m]={"status":"ok" if base else "no_fit","expiry_fits":len(base)}
    builders={"ssvi":lambda:fit_ssvi(rows),"essvi":lambda:fit_extended(rows,seed=getattr(fits.get("ssvi"),"model",None)),
              "lattice":lambda:fit_lattice(rows),"heston":lambda:fit_dynamics(rows,"heston"),
              "bates":lambda:fit_dynamics(rows,"bates")}
    for m in models:
        if m in ("atm","quadratic"): continue
        t=time.perf_counter()
        try:
            result=builders[m]();fits[m]=result
            status[m]={"status":result.status,"jacobian_condition":getattr(result,"jacobian_condition",None),
                       "model":str(result.model),"start_costs":getattr(result,"start_costs",()),"objective":getattr(result,"objective",getattr(result,"cost",None))}
        except (ValueError,RuntimeError,FloatingPointError,OverflowError) as e:
            status[m]={"status":"failed","reason":str(e)}
        elapsed[m]=time.perf_counter()-t
    return fits,status,elapsed

def predict(fits, name, target, mark):
    if name not in fits: raise ValueError("Model unavailable")
    T,F,D=target.T,target.F,target.D;fit=fits[name]
    if name in ("atm","quadratic"):
        times=sorted(fit)
        if T in fit: vol=fit[T].volatility(fit[T].forward*mark.strike/F,name)
        else:
            i=int(np.searchsorted(times,T))
            if not 0<i<len(times): raise ValueError("Maturity outside baseline bracket")
            vol=interpolate_total_variance(fit[times[i-1]],fit[times[i]],T,np.log(mark.strike/F),name)
        return float(black76(F,mark.strike,T,vol,D,mark.kind))
    return float(fit.price(F,mark.strike,T,D,mark.kind))

def evaluate(fits, slices, models=MODELS):
    """One aligned row per target. Missing predictions remain missing."""
    out=[]
    for s in slices:
        rows=[{"expiry":str(s.expiry),"T":s.T,"F":s.F,"K":m.strike,"kind":m.kind,
               "observed":m.price,"k":float(np.log(m.strike/s.F)),
               "forward_source":s.forward_source,"OTM":(m.strike>=s.F if m.kind=="CE" else m.strike<s.F)}
              for m in s.target]
        for n in models:
            batch=None
            if n in ("heston","bates") and n in fits and rows:
                try: batch=np.asarray(fits[n].price(s.F,np.array([m.strike for m in s.target]),s.T,s.D,np.array([m.kind for m in s.target])))
                except (ValueError,RuntimeError,FloatingPointError,OverflowError): pass
            for i,(row,m) in enumerate(zip(rows,s.target)):
                try:
                    val=float(batch[i]) if batch is not None else predict(fits,n,s,m)
                    row[n]=val if np.isfinite(val) else None
                except (ValueError,RuntimeError,FloatingPointError,OverflowError): row[n]=None
        out.extend(rows)
    return out
