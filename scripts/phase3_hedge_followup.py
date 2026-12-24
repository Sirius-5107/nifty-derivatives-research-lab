"""Post-pricing exploratory hedge projection, fixed theory and independent seed.
No parameter/hedge-frequency optimization. Reads only Phase 3 synthetic report.
"""
import sys,json
from pathlib import Path
import numpy as np
from scipy.special import ndtr
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from nifty_derivatives.dynamics import HestonParams,price,delta_states,heston_min_variance_delta
from nifty_derivatives.simulation import simulate_heston,hedge_short_call
from nifty_derivatives import implied_volatility
from phase3_validate import REGULAR,JUMPS,TS


def paired(a,b):
    diff=a.pnl*a.pnl-b.pnl*b.pnl; se=float(np.std(diff,ddof=1)/np.sqrt(len(diff)))
    return {'mean_squared_error_reduction':float(np.mean(diff)),'paired_se':se,'z':float(np.mean(diff)/se) if se else None}


def main():
    report=json.loads((ROOT/'docs/phase3_synthetic_results.json').read_text(encoding='utf-8'));T=TS[2];results={};F=K=100.;n=1800
    for world,true,seeds in [('heston',REGULAR,(617,1701)),('bates',JUMPS,(1701,))]:
        model=HestonParams(**report['pricing'][world]['fit']['heston']['model']);res={}
        for seed in seeds:
            p=simulate_heston(true,F,T,192,n,seed=seed,hedge_every=8);S=p.spot[:-1];v=p.variance[:-1];tt=T-p.times[:-1]
            premium=price(true,F,K,T,1.,'CE');iv=implied_volatility(premium,F,K,T,1.,'CE').volatility
            ds={'black_initial_iv':ndtr(np.log(S/K)/(iv*np.sqrt(tt[:,None]))+.5*iv*np.sqrt(tt[:,None]))};failed={}
            for name,func in [('heston_ordinary_delta_oracle',lambda i:delta_states(model,S[i],K,tt[i],v[i],tol=5e-5)),('heston_diffusion_projection_oracle',lambda i:heston_min_variance_delta(model,S[i],K,tt[i],v[i],tol=5e-5)),('heston_diffusion_projection_frozen',lambda i:heston_min_variance_delta(model,S[i],K,tt[i],np.full(n,model.v0),tol=5e-5))]:
                try:ds[name]=np.array([func(i) for i in range(len(tt))])
                except ValueError as e:failed[name]=str(e)
            ledgers={name:hedge_short_call(p,K,premium,a,2.) for name,a in ds.items()};comparisons={}
            for name in ('heston_diffusion_projection_oracle','heston_diffusion_projection_frozen'):
                if name not in ledgers:continue
                comparisons['black_minus_'+name]=paired(ledgers['black_initial_iv'],ledgers[name])
                if 'heston_ordinary_delta_oracle' in ledgers:comparisons['ordinary_minus_'+name]=paired(ledgers['heston_ordinary_delta_oracle'],ledgers[name])
            res[str(seed)]={'ledger':{n:l.summary for n,l in ledgers.items()},'paired_mse':comparisons,'failures':failed}
            print(world,seed,{n:round(l.summary['rmse'],4) for n,l in ledgers.items()},failed,flush=True)
        results[world]=res
    output={'scope':'Synthetic exploratory after observing ordinary delta; zero carry; same premium/path frequency; diffusion projection not full Bates optimum; oracle variance unavailable in actual data. Seed 617 repeats discovery paths, 1701 separate sample. MSE paired SE sampling uncertainty only.','results':results}
    (ROOT/'docs/phase3_hedge_projection.json').write_text(json.dumps(output,indent=2,allow_nan=False)+'\n',encoding='utf-8')

if __name__=='__main__':main()
