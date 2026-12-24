"""Phase 2 reproducible synthetic fixtures only. No market-data reads."""
import sys
import json
import time
from pathlib import Path
from dataclasses import asdict
import numpy as np
from scipy.integrate import quad

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from nifty_derivatives import Mark, SSVI, RawSVI, black76, implied_volatility, fit_baselines, fit_svi, fit_ssvi, strike_split, parity_forward
from nifty_derivatives.baseline import interpolate_total_variance
from nifty_derivatives.diagnostics import check_strike_shape, butterfly_factor, calendar_check, log_moneyness_density

MODELS=("atm","quadratic","raw_svi","ssvi")


def truth_price(world,F,K,T,D,kind):
    if world=="flat":
        return black76(F,K,T,.22,D,kind)
    if world in ("exact_ssvi","short_wing_stress","invalid_training_quotes"):
        stress=world=="short_wing_stress"
        # Affine theta on bracket so exact-model whole-expiry interpolation is identifiable.
        rho,eta=(-.8,.95) if stress else (-.65,.8)
        s=SSVI((.005,1.),tuple(.003+(.16 if stress else .075)*t for t in (.005,1.)),rho,eta)
        return black76(F,K,T,np.sqrt(s.total_variance(np.log(K/F),T)/T),D,kind)
    # Mixture of two mean-one lognormal martingales: same F, constant mixture weights.
    return .7*black76(F,K,T,.15,D,kind)+.3*black76(F,K,T,.40,D,kind)


def make_chains(world):
    rng=np.random.default_rng(5107)
    stress=world=="short_wing_stress"
    times=(7/365,30/365,.25,.75) if stress else (.05,.15,.35,.65)
    ks=np.linspace(-.65,.55,49) if stress else np.linspace(-.27,.24,41)
    out=[]
    for i,T in enumerate(times):
        F=24800+200*i; D=np.exp(-.06*T)
        clean=[Mark(F*np.exp(k),kind,truth_price(world,F,F*np.exp(k),T,D,kind)) for k in ks for kind in ("CE","PE")]
        observed=tuple(Mark(m.strike,m.kind,max(0.,m.price+rng.normal(0,3)+(25 if j%19==0 else 0)))
                       for j,m in enumerate(clean)) if world=="noisy_mixture" else tuple(clean)
        train,test=strike_split(observed)
        if world=="sparse_mixture":
            # Remove interior training strike groups (never move them to the test set).
            strikes=sorted({m.strike for m in train})
            keep={k for j,k in enumerate(strikes) if j%3==0 and abs(np.log(k/F))>.055}|{strikes[0],strikes[-1]}
            train=tuple(m for m in train if m.strike in keep)
        if world=="invalid_training_quotes":
            eligible=[j for j,m in enumerate(train) if (m.kind=="CE" and m.strike>=F) or (m.kind=="PE" and m.strike<F)]
            corrupt={eligible[len(eligible)//3],eligible[2*len(eligible)//3]}
            train=tuple(Mark(m.strike,m.kind,2*D*max(F,m.strike)) if j in corrupt else m for j,m in enumerate(train))
        est=parity_forward(train,D)
        out.append({"T":T,"F":F,"D":D,"train_F":est.forward,"forward_diagnostic":asdict(est),"clean":clean,"observed":observed,"train":train,"test":test})
    return out


def score(rows):
    e=np.array([r[0] for r in rows]); latent=np.array([r[1] for r in rows]); iv=np.array([r[2] for r in rows if r[2] is not None])
    return {"n":len(e),"observed_mae_points":float(np.mean(abs(e))) if len(e) else None,
            "observed_rmse_points":float(np.sqrt(np.mean(e**2))) if len(e) else None,
            "latent_mae_points":float(np.mean(abs(latent))) if len(e) else None,
            "iv_comparisons":len(iv),"observed_iv_mae_percentage_points":float(np.mean(abs(iv))) if len(iv) else None}


def evaluate(world,chain,marks,predictors):
    """No post-hoc clipping; score all successful models on identical eligible keys."""
    data={name:[] for name in predictors}; rejected=0
    for m in marks:
        pred={}
        for name,predict in predictors.items():
            try:
                val=float(predict(m.strike,m.kind))
                if np.isfinite(val): pred[name]=val
            except ValueError:
                continue
        if len(pred)!=len(predictors):
            rejected+=1; continue
        T,F,D=chain['T'],chain['F'],chain['D']; forward=chain['train_F']
        actual=truth_price(world,F,m.strike,T,D,m.kind)
        target=implied_volatility(m.price,forward,m.strike,T,D,m.kind)
        for name,val in pred.items():
            guess=implied_volatility(val,forward,m.strike,T,D,m.kind)
            iv=(guess.volatility-target.volatility)*100 if guess.status==target.status=="ok" else None
            data[name].append((val-m.price,val-actual,iv))
    return data,rejected


def fit_models(chains):
    baseline={}; raw={}; timings={"baseline":0.,"raw_svi":0.}
    for c in chains:
        T,F,D,train=c['T'],c['train_F'],c['D'],c['train']
        t=time.perf_counter(); baseline[T]=fit_baselines(train,F,T,D); timings['baseline']+=time.perf_counter()-t
        t=time.perf_counter(); raw[T]=fit_svi(train,F,T,D); timings['raw_svi']+=time.perf_counter()-t
    t=time.perf_counter(); surface=fit_ssvi([(c['T'],c['train_F'],c['D'],c['train']) for c in chains]); timings['ssvi']=time.perf_counter()-t
    return baseline,raw,surface,timings


def density_report(model,T):
    derivatives=lambda k:model.derivatives(k,T)
    k=np.linspace(-12,12,2401); g=butterfly_factor(k,*derivatives(k))
    def moment(L,p):
        return quad(lambda x:float(np.exp(p*x)*log_moneyness_density(x,*derivatives(x))),-L,L,epsabs=1e-9,limit=300)[0]
    return {"min_g":float(g.min()),"negative_g_count":int((g< -1e-10).sum()),"grid_points":len(k),
            "mass_at_4":moment(4,0),"mass_at_12":moment(12,0),"forward_moment_at_4":moment(4,1),"forward_moment_at_12":moment(12,1)}


def scenario(world):
    chains=make_chains(world); base,raw,surf,timings=fit_models(chains)
    per_expiry=[]; aggregate={name:[] for name in MODELS}; all_models=True
    for c in chains:
        T,F,D=c['T'],c['train_F'],c['D']; b=base[T]; r=raw[T]
        predictors={"atm":lambda K,kind:b.price(K,kind,"atm")}
        if b.log_vol_coefficients is not None: predictors['quadratic']=lambda K,kind:b.price(K,kind,"quadratic")
        if r.model is not None: predictors['raw_svi']=lambda K,kind:r.price(F,K,T,D,kind)
        if surf.model is not None: predictors['ssvi']=lambda K,kind:surf.price(F,K,T,D,kind)
        data,rejected=evaluate(world,c,c['test'],predictors)
        complete=len(predictors)==len(MODELS)
        all_models=all_models and complete
        if complete:
            for name,rows in data.items(): aggregate[name].extend(rows)
        dense=np.exp(np.linspace(b.k_min,b.k_max,401))*F
        shapes={}
        # Shape audit is on common training support, independent of held-out outcomes.
        for name,predict in predictors.items():
            shapes[name]=asdict(check_strike_shape(F,T,D,dense,[predict(K,"CE") for K in dense],"CE"))
        raw_g=butterfly_factor(np.linspace(-4,4,1601),*r.model.derivatives(np.linspace(-4,4,1601))) if r.model else None
        per_expiry.append({"T":T,"true_forward":c['F'],"forward":c['forward_diagnostic'],"training_marks":len(c['train']),"test_marks":len(c['test']),"excluded_outside_common_support":rejected,
                           "all_models_available":complete,"baseline_status":b.fit_status,"raw_svi":asdict(r),"scores":{name:score(rows) for name,rows in data.items()},"call_shapes":shapes,
                           "raw_min_g_wide_grid":float(raw_g.min()) if raw_g is not None else None})
    calendars={}; density=[]
    # Baseline and raw calendar check only on common strike support, normalized moneyness.
    lo=max(b.k_min for b in base.values()); hi=min(b.k_max for b in base.values()); k=np.linspace(lo,hi,401)
    for name in ("atm","quadratic","raw_svi"):
        if name=="quadratic" and any(b.log_vol_coefficients is None for b in base.values()): continue
        if name=="raw_svi" and any(r.model is None for r in raw.values()): continue
        matrix=[raw[T].model.total_variance(k) if name=="raw_svi" else T*np.array([b.volatility(b.forward*np.exp(x),name)**2 for x in k]) for T,b in base.items()]
        calendars[name]=calendar_check(matrix)
    if surf.model:
        wide=np.linspace(-8,8,1601); Ts=np.linspace(chains[0]['T'],chains[-1]['T'],31)
        calendars['ssvi_wide']=calendar_check([surf.model.total_variance(wide,T) for T in Ts])
        density=[{"T":c['T'],**density_report(surf.model,c['T'])} for c in chains]
        # Include between-expiry grid, not only calibrated slices.
        gmin=min(float(butterfly_factor(wide,*surf.model.derivatives(wide,T)).min()) for T in Ts)
    else: gmin=None
    # Hold out the second expiry ENTIRELY. Its F/D are independently supplied true synthetic inputs.
    train_chains=[c for i,c in enumerate(chains) if i!=1]; tar=dict(chains[1]); tar['train_F']=tar['F']
    tb,tr,ts,term_timing=fit_models(train_chains)
    T,F,D=tar['T'],tar['F'],tar['D']; l,r=chains[0]['T'],chains[2]['T']
    term={}
    for name in ('atm','quadratic'):
        if name=="quadratic" and any(tb[t].log_vol_coefficients is None for t in (l,r)): continue
        term[name]=lambda K,kind,name=name:black76(F,K,T,interpolate_total_variance(tb[l],tb[r],T,np.log(K/F),name),D,kind)
    if tr[l].model and tr[r].model:
        def raw_interp(K,kind):
            k=np.log(K/F)
            lo=max(tr[t].support(t)[0] for t in (l,r)); hi=min(tr[t].support(t)[1] for t in (l,r))
            if not lo-1e-12<=k<=hi+1e-12: raise ValueError("Outside common strike support")
            w=np.interp(T,[l,r],[tr[t].model.total_variance(k) for t in (l,r)])
            return black76(F,K,T,np.sqrt(w/T),D,kind)
        term['raw_svi']=raw_interp
    if ts.model: term['ssvi']=lambda K,kind:ts.price(F,K,T,D,kind)
    rows,excluded=evaluate(world,tar,tar['observed'],term)
    return {"world":world,"all_models_available_on_all_expiries":all_models,"timing_seconds":timings,"calibration":asdict(surf),"per_expiry":per_expiry,
            "aggregate_common_four_model_scores":{name:score(rows) for name,rows in aggregate.items()},"calendar_checks":calendars,"ssvi_min_g_dense_surface":gmin,"density_checks":density,
            "whole_expiry_holdout":{"T":T,"full_target_marks":len(tar['observed']),"excluded_outside_common_support":excluded,"forward_source":"external synthetic truth", "available_models":list(term),"scores":{name:score(v) for name,v in rows.items()},"ssvi_calibration":asdict(ts),"timing_seconds":term_timing}},(chains,base,raw,surf)


def plot(fixtures):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    chains,base,raw,fit=fixtures['exact_ssvi']; c=chains[1]; T,F,D=c['T'],c['train_F'],c['D']
    fig=plt.figure(figsize=(12,5),layout='constrained'); ax=fig.add_subplot(121); ax3=fig.add_subplot(122,projection='3d')
    colors={'atm':'#64748b','quadratic':'#d97706','raw_svi':'#9333ea','ssvi':'#0891b2'}
    k=np.linspace(base[T].k_min,base[T].k_max,250)
    for marks,label,marker in ((c['train'],'Training','o'),(c['test'],'Held out','x')):
        xy=[]
        for m in marks:
            if m.kind!=('CE' if m.strike>=F else 'PE'): continue
            iv=implied_volatility(m.price,F,m.strike,T,D,m.kind)
            if iv.status=='ok': xy.append([np.log(m.strike/F),iv.volatility*100])
        xy=np.array(xy); ax.scatter(xy[:,0],xy[:,1],label=label,marker=marker,s=27,c='#334155')
    for name in MODELS:
        if name=='ssvi': vol=np.sqrt(fit.model.total_variance(k,T)/T)
        elif name=='raw_svi': vol=np.sqrt(raw[T].model.total_variance(k)/T)
        else: vol=np.array([base[T].volatility(F*np.exp(x),name) for x in k])
        ax.plot(k,100*vol,label=name,color=colors[name],ls='--' if name=='raw_svi' else '-',lw=1.8)
    ax.set(title='Held-out strikes | exact SSVI fixture',xlabel='Log-forward moneyness',ylabel='Implied volatility (%)'); ax.legend(frameon=False,fontsize=8); ax.grid(alpha=.18)
    ts=np.linspace(chains[0]['T'],chains[-1]['T'],70); X,Y=np.meshgrid(k,ts); Z=np.array([np.sqrt(fit.model.total_variance(k,t)/t)*100 for t in ts]); ax3.plot_surface(X,Y*365,Z,cmap='viridis',linewidth=0,alpha=.9)
    ax3.set(title='Joint SSVI implied volatility surface',xlabel='Log-moneyness',ylabel='Days to expiry',zlabel='IV (%)'); ax3.view_init(25,-135)
    fig.suptitle('Phase 2 | Synthetic surface calibration (not NIFTY market data)',fontweight='bold'); fig.savefig(ROOT/'docs/figures/phase2_surface.png',dpi=160,facecolor='white'); plt.close(fig)


def main():
    report={"data":"SYNTHETIC ONLY; no historical data read, no profitability evidence", "scenarios":{}}; fixtures={}
    for world in ('flat','exact_ssvi','mixture','noisy_mixture','sparse_mixture','short_wing_stress','invalid_training_quotes'):
        result,fixture=scenario(world); report['scenarios'][world]=result; fixtures[world]=fixture
        print(world, {name: (s['n'],s['observed_mae_points']) for name,s in result['aggregate_common_four_model_scores'].items()},'calendar',result['calendar_checks']['ssvi_wide'],flush=True)
    raw=RawSVI(.001,.7,0.,0.,.01); k=np.linspace(-2,2,4001); g=butterfly_factor(k,*raw.derivatives(k))
    report['raw_counterexample']={"parameters":asdict(raw),"negative_g_count":int((g<0).sum()),"grid_points":len(k),"min_g":float(g.min()),"variance_min":float(raw.total_variance(k).min()),"wing_slopes":[.7,.7]}
    checks={}
    for name,r in report['scenarios'].items():
        checks[name]={"ssvi_fit":r['calibration']['model'] is not None,"calendar":r['calendar_checks'].get('ssvi_wide',{}).get('violations')==0,
                      "dense_g":r['ssvi_min_g_dense_surface'] is not None and r['ssvi_min_g_dense_surface']>=-1e-10,
                      "density":bool(r['density_checks']) and all(d['negative_g_count']==0 and abs(d['mass_at_12']-1)<1e-5 and abs(d['forward_moment_at_12']-1)<1e-5 for d in r['density_checks']),
                      "whole_expiry_fit":r['whole_expiry_holdout']['ssvi_calibration']['model'] is not None,
                      "price_shape":all(not any(e['call_shapes']['ssvi'][x] for x in ('bound_violations','monotonic_violations','vertical_spread_violations','convexity_violations')) for e in r['per_expiry'] if 'ssvi' in e['call_shapes'])}
    exact=report['scenarios']['exact_ssvi']; report['acceptance']={"per_scenario":checks,"exact_ssvi_strike_mae_lt_0.01_points":exact['aggregate_common_four_model_scores']['ssvi']['observed_mae_points']<.01,"exact_ssvi_expiry_mae_lt_0.01_points":exact['whole_expiry_holdout']['scores']['ssvi']['observed_mae_points']<.01}
    plot(fixtures)
    (ROOT/'docs/phase2_synthetic_results.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    if not all(all(c.values()) for c in checks.values()) or not all(v for k,v in report['acceptance'].items() if k!='per_scenario'):
        raise RuntimeError('Synthetic SSVI gate failed')


if __name__=='__main__': main()
