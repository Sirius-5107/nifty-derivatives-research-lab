"""Phase 1 validation: synthetic fixtures only; never reads market-data paths."""
import sys
import math
import json
from pathlib import Path
from dataclasses import asdict
import numpy as np
from scipy.integrate import quad
from scipy.special import ndtr

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
if (ROOT/".phase1_deps").exists():
    sys.path.insert(0,str(ROOT/".phase1_deps"))
import QuantLib as ql
from nifty_derivatives import black76, black_scholes, forward_greeks, spot_greeks, implied_volatility, Mark, strike_split, parity_forward, fit_baselines
from nifty_derivatives.baseline import interpolate_total_variance
from nifty_derivatives.diagnostics import check_strike_shape


def oracle_grid():
    err=[]; rel=[]; iv_err=[]; reprice=[]; status={}; qerr=[]; identifiable=0
    for F in (100.,25000.):
        for ratio in (.2,.5,.8,.99,1.,1.01,1.2,2.,5.):
            K=F*ratio
            for T in (1/365,7/365,.25,1.,3.):
                for sigma in (.01,.1,.2,.6,2.):
                    for r in (-.02,0.,.08):
                        D=math.exp(-r*T)
                        for kind,ref_type in [("CE",ql.Option.Call),("PE",ql.Option.Put)]:
                            ref=ql.blackFormula(ref_type,K,F,sigma*math.sqrt(T),D)
                            p=black76(F,K,T,sigma,D,kind)
                            err.append(abs(p-ref)); rel.append(abs(p-ref)/(D*max(F,K)))
                            iv=implied_volatility(p,F,K,T,D,kind)
                            status[iv.status]=status.get(iv.status,0)+1
                            if iv.status=="ok":
                                reprice.append(abs(iv.repricing_error))
                                vega=forward_greeks(F,K,T,sigma,r,kind).vega
                                if vega/(D*F)>1e-5:
                                    identifiable+=1; iv_err.append(abs(iv.volatility-sigma))
    # Separate expectation integration, evaluated where finite integration is reliable.
    for F in (100.,25000.):
        for ratio in (.7,1.,1.3):
            K=F*ratio
            for T in (.05,.5,2.):
                for sigma in (.15,.5,1.):
                    D=math.exp(-.06*T); w=sigma*math.sqrt(T)
                    zstar=(math.log(K/F)+.5*w*w)/w
                    for kind in ("CE","PE"):
                        sign=1. if kind=="CE" else -1.
                        def integrand(z):
                            terminal=F*math.exp(-.5*w*w+w*z)
                            return max(sign*(terminal-K),0.)*math.exp(-z*z/2)/math.sqrt(2*math.pi)
                        # +/- 16 standard deviations; split at payoff kink.
                        a,b=(max(zstar,-16),16) if kind=="CE" else (-16,min(zstar,16))
                        expected=D*quad(integrand,a,b,epsabs=1e-9,epsrel=1e-11)[0] if a<b else 0.
                        qerr.append(abs(expected-black76(F,K,T,sigma,D,kind)))
    return {"quantlib_version":ql.__version__,"quantlib_comparisons":len(err),"max_abs_price_difference":max(err),
            "max_scaled_price_difference":max(rel),"independent_quadrature_comparisons":len(qerr),
            "max_quadrature_abs_price_difference":max(qerr),
            "iv_roundtrip_status_counts":status,"well_conditioned_iv_count":identifiable,
            "max_well_conditioned_iv_error_decimal":max(iv_err),"max_iv_repricing_error_points":max(reprice)}


def synthetic_truth(F,K,T,D,kind,world):
    if world=="flat":
        return black76(F,K,T,.22,D,kind)
    if world=="quadratic":
        k=np.log(K/F)
        return black76(F,K,T,.22*np.exp(-.65*k+.9*k*k),D,kind)
    # Mixture of two lognormal terminal densities with weighted forwards equal to F.
    # Static expiry distribution is arbitrage consistent; not a dynamic model.
    return .7*black76(.97*F,K,T,.18,D,kind)+.3*black76(1.07*F,K,T,.38,D,kind)


def score(errors):
    e=np.asarray(errors)
    return {"n":len(e),"mae_points":float(np.mean(abs(e))),"rmse_points":float(np.sqrt(np.mean(e*e))),
            "median_abs_error_points":float(np.median(abs(e)))}


def scenario(world,rng):
    F=25000.; T=90/365; D=math.exp(-.06*T)
    K=np.arange(19000.,31001.,250.)
    clean=[Mark(float(k),kind,synthetic_truth(F,k,T,D,kind,world)) for k in K for kind in ("CE","PE")]
    if world=="noisy_mixture":
        # Synthetic observed nonnegative marks, 3-point Gaussian noise plus fixed gross outliers.
        marks=[Mark(m.strike,m.kind,max(0.,m.price+rng.normal(0,3)+(25 if i%19==0 else 0))) for i,m in enumerate(clean)]
    else: marks=clean
    train,test=strike_split(marks)
    f=parity_forward(train,D)
    fit=fit_baselines(train,f.forward,T,D)
    lo,hi=fit.k_min,fit.k_max
    common=[m for m in test if lo-1e-12<=np.log(m.strike/f.forward)<=hi+1e-12]
    predictions={}
    for model in ("atm","quadratic"):
        predictions[model]={"observed_target":score([fit.price(m.strike,m.kind,model)-m.price for m in common]),
                            "latent_clean_target":score([fit.price(m.strike,m.kind,model)-synthetic_truth(F,m.strike,T,D,m.kind,world) for m in common])}
    dense=np.linspace(f.forward*np.exp(lo),f.forward*np.exp(hi),501)
    shapes={}
    for model in ("atm","quadratic"):
        shapes[model]={kind:asdict(check_strike_shape(f.forward,T,D,dense,
                              [fit.price(k,kind,model) for k in dense],kind)) for kind in ("CE","PE")}
    return {"world":world,"true_forward":F,"training_forward":asdict(f),"fit":asdict(fit),
            "training_marks":len(train),"test_marks":len(test),"common_support_test_marks":len(common),
            "excluded_outside_support":len(test)-len(common),"scores":predictions,"shape_checks":shapes},fit,train,test


def plots(fixtures):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size":10,"axes.spines.top":False,"axes.spines.right":False,
                         "axes.grid":True,"grid.alpha":.15,"font.family":"DejaVu Sans"})
    fig,axs=plt.subplots(1,2,figsize=(12,4.6),layout="constrained")
    info,fit,train,test=fixtures["mixture"]
    x=np.linspace(fit.forward*np.exp(fit.k_min),fit.forward*np.exp(fit.k_max),250)
    # Left: call value as underlying forward varies at a fixed strike.
    forwards=np.linspace(18500,31500,300)
    for T,color in ((7/365,"#64748b"),(30/365,"#0891b2"),(90/365,"#155e75")):
        axs[0].plot(forwards,black76(forwards,25000,T,.22,np.exp(-.06*T),"CE"),label=f"{T*365:.0f} days",color=color,lw=2)
    axs[0].plot(forwards,np.maximum(forwards-25000,0),ls="--",color="#94a3b8",label="Expiry payoff")
    axs[0].set(title="Black-76 call value vs forward",xlabel="Forward (index points)",ylabel="Option value (points)")
    axs[0].legend(frameon=False)
    # Right: all synthetic truth/observed IV points; holdout symbols visibly distinct.
    for marks,label,marker,color in ((train,"Training marks","o","#475569"),(test,"Held-out marks","x","#e09f3e")):
        data=[]
        for m in marks:
            if (m.strike>=fit.forward and m.kind=="CE") or (m.strike<fit.forward and m.kind=="PE"):
                v=implied_volatility(m.price,fit.forward,m.strike,fit.maturity,fit.discount,m.kind)
                if v.status=="ok": data.append((np.log(m.strike/fit.forward),v.volatility*100))
        data=np.array(data)
        axs[1].scatter(data[:,0],data[:,1],marker=marker,s=24,color=color,label=label,zorder=3)
    axs[1].plot(np.log(x/fit.forward),[fit.volatility(k,"atm")*100 for k in x],label="Flat ATM",color="#64748b",ls="--",lw=2)
    axs[1].plot(np.log(x/fit.forward),[fit.volatility(k,"quadratic")*100 for k in x],label="Quadratic log-vol",color="#0891b2",lw=2)
    axs[1].set(title="Synthetic mixture distribution: volatility smile",xlabel="Log-forward moneyness ln(K/F)",ylabel="Implied volatility (%)")
    axs[1].legend(frameon=False)
    fig.suptitle("Phase 1 | Synthetic pricing-engine demonstrations",fontweight="bold",fontsize=14)
    dest=ROOT/"docs/figures/phase1_baselines.png"
    dest.parent.mkdir(parents=True,exist_ok=True)
    fig.savefig(dest,dpi=170,facecolor="white")
    plt.close(fig)


def main():
    report={"data":"SYNTHETIC ONLY. Fixed synthetic parameters; no historical calibration or trading.",
            "numerical":oracle_grid(),"scenarios":{}}
    rng=np.random.default_rng(5107); fixtures={}
    for world in ("flat","quadratic","mixture","noisy_mixture"):
        result,fit,train,test=scenario(world,rng)
        report["scenarios"][world]=result
        fixtures[world]=(result,fit,train,test)
    # A deliberately steep positive log-vol curve is NOT necessarily no-arbitrage.
    K=np.linspace(50.,150.,501); k=np.log(K/100.)
    p=black76(100.,K,.5,.2*np.exp(10*k*k),.97,"CE")
    report["unconstrained_curve_counterexample"]={"definition":"Synthetic positive log-vol curve sigma=0.2 exp(10 ln(K/F)^2), F=100, T=0.5, D=0.97, K=50..150",
        "call_shape":asdict(check_strike_shape(100.,.5,.97,K,p,"CE"))}
    # Whole-expiry interpolation: target maturity never observed in training.
    def term_fixture(T,F):
        # total variance w(T)=0.0075+0.07*T, linear on this illustrative bracket
        vol=math.sqrt((.0075+.07*T)/T)
        D=math.exp(-.06*T)
        marks=[Mark(F*ratio,kind,black76(F,F*ratio,T,vol,D,kind))
               for ratio in (.8,.9,1.,1.1,1.2) for kind in ("CE","PE")]
        return fit_baselines(marks,F,T,D)
    left=term_fixture(.25,24800.); right=term_fixture(.75,25300.)
    T=.5; F=25000.; D=math.exp(-.06*T); actual_vol=math.sqrt((.0075+.07*T)/T)
    term_errors={}
    for model in ("atm","quadratic"):
        err=[]
        for ratio in (.85,.95,1.05,1.15):
            k=math.log(ratio); vol=interpolate_total_variance(left,right,T,k,model)
            for kind in ("CE","PE"):
                err.append(black76(F,F*ratio,T,vol,D,kind)-black76(F,F*ratio,T,actual_vol,D,kind))
        term_errors[model]=score(err)
    report["whole_expiry_holdout"]={"training_maturities_years":[.25,.75],"held_out_maturity_years":.5,
        "target_forward":"externally supplied synthetic, not inferred from held-out marks",
        "truth":"linear total variance on the bracket, exact recovery expected", "scores":term_errors}
    numeric=report["numerical"]
    acceptance={"scaled_QuantLib_error_le_1e-10":numeric["max_scaled_price_difference"]<=1e-10,
                "quadrature_error_points_le_1e-7":numeric["max_quadrature_abs_price_difference"]<=1e-7,
                "well_conditioned_IV_error_le_1e-6":numeric["max_well_conditioned_iv_error_decimal"]<=1e-6,
                "IV_repricing_error_points_le_1e-7":numeric["max_iv_repricing_error_points"]<=1e-7}
    report["numerical_acceptance"]=acceptance
    if not all(acceptance.values()):
        raise RuntimeError("Synthetic numerical acceptance failed")
    plots(fixtures)
    dest=ROOT/"docs/phase1_synthetic_results.json"
    dest.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps({"numerical":report["numerical"],"scenarios":{k:{"test":v["test_marks"],"common":v["common_support_test_marks"],"scores":v["scores"]} for k,v in report["scenarios"].items()}},indent=2))


if __name__=="__main__":
    main()
