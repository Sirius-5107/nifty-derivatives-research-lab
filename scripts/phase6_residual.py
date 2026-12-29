"""Private Phase 6 cross-strike residual research; no execution, no final-year data."""
import json,sys,time
from pathlib import Path
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from nifty_derivatives.market_data import option_year,source_rates,source_futures,discount,external_forward,eligible
from nifty_derivatives.predict_residual import *
OUT=ROOT/'outputs/phase6'


def main():
    grid=pd.DatetimeIndex(pd.read_parquet(ROOT/'outputs/phase4/variance_horizon_20.parquet',columns=['date']).date).sort_values()
    if grid.has_duplicates or grid.year.max()>=2025:raise ValueError('Invalid known-session grid')
    origins=weekly_dates(grid)
    futures=source_futures(ROOT);futures=futures.loc[futures.index.get_level_values('date').year<=2024]
    rates=source_rates(ROOT);rates=rates.loc[rates.index.year<=2024]
    # No need to open option files before independent futures availability.
    available_years=sorted(set(futures.index.get_level_values('date').year));current_year=None;panels={}
    def day_options(day):
        nonlocal current_year,panels
        if current_year!=day.year:
            panels={d:g for d,g in eligible(option_year(ROOT,day.year)).groupby('date',sort=False)};current_year=day.year
        return panels.get(day,pd.DataFrame())
    def chains(day):
        if day.year not in available_years:return {}
        frame=day_options(day)
        if frame.empty:return {}
        result={}
        for exp,g in frame.groupby('expiry'):
            dte=(exp-day).days
            if not 1<=dte<=120:continue
            F=external_forward(futures,day,exp);D=discount(rates,day,dte)
            if F is None or D is None or g.strike.nunique()<10:continue
            result[exp]=(g,F,dte/365.,D)
        return result
    def fit(chain,excluded):
        g,F,T,D=chain;x=enrich(g,F,T,D);s=training(x,F,T,D,excluded)
        return x,s,quadratic_fit(s)
    def auxtrain(raw,held):
        g,F,T,D=raw;return training(enrich(g,F,T,D),F,T,D,held)
    rows=[];attempts=[];started=time.perf_counter()
    for j,day in enumerate(origins):
        ix=grid.get_loc(day);initial=chains(day)
        choices=[e for e in initial if 21<=(e-day).days<=60]
        selected=min(choices,key=lambda e:(abs((e-day).days-35),e)) if choices else None
        status='no_independent_forward_or_eligible_chain' if selected is None else 'ok'
        targets=None;origin=None;aux=None;held_aux=frozenset()
        if selected is not None:
            try:
                held=held_strikes(initial[selected][0]);x,s,q=fit(initial[selected],held)
                targets=origin_targets(x,held)
                if targets.empty:raise ValueError('no_initial_target')
                later=[e for e in initial if e>selected];aux=min(later) if later else None
                model=None
                if aux is not None:
                    try:
                        held_aux=held_strikes(initial[aux][0]);other=auxtrain(initial[aux],held_aux);model=ssvi_fit((s,other))
                    except (ValueError,RuntimeError,FloatingPointError,OverflowError):pass
                origin=residual_values(targets,s,q,model)
                keep=np.isfinite(origin['quadratic']);targets=targets.iloc[np.flatnonzero(keep)].copy()
                origin={m:v[keep] for m,v in origin.items()}
                if targets.empty:raise ValueError('no_initial_interior_target')
            except (ValueError,RuntimeError,FloatingPointError,OverflowError) as e:status='initial_fit_or_target_failure';targets=None
        for h in HORIZONS:
            end=endpoints(grid,ix,h)
            attempt={'date':day,'target_date':end,'horizon':h,'expiry':selected,'status':status,'signal_count':0,'quadratic_outcomes':0,'ssvi_outcomes':0}
            attempts.append(attempt)
            if end is None:attempt['status']='sealed_or_split_endpoint';continue
            if targets is None:continue
            attempt['signal_count']=len(targets)
            endpoint_status='ok';endmarks=None;endvalues={}
            future=chains(end)
            try:
                if selected not in future:raise ValueError('missing_future_same_expiry_chain')
                ex,st,qt=fit(future[selected],held)
                if aux in future:
                    try:mt=ssvi_fit((st,auxtrain(future[aux],held_aux)))
                    except (ValueError,RuntimeError,FloatingPointError,OverflowError):mt=None
                else:mt=None
                endmarks=ex.set_index(['strike','option_type']);endvalues=residual_values(ex,st,qt,mt)
                for m,v in endvalues.items():endmarks[m]=v
            except (ValueError,RuntimeError,FloatingPointError,OverflowError) as e:endpoint_status=str(e)
            for n,(_,mark) in enumerate(targets.iterrows()):
                key=(mark.strike,mark.option_type)
                row={'date':day,'target_date':end,'horizon':h,'expiry':selected,'strike':mark.strike,'kind':mark.option_type,
                     'signal_status':'ok','outcome_status':endpoint_status,'k':mark.k,'dte':(selected-day).days,'vega_fraction':mark.vega_fraction,
                     'quadratic_t':origin['quadratic'][n],'ssvi_t':origin['ssvi'][n],'quadratic_future':np.nan,'ssvi_future':np.nan}
                if endmarks is not None:
                    if key not in endmarks.index:row['outcome_status']='missing_exact_eligible_mark'
                    else:
                        em=endmarks.loc[key]
                        for m in ('quadratic','ssvi'):row[f'{m}_future']=float(em[m])
                        if not np.isfinite(row['quadratic_future']):row['outcome_status']='invalid_future_iv_vega_or_support'
                for m in ('quadratic','ssvi'):
                    attempt[f'{m}_outcomes']+=int(np.isfinite(row[f'{m}_t']) and np.isfinite(row[f'{m}_future']))
                rows.append(row)
            attempt['status']=endpoint_status
        if j%26==0:print(f'residual weekly index {j}/{len(origins)} rows={len(rows)} seconds={time.perf_counter()-started:.1f}',flush=True)
    OUT.mkdir(parents=True,exist_ok=True);obs=pd.DataFrame(rows);att=pd.DataFrame(attempts)
    obs.to_parquet(OUT/'residual_observations.parquet',index=False);att.to_parquet(OUT/'residual_attempts.parquet',index=False)
    report={'scope':'private local predictive statistics, no P&L, not executable, 2025 sealed','primary_horizon_sessions':5,
            'signal':'market IV minus independently fitted held-strike IV; same strike set excluded at endpoint','schedule':'first known session of ISO week, no substitution',
            'development':'2014-21 (external futures available only from 2020)','validation':'2022-24 already explored',
            'attempts':len(att),'status_counts':att.groupby(['horizon','status']).size().rename('count').reset_index().to_dict('records'),
            'outcome_status_counts':obs.groupby(['horizon','outcome_status']).size().rename('count').reset_index().to_dict('records'),
            'results':analyze(obs,att),'seconds':time.perf_counter()-started}
    (OUT/'residual_report.json').write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf8')
    for k,v in report['results'].items():print(k,{a:b for a,b in v.items() if a in ('development_dates','validation_dates','validation_rows','metrics','convergence','signal_coefficient')},flush=True)
if __name__=='__main__':main()
