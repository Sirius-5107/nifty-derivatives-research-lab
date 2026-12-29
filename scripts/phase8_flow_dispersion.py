"""Phase 8 synthetic falsification fixtures: quote flow and variance dispersion.

No source data, external APIs, market revenues, or network access. Worlds
are intentionally artificial and selected before simulation.
"""
import sys
def _offline(event,args):
    if event.startswith('socket.') and event != 'socket.gethostname':
        raise RuntimeError('Offline synthetic simulation: networking forbidden')
if __name__=='__main__':
    sys.addaudithook(_offline)
import json
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from nifty_derivatives.flow_execution import Quote,FlowEpisode,fit_flow,choose_side,taker_episode,passive_episode
from nifty_derivatives.dispersion import realized_second_moment,dispersion_proxy

def summary(rows):
    v=np.array([r['net'] for r in rows if r['net'] is not None],dtype=float)
    fill=np.array([r['filled'] for r in rows if r['filled'] is not None],dtype=float)
    selected=np.array([r['mid_move'] for r in rows if r['mid_move'] is not None and r['filled']],dtype=float)
    return dict(episodes=len(rows),resolved=len(v),filled_episodes=int(np.sum(fill>0)),
                mean_net_points=float(v.mean()) if len(v) else None,
                p05_net_points=float(np.quantile(v,.05)) if len(v) else None,
                positive_fraction=float(np.mean(v>0)) if len(v) else None,
                conditional_signed_mid_move_on_fills=float(selected.mean()) if len(selected) else None)

def flow_world(beta,spread,shock=.07):
    rng=np.random.default_rng(803)
    rows=[]
    for i in range(1200):
        imbalance=rng.uniform(-1,1)
        agressor=rng.normal()
        # independent origin-to-entry drift; after entry a future aggressor
        # shock is correlated with fill and subsequent adverse price movement.
        entry=100+rng.normal(0,.2)
        exit=entry+beta*imbalance+shock*agressor+rng.normal(0,.03)
        bidvol=max(0.,-agressor*8)+rng.uniform(0,1)
        askvol=max(0.,agressor*8)+rng.uniform(0,1)
        def quote(mid):
            return Quote(mid-spread/2,mid+spread/2,3.,3.)
        rows.append(FlowEpisode(i*3,i*3+1,i*3+2,imbalance,quote(100),quote(entry),quote(exit),bidvol,askvol))
    result={}
    for stress,fee in [('illustrative',.002),('stress_3x_fee',.006)]:
        arms={k:[] for k in ('cash','taker_signal','taker_static_long','taker_static_short',
                             'passive_signal','passive_static_long','passive_static_short','passive_signal_queue_2x')}
        allmid=[]; predictions=[]; actuals=[]; signal_count=0
        for r in rows[400:]:
            intercept,slope,n=fit_flow(rows,r.origin)
            p=intercept+slope*r.imbalance
            side=choose_side(p,r.origin_quote.spread+2*fee)
            signal_count+=bool(side)
            predictions.append(p)
            actuals.append(r.exit_quote.mid-r.entry_quote.mid)
            allmid.append(side*actuals[-1])
            for k,side2 in [('cash',0),('taker_signal',side),('taker_static_long',1),('taker_static_short',-1)]:
                arms[k].append(taker_episode(r,side2,fee))
            for k,side2,queue in [('passive_signal',side,1),('passive_static_long',1,1),
                                  ('passive_static_short',-1,1),('passive_signal_queue_2x',side,2)]:
                arms[k].append(passive_episode(r,side2,fee,queue_multiplier=queue))
        result[stress]={'signals':signal_count,'n_test':800,'forecast_rmse':float(np.sqrt(np.mean((np.array(actuals)-predictions)**2))),
                       'zero_forecast_rmse':float(np.sqrt(np.mean(np.array(actuals)**2))),
                       'signal_mid_move_mean_before_fills':float(np.mean(allmid)),
                       'arms':{k:summary(v) for k,v in arms.items()}}
    return result

def dispersion_world(premium,regime_jump=False):
    rng=np.random.default_rng(809)
    n=6; period=20; weights=np.ones(n)/n; sigma=.20
    # Each 20-session block is independent, fixed weights/no rebalancing.
    # Need constituent variance inputs and independent index; this fixture
    # models them from known synthetic parameters, not historical data.
    data=[]
    for i in range(240):
        regime=.28+.15*np.sin(i/12.)
        realized_corr=.80 if regime_jump and 140<=i<170 else regime
        implied=np.clip(regime+premium,0,.99)
        cov=(np.eye(n)*(1-realized_corr)+np.ones((n,n))*realized_corr)*sigma**2/252
        returns=rng.multivariate_normal(np.zeros(n),cov,size=period)
        rv,rv_index,_=realized_second_moment(weights,returns)
        qconst=np.ones(n)*sigma
        qindex=(1/n+(1-1/n)*implied)*sigma**2
        p=dispersion_proxy(weights,qconst,qindex,rv,rv_index)
        data.append(p)
    result={}
    for name,cost in [('zero',0.),('illustrative_proxy_friction',.001),('stress_3x_proxy_friction',.003)]:
        ar={k:[] for k in ('cash','static_long','static_short','conditional_long','conditional_signed')}
        jump=[]
        for i,p in enumerate(data[80:],80):
            # Only completed prior non-overlapping windows.
            past=data[i-24:i]
            estimate=np.mean([z['realized_average_correlation'] for z in past])
            direction=choose_side(p['implied_average_correlation']-estimate,.10)
            for k,side in [('cash',0),('static_long',1),('static_short',-1),
                           ('conditional_long',max(0,direction)),('conditional_signed',direction)]:
                ar[k].append(side*p['proxy']-abs(side)*cost)
            if regime_jump and 140<=i<170:jump.append(p['proxy']-cost)
        result[name]={'n_test':160,'cost_annual_variance':cost,
            'arms':{k:{'mean_net_variance':float(np.mean(a)),'p05_net_variance':float(np.quantile(a,.05)),
                       'positive_fraction':float(np.mean(np.array(a)>0)),
                       'active_nonzero_outcomes':int(np.count_nonzero(a))}
                     for k,a in ar.items()},'static_long_crisis_mean':float(np.mean(jump)) if jump else None}
    return result

def main():
    out=ROOT/'outputs'/'phase8'
    out.mkdir(parents=True,exist_ok=True)
    r={'scope':'Synthetic only. Artificial order flow, quoted points, fees, depth, volume and covariance. Dispersion is a variance-swap proxy, not an option basket or return on capital. No real data.',
       'flow':{k:flow_world(*v) for k,v in {
           'predictive_narrow':(.10,.02),'predictive_wide':(.10,.12),'null_adverse':(0.,.02)}.items()},
       'dispersion':{k:dispersion_world(*v) for k,v in {
           'positive_correlation_premium':(.15,False),'no_correlation_premium':(0.,False),
           'unexpected_crisis_correlation':(.15,True)}.items()}}
    (out/'flow_dispersion_synthetic.json').write_text(json.dumps(r,indent=2,allow_nan=False),encoding='utf-8')
    print("Synthetic flow and dispersion studies complete: 3 artificial worlds each; no market P&L")
if __name__=='__main__':
    main()
