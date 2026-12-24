"""Phase 3 research harness: independent synthetic truth, held-out pricing,
PDE convergence, simulation and common hedge ledger. No historical data reads.
"""
import sys,json,time,platform
from pathlib import Path
from dataclasses import asdict,replace
import numpy as np
from scipy.special import ndtr
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from phase3_oracle import oracle_report,ql_prices
from nifty_derivatives import Mark,black76,implied_volatility,strike_split,fit_baselines,fit_ssvi,SSVI
from nifty_derivatives.baseline import interpolate_total_variance
from nifty_derivatives.surface_extensions import fit_extended,fit_lattice
from nifty_derivatives.dynamics import HestonParams,BatesParams,price,delta_states,fit_dynamics
from nifty_derivatives.diagnostics import check_strike_shape
from nifty_derivatives.local_vol import dupire_local_variance,forward_calls,backward_call_grid
from nifty_derivatives.simulation import simulate_heston,simulate_local_vol,mc_call,hedge_short_call
DAYS=(14,45,90,180,365);TS=tuple(d/365 for d in DAYS)
REGULAR=HestonParams(.04,2.5,.04,.30,-.65)
FELLER=HestonParams(.045,1.4,.04,.65,-.7)
JUMPS=BatesParams(HestonParams(.04,2.5,.04,.35,-.6),.75,-.10,.12)
LOCAL=SSVI(TS,tuple(.05*t for t in TS),-.4,.35)
WORLDS=('flat','heston','feller_failure','bates','noisy_sparse_bates','event_jump','local_surface')
NAMES=('atm','quadratic','ssvi','essvi','lattice','heston','bates')


def truth(world,F,K,T,D,kind,override=None):
    model=override or {'heston':REGULAR,'feller_failure':FELLER,'bates':JUMPS,'noisy_sparse_bates':JUMPS}.get(world)
    if model is not None: return ql_prices(model,F,K,T,D,kind)
    if world=='flat': return black76(F,K,T,.2,D,kind)
    if world=='local_surface': return black76(F,K,T,np.sqrt(LOCAL.total_variance(np.log(np.asarray(K)/F),T)/T),D,kind)
    # Single binary mean-one jump on synthetic day 65 (not constant Poisson intensity).
    if T<65/365: return black76(F,K,T,.16,D,kind)
    return .5*black76(.82*F,K,T,.16,D,kind)+.5*black76(1.18*F,K,T,.16,D,kind)


def chains(world,override=None,seed=5107):
    rng=np.random.default_rng(seed);out=[]
    for i,T in enumerate(TS):
        F=24800.+200*i;D=np.exp(-.06*T);K=F*np.exp(np.linspace(-.30,.30,31))
        c=truth(world,F,K,T,D,'CE',override);p=truth(world,F,K,T,D,'PE',override)
        clean=tuple(Mark(float(k),side,float(max(0.,v))) for k,cv,pv in zip(K,c,p) for side,v in [('CE',cv),('PE',pv)])
        marks=clean
        if world=='noisy_sparse_bates':
            marks=tuple(Mark(m.strike,m.kind,max(0.,m.price+rng.normal(0,4)+(30 if j%23==0 else 0))) for j,m in enumerate(clean))
        train,test=strike_split(marks)
        if world=='noisy_sparse_bates':
            ks=sorted({m.strike for m in train});keep=set(ks[::2])|{ks[-1]};train=tuple(m for m in train if m.strike in keep)
        out.append({'T':T,'F':F,'D':D,'train':train,'test':test,'all':marks,'clean':{(m.strike,m.kind):m.price for m in clean}})
    return out


def training(data):return [(c['T'],c['F'],c['D'],c['train']) for c in data]


def fit_all(data):
    train=training(data);out={};timing={}
    t=time.perf_counter();out['baseline']={T:fit_baselines(m,F,T,D) for T,F,D,m in train};timing['baseline']=time.perf_counter()-t
    builders={'ssvi':lambda:fit_ssvi(train),'essvi':lambda:fit_extended(train,seed=out['ssvi'].model),'lattice':lambda:fit_lattice(train),
              'heston':lambda:fit_dynamics(train,'heston'),'bates':lambda:fit_dynamics(train,'bates')}
    for name,build in builders.items():
        t=time.perf_counter();out[name]=build();timing[name]=time.perf_counter()-t
    return out,timing


def model_meta(fit):
    result=asdict(fit)
    if isinstance(fit.model,(HestonParams,BatesParams)):
        h=fit.model.heston if isinstance(fit.model,BatesParams) else fit.model
        result['feller_ratio']=h.feller_ratio
    return result


def fit_meta(fits):
    out={name:model_meta(v) for name,v in fits.items() if name!='baseline'}
    out['baseline']={str(t):asdict(f) for t,f in fits['baseline'].items()}
    return out


def evaluate(fits,data,whole=False):
    # Common support among available predictors. Any model-level failure remains visible.
    aggregate={n:[] for n in NAMES};per=[];active=['atm','quadratic']+[n for n in NAMES[2:] if fits[n].model is not None]
    if any(b.log_vol_coefficients is None for b in fits['baseline'].values()):active.remove('quadratic')
    times=sorted(fits['baseline']);not_common=0;target_n=0
    for c in data:
        T,F,D=c['T'],c['F'],c['D'];marks=c['all'] if whole else c['test'];target_n+=len(marks);K=np.array([m.strike for m in marks]);side=np.array([m.kind for m in marks]);observed=np.array([m.price for m in marks]);clean=np.array([c['clean'][(m.strike,m.kind)] for m in marks]);pred={}
        for n in active:
            if n in ('heston','bates'):
                try: pred[n]=np.asarray(fits[n].price(F,K,T,D,side))
                except ValueError: pred[n]=np.full(len(K),np.nan)
                continue
            vals=[]
            for m in marks:
                try:
                    if n in ('atm','quadratic'):
                        if whole:
                            i=np.searchsorted(times,T);vol=interpolate_total_variance(fits['baseline'][times[i-1]],fits['baseline'][times[i]],T,np.log(m.strike/F),n);val=black76(F,m.strike,T,vol,D,m.kind)
                        else:val=fits['baseline'][T].price(m.strike,m.kind,n)
                    else:val=fits[n].price(F,m.strike,T,D,m.kind)
                    vals.append(float(val))
                except (ValueError,RuntimeError):vals.append(np.nan)
            pred[n]=np.array(vals)
        common=np.logical_and.reduce([np.isfinite(v) for v in pred.values()]);not_common+=int((~common).sum());metrics={}
        for n,v in pred.items():
            row=np.c_[v[common]-observed[common],v[common]-clean[common]];aggregate[n].extend(row.tolist());metrics[n]=score(row)
        per.append({'T':T,'target_n':len(marks),'common_n':int(common.sum()),'metrics':metrics})
    return {'target_n':target_n,'excluded_common':not_common,'models_available':active,'all_models_available':len(active)==len(NAMES),'metrics':{n:score(np.array(a)) for n,a in aggregate.items()},'per_expiry':per}


def score(a):
    if len(a)==0:return {'n':0,'observed_mae':None,'observed_rmse':None,'latent_mae':None}
    return {'n':len(a),'observed_mae':float(np.mean(abs(a[:,0]))),'observed_rmse':float(np.sqrt(np.mean(a[:,0]**2))),'latent_mae':float(np.mean(abs(a[:,1])))}


def dynamic_shape(fits):
    info={};K=np.exp(np.linspace(-.45,.45,181))
    for name in ('heston','bates'):
        m=fits[name].model
        if m is None:continue
        calls=[];checks=[]
        try:
            for T in TS:
                c=price(m,1.,K,T,1.,'CE');calls.append(c);checks.append(asdict(check_strike_shape(1.,T,1.,K,c,'CE',price_tol=1e-8,slope_tol=1e-6)))
            diff=np.diff(calls,axis=0);info[name]={'calendar_comparisons':int(diff.size),'calendar_violations':int((diff<-1e-7).sum()),'min_calendar_increment':float(diff.min()),'strike_checks':checks}
        except ValueError as e:info[name]={'status':str(e)}
    return info


def research_world(world):
    data=chains(world);fit,duration=fit_all(data);within=evaluate(fit,data)
    term,tduration=fit_all([c for i,c in enumerate(data) if i!=2]);whole=evaluate(term,[data[2]],whole=True)
    r={'within':within,'whole_expiry':whole,'fit':fit_meta(fit),'whole_expiry_fit':fit_meta(term),'timing_seconds':duration,'whole_timing_seconds':tduration,'shape':dynamic_shape(fit)}
    print(world,'strike',{n:round(v['observed_mae'],3) if v['n'] else None for n,v in within['metrics'].items()},'expiry',{n:round(v['observed_mae'],3) if v['n'] else None for n,v in whole['metrics'].items()},flush=True)
    return r,fit,data


def pde_experiment():
    flat=SSVI(TS,tuple(.04*t for t in TS),0.,0.);res={};K=np.array([80,90,100,110,120],float);T=TS[2]
    for name,s in [('flat',flat),('skewed',LOCAL)]:
        ref=black76(100.,K,T,np.sqrt(s.total_variance(np.log(K/100),T)/T),1.,'CE');rows=[]
        for ns,nt in ((201,80),(401,160),(801,320)):
            c=forward_calls(s,T,K,n_space=ns,n_time=nt,log_bound=1.8);rows.append({'space':ns,'time':nt,'mae':float(np.mean(abs(c-ref))),'max_error':float(np.max(abs(c-ref)))})
        grid=backward_call_grid(s,T,100,n_space=801,n_time=320,log_bound=1.8);ref_atm=float(ref[2]);res[name]={'forward_grid':rows,'backward_atm':float(grid.price(0.,100.)),'analytic_atm':ref_atm,'backward_abs_error':abs(float(grid.price(0.,100.))-ref_atm),'backward_delta':float(grid.delta(0.,100.))}
    return res


def mc_experiment():
    res={}
    for name,model in [('regular',REGULAR),('feller_failure',FELLER),('bates',JUMPS)]:
        T=.25;ref=price(model,100.,100.,T,1.,'CE');rows=[]
        for steps in (64,256):
            paths=simulate_heston(model,100,T,steps,40000,seed=5107,hedge_every=steps);m=mc_call(paths,100)
            rows.append({'steps':steps,'mc':asdict(m),'analytic':ref,'price_z':(m.price-ref)/m.se,'negative_update_fraction':paths.negative_variance_updates/(steps*40000)})
        res[name]=rows
    # Local vol dynamic consistency, independent path integration vs initial implied price.
    T=TS[2];ref=black76(100,100,T,np.sqrt(LOCAL.total_variance(0,T)/T),1.,'CE');rows=[]
    for steps in (64,256):
        paths=simulate_local_vol(lambda k,t:dupire_local_variance(LOCAL,k,t),100,T,steps,40000,seed=5107,hedge_every=steps);m=mc_call(paths,100);rows.append({'steps':steps,'mc':asdict(m),'analytic':ref,'price_z':(m.price-ref)/m.se})
    res['local_surface']=rows
    return res


def hedge_experiment(fits):
    T=TS[2];F=K=100.;npaths=1800;steps=192;every=8;out={};sample={}
    for world,true in [('heston',REGULAR),('bates',JUMPS),('local_surface',None)]:
        if true: paths=simulate_heston(true,F,T,steps,npaths,seed=617,hedge_every=every);premium=price(true,F,K,T,1.,'CE')
        else: paths=simulate_local_vol(lambda k,t:dupire_local_variance(LOCAL,k,t),F,T,steps,npaths,seed=617,hedge_every=every);premium=truth(world,F,K,T,1.,'CE')
        iv=implied_volatility(premium,F,K,T,1.,'CE').volatility
        spots=paths.spot[:-1];tt=T-paths.times[:-1];black=ndtr(np.log(spots/K)/(iv*np.sqrt(tt[:,None]))+.5*iv*np.sqrt(tt[:,None]));deltas={'unhedged':np.zeros_like(spots),'black_initial_iv':black};failures={};refinement={}
        for family in ('heston','bates'):
            mdl=fits[world][family].model
            if mdl is None:failures[family]='calibration failed';continue
            h=mdl.heston if isinstance(mdl,BatesParams) else mdl
            modes=[('frozen_variance',np.full_like(spots,h.v0))]
            if paths.variance is not None:modes.append(('oracle_variance',paths.variance[:-1]))
            for mode,variance in modes:
                name=family+'_'+mode;records=[];ds=[]
                try:
                    for i,t in enumerate(tt):
                        a,info=delta_states(mdl,spots[i],K,t,variance[i],return_info=True,tol=5e-5);ds.append(a);records.append(info)
                    deltas[name]=np.array(ds);refinement[name]={'max_cutoff':max(x['max_cutoff'] for x in records),'refined_state_evaluations':sum(x['refined_state_evaluations'] for x in records),'max_accepted_change':max(x['max_accepted_change'] for x in records)}
                except ValueError as e:failures[name]=str(e)
        surf=fits[world]['ssvi'].model
        for name,s in [('dupire_fitted_ssvi',surf)]+([('dupire_oracle_surface',LOCAL)] if true is None else []):
            if s is None:failures[name]='surface calibration failed';continue
            try:
                grid=backward_call_grid(s,T,K,spot0=F,n_space=601,n_time=180,log_bound=2.,hedge_times=paths.times)
                deltas[name]=np.array([grid.delta(t,spot) for t,spot in zip(paths.times[:-1],spots)])
            except ValueError as e:failures[name]=str(e)
        ledgers={};sample[world]={}
        for name,ds in deltas.items():
            zero=hedge_short_call(paths,K,premium,ds,0.);cost=hedge_short_call(paths,K,premium,ds,2.);ledgers[name]={'zero_bps':zero.summary,'two_bps':cost.summary};sample[world][name]=cost.pnl
        out[world]={'spot0':F,'strike':K,'T':T,'paths':npaths,'simulation_steps':steps,'hedge_intervals':steps//every,'initial_premium':premium,'initial_iv':iv,'negative_raw_variance_updates':paths.negative_variance_updates,'mean_jump_count':float(np.mean(paths.jump_counts)),'models':ledgers,'failed_models':failures,'delta_refinement':refinement}
        print('hedge',world,{n:round(v['two_bps']['rmse'],4) for n,v in ledgers.items()},'failures',failures,flush=True)
    return out,sample


def stress_delta():
    p=HestonParams(.025,.9,.055,.75,-.6);f=[90,95,98,99.5,100,100.5,102,105,110];v=np.zeros(len(f));r={}
    for days in (7,30):
        try:val,info=delta_states(p,f,100,days/365,v,return_info=True);r[str(days)]={'status':'ok','deltas':val.tolist(),**info}
        except ValueError as e:r[str(days)]={'status':'rejected','reason':str(e)}
    return r


def sensitivity(fits):
    data=chains('heston',override=replace(REGULAR,v0=.07));train=training(data);out={}
    for n,seed in [('cold',None),('prior_snapshot_warm',fits['heston']['heston'].model)]:
        t=time.perf_counter();fit=fit_dynamics(train,'heston',warm_start=seed);out[n]={'fit':model_meta(fit),'seconds':time.perf_counter()-t}
    noisy=chains('noisy_sparse_bates');tr=training(noisy);t=time.perf_counter();alt=fit_dynamics(tr,'bates',objective_scale=.0002)
    errors=[]
    if alt.model:
        for c in noisy:
            T,F,D=c['T'],c['F'],c['D'];m=c['test'];K=np.array([x.strike for x in m]);k=np.array([x.kind for x in m]);pred=alt.price(F,K,T,D,k);errors.extend(np.c_[pred-np.array([x.price for x in m]),pred-np.array([c['clean'][(x.strike,x.kind)] for x in m])].tolist())
    # No cross-objective ranking of training loss; heldout diagnostic uses all dynamic-only target keys.
    return {'chronological_warm_start':out,'noisy_bates_alternative_loss':{'fit':model_meta(alt),'seconds':time.perf_counter()-t,'dynamic_only_test':score(np.array(errors))}}


def plots(r,sample):
    import matplotlib
    matplotlib.use('Agg');import matplotlib.pyplot as plt
    worlds=list(r['pricing']);labels=[x.replace('_',' ') for x in worlds];colors={'ssvi':'#64748b','essvi':'#0284c7','lattice':'#9333ea','heston':'#d97706','bates':'#16a34a'}
    fig,ax=plt.subplots(2,2,figsize=(13,8),layout='constrained');x=np.arange(len(worlds));width=.15
    for panel,key in [(ax[0,0],'within'),(ax[0,1],'whole_expiry')]:
        for i,n in enumerate(colors):
            vals=[r['pricing'][w][key]['metrics'][n]['observed_mae'] for w in worlds];panel.bar(x+(i-2)*width,[max(v,1e-5) if v is not None else np.nan for v in vals],width,label=n,color=colors[n])
        panel.set_xticks(x,labels,rotation=32,ha='right',fontsize=8);panel.set_yscale('log');panel.set(ylabel='MAE, index points (log scale)',title='Held-out strikes' if key=='within' else 'Entire expiry withheld');panel.legend(fontsize=8);panel.grid(axis='y',alpha=.15)
    for a,w in zip(ax[1],('heston','bates')):
        selected=[n for n in ('black_initial_iv','heston_frozen_variance','heston_oracle_variance','bates_oracle_variance','dupire_fitted_ssvi') if n in sample[w]]
        ys=[sample[w][n] for n in selected];a.boxplot(ys,tick_labels=[n.replace('_','\n') for n in selected],showfliers=False);a.tick_params(axis='x',labelsize=7);a.axhline(0,color='#64748b',lw=.8);a.set(title=w.capitalize()+' simulated hedge | 2 bps',ylabel='P&L per unit, spot 100');a.grid(axis='y',alpha=.15)
    fig.suptitle('Phase 3 | Dynamic pricing and synthetic hedge model risk',fontweight='bold');fig.savefig(ROOT/'docs/figures/phase3_dynamics.png',dpi=160,facecolor='white');plt.close(fig)


def main():
    report={'data':'SYNTHETIC ONLY: independent QuantLib marks/constructed surfaces; no market data, no trading claim','oracle':oracle_report(),'pricing':{},'environment':{'python':platform.python_version()}};fits={}
    for world in WORLDS:
        report['pricing'][world],fits[world],_=research_world(world)
    report['pde']=pde_experiment();report['monte_carlo']=mc_experiment();report['delta_stress']=stress_delta();report['sensitivity']=sensitivity(fits)
    report['hedging'],sample=hedge_experiment(fits);plots(report,sample)
    checks={'oracle':report['oracle']['comparisons']==400 and report['oracle']['max_scaled_price_difference']<1e-8,'heston_recovery':report['pricing']['heston']['within']['metrics']['heston']['observed_mae']<.01,'bates_recovery':report['pricing']['bates']['within']['metrics']['bates']['observed_mae']<.01,
            'pde_refines':all(v['forward_grid'][-1]['mae']<v['forward_grid'][0]['mae'] and v['forward_grid'][-1]['mae']<.002 for v in report['pde'].values()),'mc_fine_within_4se':all(abs(v[-1]['price_z'])<4 for v in report['monte_carlo'].values()),'ledger_reconciles':all(z['two_bps']['self_financing_max_abs_error']<1e-8 for h in report['hedging'].values() for z in h['models'].values())}
    report['acceptance']=checks
    (ROOT/'docs/phase3_synthetic_results.json').write_text(json.dumps(report,separators=(',',':'),allow_nan=False)+'\n',encoding='utf-8')
    print('acceptance',checks,flush=True)
    if not all(checks.values()):raise RuntimeError('Phase 3 synthetic gate not passed; inspect results')

if __name__=='__main__':main()
