"""Fixed-cohort hedge research, independent of market source and delta fit.

The ledger receives dated marks and prior-session decisions. This module adds
common exposure, explicit no-fit accounting and matched risk comparisons.
No input is deemed authorized or executable merely by passing this API.
"""
from dataclasses import dataclass
from datetime import date
from collections import Counter
from .research_stats import moving_block_mean
import pandas as pd
from typing import Mapping
import numpy as np
from .futures_ledger import (SessionMark, HedgeDecision, LedgerCosts, Funding,
                             futures_hedge_episode)


@dataclass(frozen=True)
class PairSelection:
    expiry: date
    strike: float
    forward: float


def choose_pair(chains, decision_day, *, min_days=21, max_days=45, target_days=30):
    """Select a same-expiry-future ATM call/put pair on the decision day only.

    `chains` is a sequence of empirical.Chain, with actual dated expiries,
    eligible marks and independent same-expiry forward. Pick nearest 30 days,
    then nearest log-forward moneyness; deterministic ties. No future path
    data or model fit is used. No substitution if the selected future path fails.
    """
    if type(decision_day) is not date or not 0<min_days<=target_days<=max_days:
        raise ValueError('Invalid decision date or maturity rule')
    candidates=[]
    for c in chains:
        if type(c.expiry) is not date: raise ValueError('Use actual date expiry')
        days=(c.expiry-decision_day).days
        F=c.independent_forward
        if not min_days<=days<=max_days or F is None or not np.isfinite(F) or F<=0: continue
        keys=Counter((float(m.strike),m.kind) for m in c.marks)
        if any(n!=1 for n in keys.values()): raise ValueError('Duplicate strike-side marks')
        strikes={k for k,side in keys if side=='CE' and (k,'PE') in keys and np.isfinite(k) and k>0}
        if not strikes: continue
        K=min(strikes,key=lambda k:(abs(np.log(k/F)),k))
        candidates.append((abs(days-target_days),days,abs(np.log(K/F)),K,PairSelection(c.expiry,K,float(F))))
    if not candidates: raise ValueError('No eligible same-expiry-future ATM pair')
    return min(candidates,key=lambda x:x[:4])[-1]


def monthly_decisions(calendar):
    """First known session of each month, not first day with a successful fit."""
    dates=tuple(calendar)
    if any(type(d) is not date for d in dates) or any(b<=a for a,b in zip(dates,dates[1:])):
        raise ValueError('Calendar must be strictly increasing actual dates')
    return tuple(i for i,d in enumerate(dates) if i==0 or (d.year,d.month)!=(dates[i-1].year,dates[i-1].month))


@dataclass(frozen=True)
class Episode:
    episode_id: str
    side: str  # CE or PE
    expiry: date
    strike: float
    sessions: tuple[SessionMark,...]
    option_lot_sizes: tuple[int,...]  # explicit for EVERY observed session
    decisions: Mapping[str,tuple[HedgeDecision,...]]
    model_failures: Mapping[str,str]
    mark_proxy: str

    def validate(self, holding_sessions):
        if not self.episode_id or self.side not in ('CE','PE') or not np.isfinite(self.strike) or self.strike<=0:
            raise ValueError('Explicit episode ID, side and strike required')
        if not isinstance(holding_sessions,int) or holding_sessions<1 or len(self.sessions)!=holding_sessions+2:
            raise ValueError('Episode must contain information, entry and fixed holding sessions')
        if len(self.option_lot_sizes)!=len(self.sessions) or any(not isinstance(x,(int,np.integer)) or isinstance(x,(bool,np.bool_)) or x<=0 for x in self.option_lot_sizes):
            raise ValueError('Explicit documented lot size required on every session')
        if len(set(self.option_lot_sizes))!=1: raise ValueError('Unreconciled option multiplier amendment')
        if self.sessions[-1].day>=self.expiry: raise ValueError('Pre-expiry mark-close episode only')
        if any(b.session!=a.session+1 or b.day<=a.day for a,b in zip(self.sessions,self.sessions[1:])):
            raise ValueError('Missing known session; no imputation')
        if 'unhedged' in self.decisions or 'unhedged' in self.model_failures:
            raise ValueError('Reserved unhedged comparator is generated internally')
        if set(self.decisions)&set(self.model_failures): raise ValueError('Model cannot be both fit and failed')


def compare_episode(episode, model_names, *, holding_sessions=5, scales=(1,10),
                    cost_scenarios=None, funding=Funding(), initial_cash=0.):
    """Same episode for each model, costs and signed positions; errors not silently dropped."""
    episode.validate(holding_sessions)
    names=tuple(model_names)
    if len(set(names))!=len(names) or 'unhedged' in names: raise ValueError('Duplicate/reserved model')
    if any(not isinstance(s,int) or isinstance(s,bool) or s<=0 for s in scales): raise ValueError('Invalid exposure scale')
    if cost_scenarios is None: cost_scenarios={'zero':LedgerCosts()}
    if not cost_scenarios or any(not isinstance(v,LedgerCosts) for v in cost_scenarios.values()): raise ValueError('Explicit cost scenarios')
    sessions=episode.sessions
    decisions=dict(episode.decisions)
    decisions['unhedged']=tuple(HedgeDecision(s.day,None,0.) for s in sessions[:-2])
    rows=[]
    for model in (*names,'unhedged'):
        for scale in scales:
            for signed in (-scale,scale):
                for scenario,costs in cost_scenarios.items():
                    row={'id':episode.episode_id,'as_of':sessions[0].day.isoformat(),'side':episode.side,
                         'option_lots':signed,'cost':scenario,'model':model,'status':'ok'}
                    try:
                        if model not in decisions: raise ValueError(episode.model_failures.get(model,'missing model decisions'))
                        result=futures_hedge_episode(sessions,decisions[model],signed,int(episode.option_lot_sizes[0]),
                            episode.expiry,mark_proxy=episode.mark_proxy,costs=costs,funding=funding,initial_cash=initial_cash)
                        units=abs(signed)*episode.option_lot_sizes[0]
                        row.update(gross_points=result.gross_pnl/units,net_points=result.net_pnl/units,
                                   cost_points=(result.fees+result.slippage)/units,
                                   funding_points=result.funding_pnl/units,future_turnover_points=result.futures_turnover/units,
                                   hedge_trades=sum(t.instrument=='futures' for t in result.trades),
                                   peak_margin=result.peak_margin,cash_error=result.reconciliation_error)
                    except ValueError as e:
                        row.update(status='failed',reason=str(e))
                    rows.append(row)
    return rows


def _metrics(rows):
    if not rows:return {'n':0}
    a=np.array([r['net_points'] for r in rows]); g=np.array([r['gross_points'] for r in rows])
    n_tail=max(1,int(np.ceil(.05*len(a))))
    return {'n':len(a),'net_mean':float(a.mean()),'net_mae_zero':float(abs(a).mean()),
            'net_rmse_zero':float(np.sqrt(np.mean(a*a))), 'net_sd':float(a.std()),
            'gross_mean':float(g.mean()),'gross_sd':float(g.std()),'gross_rmse_zero':float(np.sqrt(np.mean(g*g))),
            'worst_5pct_mean_pnl':float(np.sort(a)[:n_tail].mean()),'tail_count':n_tail,
            'mean_cost_points':float(np.mean([r['cost_points'] for r in rows])),
            'mean_future_turnover_points':float(np.mean([r['future_turnover_points'] for r in rows]))}


def summarize(rows, model_names, benchmark='black_observed', *, scheduled_dates=None):
    """Coverage and pairwise/common comparisons for each side/exposure/cost.

    No mixing of long and short P&L; all models are evaluated on shared episode
    IDs for common metrics. Zero-target RMS is not volatility, and cannot be
    interpreted as alpha. Compare net mean, dispersion, cost and worst-tail too.
    """
    models=(*model_names,'unhedged')
    if benchmark not in models: raise ValueError('Benchmark missing')
    observed_days=sorted({r['as_of'] for r in rows})
    slots=pd.DatetimeIndex(pd.to_datetime(list(scheduled_dates) if scheduled_dates is not None else observed_days)).to_period('M')
    if slots.duplicated().any():raise ValueError('Expected one planned monthly slot per decision date')
    if len(slots):slots=pd.period_range(slots.min(),slots.max(),freq='M')
    groups={}
    for r in rows:
        k=(r['side'],r['option_lots'],r['cost']); name=r['model']
        m=groups.setdefault(k,{}).setdefault(name,{})
        if r['id'] in m: raise ValueError('Duplicate matched result')
        m[r['id']]=r
    report={}
    for k,model_rows in groups.items():
        if set(model_rows)!=set(models): raise ValueError('Every model must record every planned outcome')
        expected=set(model_rows[benchmark])
        if any(set(v)!=expected for v in model_rows.values()):raise ValueError('Model cohort drift')
        ok={m:{i:r for i,r in v.items() if r['status']=='ok'} for m,v in model_rows.items()}
        common=set.intersection(*(set(v) for v in ok.values()))
        g={}
        for m in models:
            pair=set(ok[m])&set(ok[benchmark]); ids=sorted(pair)
            x=[ok[m][i] for i in ids]; b=[ok[benchmark][i] for i in ids]
            # Equal-date paired differences (without inference from tiny fixture).
            daily={}; daily_net={}
            for a,z in zip(x,b):
                if a['as_of']!=z['as_of']:raise ValueError('Mismatched model dates')
                daily.setdefault(a['as_of'],[]).append(abs(a['net_points'])-abs(z['net_points']))
                daily_net.setdefault(a['as_of'],[]).append(a['net_points']-z['net_points'])
            def blocks(d):
                if not d:return {}
                ser=pd.Series({pd.Period(k,freq='M'):float(np.mean(v)) for k,v in d.items()})
                grid=ser.reindex(slots).to_numpy()
                return {str(b):moving_block_mean(grid,b) for b in (1,2,4)}
            g[m]={'own':_metrics(list(ok[m].values())), 'common':_metrics([ok[m][i] for i in sorted(common)]),
                  'pairwise':_metrics(x),'pairwise_benchmark':_metrics(b),
                  'paired_date_mean_absolute_loss_difference':float(np.mean([np.mean(v) for v in daily.values()])) if daily else None,
                  'paired_net_mean_difference':float(np.mean([a['net_points']-z['net_points'] for a,z in zip(x,b)])) if x else None,
                  'paired_absolute_loss_blocks':blocks(daily),'paired_net_points_blocks':blocks(daily_net),
                  'paired_dates':len(daily),'failed':len(expected)-len(ok[m]),
                  'failure_reasons':dict(Counter(r.get('reason','unknown') for r in model_rows[m].values() if r['status']!='ok'))}
        report['/'.join(map(str,k))]={'planned':len(expected),'common':len(common),'models':g,
           'exploratory_common_net_mean_rank':sorted(models,key=lambda m:g[m]['common'].get('net_mean',-np.inf),reverse=True) if common else []}
    return report
