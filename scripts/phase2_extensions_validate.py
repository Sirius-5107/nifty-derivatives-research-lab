"""Ambitious Phase 2 extension research harness. Synthetic data only."""
import sys,json,time,platform
from pathlib import Path
from dataclasses import asdict
import numpy as np
from scipy.integrate import quad
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/'src'))
from nifty_derivatives import SSVI,Mark,black76,strike_split,fit_ssvi
from nifty_derivatives.surface_extensions import (PowerSSVI,ExtendedSSVI,CallLattice,fit_power,fit_extended,fit_lattice,local_variance)
from nifty_derivatives.diagnostics import butterfly_factor,calendar_check,log_moneyness_density
TIMES=(.04,.12,.30,.55,.9)
ROT=ExtendedSSVI(TIMES,(.012,.025,.065,.13,.23),(.10,.13,.15,.18,.22),(.025,.075,.14,.24,.38))
RESTRICTED=SSVI(TIMES,tuple(.002+.075*t for t in TIMES),-.55,.72)
POWER=PowerSSVI(TIMES,RESTRICTED.theta,-.55,1.2,.10)
EVENT=PowerSSVI(TIMES,(.006,.012,.10,.11,.14),-.6,.8,.25)
MODELS=('restricted','power','extended','lattice')


def truth(world,F,K,T,D,kind):
    if world=='jump_mixture':
        # Mean-one independent +/-30% jump at T=.20, convolved with lognormal diffusion.
        if T<.20: return black76(F,K,T,.14,D,kind)
        return .5*black76(.7*F,K,T,.14,D,kind)+.5*black76(1.3*F,K,T,.14,D,kind)
    p={'restricted':RESTRICTED,'power':POWER,'event':EVENT}.get(world,ROT)
    return black76(F,K,T,np.sqrt(p.total_variance(np.log(K/F),T)/T),D,kind)


def world_data(world,seed=5107):
    rng=np.random.default_rng(seed); out=[]
    for i,T in enumerate(TIMES):
        F=25000+100*i;D=np.exp(-.06*T); xs=np.linspace(-.34,.34,35)
        clean=tuple(Mark(F*np.exp(k),side,truth(world,F,F*np.exp(k),T,D,side)) for k in xs for side in ('CE','PE'))
        marks=clean
        if world in ('noisy_rotation','sparse_rotation'):
            marks=tuple(Mark(m.strike,m.kind,max(0.,m.price+rng.normal(0,6)+(40 if j%23==0 else 0))) for j,m in enumerate(clean))
        if world=='broken_calendar' and i==2:
            # Inconsistent observed snapshot at one maturity; latent rotation unchanged.
            marks=tuple(Mark(m.strike,m.kind,black76(F,m.strike,T,np.sqrt(ROT.total_variance(np.log(m.strike/F),T)*.18/T),D,m.kind)) for m in clean)
        training,test=strike_split(marks)
        if world=='sparse_rotation':
            ks=sorted({m.strike for m in training}); keep={k for j,k in enumerate(ks) if j%4==0}|{ks[0],ks[-1]}
            training=tuple(m for m in training if m.strike in keep)
        out.append((T,F,D,training,test,marks))
    return out


def fit_all(data):
    train=[row[:4] for row in data]; out={}; durations={}
    def timed(name,func):
        t=time.perf_counter(); out[name]=func();durations[name]=time.perf_counter()-t
    timed('restricted',lambda:fit_ssvi(train)); seed=out['restricted'].model
    timed('power',lambda:fit_power(train,seed=seed));timed('extended',lambda:fit_extended(train,seed=seed));timed('lattice',lambda:fit_lattice(train))
    return out,durations


def fit_meta(f):
    d=asdict(f)
    if isinstance(f.model,CallLattice):
        d['model']={'maturities':f.model.maturities,'strikes':f.model.strikes,'calls':f.model.calls}
    return d


def score(world,fit,data,whole=False):
    result={name:[] for name in fit}; rejects=0; count=0
    active={name:f for name,f in fit.items() if f.model is not None}
    for T,F,D,_,test,allmarks in data:
        for m in allmarks if whole else test:
            count+=1; pred={}
            for name,f in active.items():
                try: pred[name]=float(f.price(F,m.strike,T,D,m.kind))
                except ValueError: pass
            if len(pred)!=len(active): rejects+=1;continue
            clean=truth(world,F,m.strike,T,D,m.kind)
            for name,p in pred.items(): result[name].append((p-m.price,p-clean))
    metrics={}
    for name,rows in result.items():
        a=np.asarray(rows)
        metrics[name]={'n':len(rows),'mae':float(np.mean(abs(a[:,0]))) if len(rows) else None,'rmse':float(np.sqrt(np.mean(a[:,0]**2))) if len(rows) else None,'latent_mae':float(np.mean(abs(a[:,1]))) if len(rows) else None}
    return {'target_marks':count,'not_common':rejects,'all_available':len(active)==len(fit),'metrics':metrics}


def diagnostics(model):
    t=np.linspace(model.maturities[0],model.maturities[-1],39)
    if isinstance(model,CallLattice):
        # Probability mass and forward mean for every interpolated expiry;
        # normalized calls have finite support, with atomic density by construction.
        mass=[]; means=[]; mins=[]; x=np.asarray(model.strikes)
        for T in t:
            p=model.distribution(T);mass.append(abs(p.sum()-1));means.append(abs(p@x-1));mins.append(p.min())
        return {'kind':'atomic','max_mass_error':float(max(mass)),'max_forward_error':float(max(means)),'min_atom':float(min(mins)),
                'calendar_min_normalized_call_increment':float(np.min(np.diff(model.calls,axis=0)))}
    k=np.linspace(-8,8,1001); w=[]; g=[]
    for T in t:
        d=model.derivatives(k,T);w.append(d[0]);g.append(butterfly_factor(k,*d))
    d={'kind':'smooth_slice','calendar':calendar_check(w),'min_g':float(np.min(g)),'negative_g':int((np.array(g)<-1e-10).sum()),'g_evaluations':len(t)*len(k)}
    T=(model.maturities[1]+model.maturities[2])/2; kk=np.linspace(-.3,.3,121)
    try:
        lv=local_variance(model,kk,T); d['local_vol_example']={'T':T,'min_annual_vol':float(np.sqrt(max(0.,lv.min()))),'max_annual_vol':float(np.sqrt(lv.max()))}
    except ValueError as e: d['local_vol_status']=str(e)
    return d


def run_world(world):
    data=world_data(world); fit,durations=fit_all(data); results=score(world,fit,data)
    # Full maturity out: the same training strike restriction on remaining expiries.
    train=[c for i,c in enumerate(data) if i!=2]; test=[data[2]]; whole,term_time=fit_all(train)
    term=score(world,whole,test,whole=True)
    info={'within':results,'whole_expiry':term,'calibration':{n:fit_meta(v) for n,v in fit.items()},'whole_expiry_calibration':{n:fit_meta(v) for n,v in whole.items()},'timing_seconds':durations,'whole_timing_seconds':term_time,
            'diagnostics':{n:diagnostics(v.model) for n,v in fit.items() if v.model is not None}}
    print(world,'within',{n:round(v['mae'],3) if v['mae'] is not None else None for n,v in results['metrics'].items()},'term',{n:round(v['mae'],3) if v['mae'] is not None else None for n,v in term['metrics'].items()},flush=True)
    return info,(data,fit)


def solver_challenge(world,fixture):
    data,fit=fixture; train=[r[:4] for r in data]; seed=fit['restricted'].model
    out={'scipy':fit['extended']}; dur={}
    for name in ('de','torch'):
        t=time.perf_counter()
        try: out[name]=fit_extended(train,method=name,seed=seed)
        except ImportError: print(name,'unavailable',flush=True);continue
        dur[name]=time.perf_counter()-t
    scored=score(world,out,data)
    print('solver',world,[(name,f.status,f.cost,scored['metrics'][name]['mae']) for name,f in out.items()],flush=True)
    return {'fits':{n:fit_meta(f) for n,f in out.items()},'scores':scored,'alternative_timing_seconds':dur}


def endpoint_experiment(fixtures):
    """Numba compiled wide density-factor audit compared with NumPy math.
    Compile overhead recorded separately; optional acceleration, no hard dependency.
    """
    try:
        import numba
        from numba import njit
    except ImportError: return {'status':'unavailable'}
    @njit
    def g_kernel(k,theta,psi,rho):
        out=np.empty(k.size)
        for i in range(k.size):
            z=psi*k[i]+rho*theta;h=np.sqrt(z*z+theta*theta*(1-rho*rho));w=(theta+rho*psi*k[i]+h)/2;dw=psi*(rho+z/h)/2;ddw=psi*psi*theta*theta*(1-rho*rho)/(2*h**3)
            out[i]=(1-k[i]*dw/(2*w))**2-dw*dw/4*(1/w+1/4)+ddw/2
        return out
    s=fixtures['rotation'][1]['extended'].model; T=.4; theta,psi,rho=s.parameters(T); k=np.linspace(-8,8,500000)
    t=time.perf_counter(); g=g_kernel(k,theta,psi,rho);compile_time=time.perf_counter()-t
    times=[]; base=[]
    for _ in range(5):
        t=time.perf_counter();g=g_kernel(k,theta,psi,rho);times.append(time.perf_counter()-t)
        t=time.perf_counter();ref=butterfly_factor(k,*s.derivatives(k,T));base.append(time.perf_counter()-t)
    return {'status':'ok','numba_version':numba.__version__,'points':len(k),'compile_plus_first_seconds':compile_time,'median_numba_seconds':float(np.median(times)),'median_numpy_seconds':float(np.median(base)),'max_abs_difference':float(np.max(abs(g-ref)))}


def plot(fixtures,results):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,ax=plt.subplots(2,2,figsize=(11,8),layout='constrained'); colors={'restricted':'#64748b','power':'#d97706','extended':'#0891b2','lattice':'#9333ea'}
    for a,world in zip(ax[0],('rotation','jump_mixture')):
        data,fit=fixtures[world]; T,F,D,*_=data[2]; k=np.linspace(-.30,.30,201); strikes=F*np.exp(k)
        a.plot(k,[truth(world,F,K,T,D,'CE') for K in strikes],c='black',lw=2,label='Synthetic truth')
        for n,f in fit.items():
            if f.model is None:continue
            val=[]
            for K in strikes:
                try:val.append(f.price(F,K,T,D,'CE'))
                except ValueError:val.append(np.nan)
            a.plot(k,val,label=n,color=colors[n],ls='--',lw=1.4)
        a.set(title=world.replace('_',' ')+' | 110-day call prices',xlabel='Log-forward moneyness',ylabel='Index points');a.legend(fontsize=8);a.grid(alpha=.15)
    fit=fixtures['rotation'][1]; ss=fit['extended'].model; ts=np.linspace(TIMES[0],TIMES[-1],121)
    ax[1,0].plot(ts*365,[ROT.parameters(t)[2] for t in ts],label='True skew',color='black',lw=2)
    ax[1,0].plot(ts*365,[ss.parameters(t)[2] for t in ts],label='Extended fitted skew',color=colors['extended'],ls='--')
    ax[1,0].axhline(fit['restricted'].model.rho,label='Restricted constant skew',color=colors['restricted']);ax[1,0].set(title='Rotating skew recovered',xlabel='Days',ylabel='rho');ax[1,0].legend(fontsize=8);ax[1,0].grid(alpha=.15)
    worlds=list(results); pos=np.arange(len(worlds)); width=.19
    for i,n in enumerate(MODELS):
        vals=[results[w]['within']['metrics'][n]['mae'] for w in worlds];ax[1,1].bar(pos+(i-1.5)*width,[max(v,1e-5) if v is not None else np.nan for v in vals],width,label=n,color=colors[n])
    ax[1,1].set_yscale('log');ax[1,1].set_xticks(pos,worlds,rotation=35,ha='right',fontsize=8);ax[1,1].set(title='Hidden-strike MAE (log scale)',ylabel='Index points');ax[1,1].legend(fontsize=7);ax[1,1].grid(axis='y',alpha=.15)
    fig.suptitle('Phase 2 extension lab | Synthetic model-risk experiments',fontweight='bold');fig.savefig(ROOT/'docs/figures/phase2_extensions.png',dpi=160,facecolor='white');plt.close(fig)


def enrich_risk(report):
    """Compare risk-neutral marginals on a known two-mode synthetic distribution."""
    from scipy.special import ndtr
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fits=report['scenarios']['jump_mixture']['calibration']; T=.30; sd=.14*np.sqrt(T)
    means=np.log([.7,1.3])-.5*sd**2
    true_cdf=lambda k:float(np.mean(ndtr((k-means)/sd)))
    models={'restricted':SSVI(**fits['restricted']['model']),'power':PowerSSVI(**fits['power']['model']),
            'extended':ExtendedSSVI(**fits['extended']['model']),'lattice':CallLattice(**fits['lattice']['model'])}
    result={}; x=np.linspace(-.8,.65,401); colors={'restricted':'#64748b','power':'#d97706','extended':'#0891b2','lattice':'#9333ea'}
    fig,ax=plt.subplots(1,2,figsize=(11,4.5),layout='constrained')
    true_pdf=np.mean(np.exp(-.5*((x[:,None]-means)/sd)**2)/(sd*np.sqrt(2*np.pi)),axis=1)
    ax[0].plot(x,true_pdf,label='True jump mixture',color='black',lw=2.5)
    ax[1].plot(x,[true_cdf(k) for k in x],color='black',label='True jump mixture',lw=2.5)
    for name,model in models.items():
        if isinstance(model,CallLattice):
            mass=model.distribution(T); nodes=np.asarray(model.strikes)
            cdf=lambda k:float(mass[nodes<=np.exp(k)].sum())
            ax[1].step(x,[cdf(k) for k in x],where='post',label='Lattice (atomic)',color=colors[name])
        else:
            density=lambda k:float(log_moneyness_density(k,*model.derivatives(k,T)))
            cdf=lambda k:quad(density,-12,k,epsabs=1e-8,limit=200)[0]
            pdf=log_moneyness_density(x,*model.derivatives(x,T))
            ax[0].plot(x,pdf,label=name,color=colors[name],ls='--')
            ax[1].plot(x,[cdf(k) for k in x],label=name,color=colors[name],ls='--')
        result[name]={str(z):cdf(np.log(z)) for z in (.8,1.,1.2)}
    result['truth']={str(z):true_cdf(np.log(z)) for z in (.8,1.,1.2)}
    report['jump_mixture_implied_cdf']={'maturity':T,'thresholds':'normalized terminal price S_T/F; smooth integrals truncated at log=-12; fitted synthetic marginals only','cdf':result}
    ax[0].set(title='Smooth models miss separated density modes',xlabel='Log terminal price relative to forward',ylabel='Risk-neutral log-density');ax[1].set(title='Cumulative probability (lattice is discrete)',xlabel='Log terminal price relative to forward',ylabel='Cumulative probability')
    for a in ax:a.grid(alpha=.15);a.legend(fontsize=8,frameon=False)
    fig.suptitle('Synthetic jump mixture | 110 days, known risk-neutral truth',fontweight='bold');fig.savefig(ROOT/'docs/figures/phase2_extension_density.png',dpi=160,facecolor='white');plt.close(fig)


def validate_report(report):
    worlds=report['scenarios']; checks={}
    for world,r in worlds.items():
        smooth=[d for d in r['diagnostics'].values() if d['kind']=='smooth_slice']; lattice=r['diagnostics']['lattice']
        checks[world]={'complete_comparison':r['within']['all_available'] and r['whole_expiry']['all_available'],
                       'smooth_grid':len(smooth)==3 and all(d['calendar']['violations']==0 and d['negative_g']==0 for d in smooth),
                       'lattice_tolerance':lattice['min_atom']>=-1e-7 and lattice['max_mass_error']<1e-7 and lattice['max_forward_error']<1e-7 and lattice['calendar_min_normalized_call_increment']>=-1e-7}
    recovery={w:worlds[w]['within']['metrics'][m]['mae']<.01 for w,m in [('restricted','restricted'),('power','power'),('rotation','extended'),('event','extended')]}
    report['acceptance']={'per_world':checks,'nested_truth_recovery':recovery}
    if not all(all(c.values()) for c in checks.values()) or not all(recovery.values()): raise RuntimeError('Exploratory synthetic gate failed')
    return report


def main():
    worlds=('restricted','power','rotation','event','jump_mixture','noisy_rotation','sparse_rotation','broken_calendar'); results={}; fixtures={}
    for world in worlds:
        results[world],fixtures[world]=run_world(world)
        # Record incremental results if an expensive secondary experiment fails.
        (ROOT/'docs/phase2_extensions_results.json').write_text(json.dumps({'data':'synthetic only','scenarios':results},indent=2,allow_nan=False)+'\n',encoding='utf-8')
    solver={w:solver_challenge(w,fixtures[w]) for w in ('rotation','noisy_rotation')}
    accel=endpoint_experiment(fixtures); print('acceleration',accel,flush=True)
    try: import torch; torch_version=torch.__version__
    except ImportError: torch_version=None
    report={'data':'synthetic only, external synthetic forwards, no empirical data','scenarios':results,'solver_challenges':solver,'acceleration':accel,'environment':{'python':platform.python_version(),'torch':torch_version}}
    plot(fixtures,results)
    enrich_risk(report)
    validate_report(report)
    (ROOT/'docs/phase2_extensions_results.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n',encoding='utf-8')

if __name__=='__main__': main()
