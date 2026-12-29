"""Offline weekly variance test using materialized Phase 6 ATM30 and Phase 4 returns.

This alternative reads only existing local feature tables, not source chains.
Reject Python socket creation/connect/DNS attempts before importing dependencies.
"""
import sys

def offline(event,args):
    if event in ('socket.__new__','socket.connect','socket.connect_ex','socket.getaddrinfo','socket.gethostbyname','socket.gethostbyname_ex'):
        raise RuntimeError('Offline predictive research: networking forbidden')
sys.addaudithook(offline)
import json
from dataclasses import asdict
from pathlib import Path
import pandas as pd
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from nifty_derivatives.predict_variance import observation_grid,fit_gap,score,HORIZON
from nifty_derivatives.research_stats import moving_block_mean
OUT=ROOT/'outputs/phase6'


def main():
    x=pd.read_parquet(ROOT/'outputs/phase4/variance_horizon_20.parquet',columns=['date','return'])
    grid=observation_grid(x.date,x['return']);grid=grid.loc[grid.weekly_selected].copy()
    shapes=pd.read_parquet(OUT/'shape_observations.parquet',columns=['date','atm30'])
    if shapes.date.duplicated().any() or not shapes.date.dt.year.le(2024).all():raise ValueError('Invalid or sealed ATM table')
    obs=grid.merge(shapes,on='date',how='left',validate='one_to_one')
    obs['iv_variance_annual']=obs.atm30**2
    train=obs.loc[obs.split.eq('development')]
    fit=fit_gap(train.realized_variance_annual,train.ewma_variance_annual,train.iv_variance_annual)
    obs['calibrated_ewma'],obs['gap_forecast']=fit.predict(obs.ewma_variance_annual,obs.iv_variance_annual)
    # Diagnostic added after initial weekly results: fair IV-only calibration
    # on exactly the same development support; no validation re-fitting.
    cols=['realized_variance_annual','ewma_variance_annual','iv_variance_annual']
    keep=np.isfinite(train[cols]).all(axis=1)&train.ewma_variance_annual.gt(0)&train.iv_variance_annual.gt(0)&train.realized_variance_annual.ge(0)
    iv_scale=float((train.loc[keep,'realized_variance_annual']/train.loc[keep,'iv_variance_annual']).mean())
    obs['calibrated_iv']=obs.iv_variance_annual*iv_scale
    val=obs.loc[obs.split.eq('validation')].copy()
    y=val.realized_variance_annual.to_numpy();g=val.gap_forecast.to_numpy();q=val.calibrated_iv.to_numpy()
    paired=np.isfinite(y)&np.isfinite(g)&np.isfinite(q)&(g>0)&(q>0)&(y>=0)
    dif=np.full(len(val),np.nan);dif[paired]=np.log(g[paired])+y[paired]/g[paired]-np.log(q[paired])-y[paired]/q[paired]
    diagnostic={'label':'post-initial-result diagnostic, training-only IV calibration','iv_scale':iv_scale,'paired_dates':int(paired.sum()),'calibrated_iv_qlike':float(np.mean(np.log(q[paired])+y[paired]/q[paired])),'calibrated_iv_rmse':float(np.sqrt(np.mean((q[paired]-y[paired])**2))),'gap_minus_calibrated_iv':{str(b):moving_block_mean(dif,b) for b in (4,8,12)}}
    report={'scope':'private weekly predictive research on materialized local features, no trade or P&L',
            'horizon_known_sessions':HORIZON,'atm_proxy_calendar_days':30,'fit_weekly_development':asdict(fit),
            'primary_weekly_validation':score(val),'calibrated_iv_diagnostic':diagnostic,'primary_weekly_by_year':{str(y):score(val.loc[val.date.dt.year.eq(y)]) for y in (2022,2023,2024)},
            'limitations':['30-calendar-day ATM feature from same-day shape study, approximate match to 20 known sessions','not a model-free variance swap strike','asynchronous daily marks and forward proxy','no fresh raw data reads; daily alternative not run','overlap and exploratory intervals']}
    obs.to_parquet(OUT/'variance_observations.parquet',index=False)
    (OUT/'variance_report.json').write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps(report,indent=2),flush=True)
if __name__=='__main__':main()
