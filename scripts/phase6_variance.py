"""Local candidate-data predictive research. No execution or P&L; 2025 sealed."""
import json,sys
from dataclasses import asdict
from pathlib import Path
import pandas as pd
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from nifty_derivatives.market_data import option_year,eligible,source_rates,source_futures,DEVELOPMENT,VALIDATION
from nifty_derivatives.predict_variance import observation_grid,constant_maturity,fit_gap,score,TARGET_DAYS,HORIZON
OUT=ROOT/'outputs/phase6'


def main():
    x=pd.read_parquet(ROOT/'outputs/phase4/variance_horizon_20.parquet',columns=['date','return'])
    grid=observation_grid(x.date,x['return']);dates=set(grid.date)
    rates=source_rates(ROOT);rates=rates.loc[rates.index.year<=2024]
    futures=source_futures(ROOT);futures=futures.loc[futures.index.get_level_values('date').year<=2024]
    rows=[]
    for year in (*DEVELOPMENT,*VALIDATION):
        frame=eligible(option_year(ROOT,year));n=0
        for d,g in frame.groupby('date'):
            if d not in dates:raise ValueError('Option date missing from shared calendar')
            r=constant_maturity(g,d,rates,futures);r['date']=d;rows.append(r);n+=r['iv_status']=='ok'
        print(f'{year}: valid ATM variance dates={n}',flush=True)
    obs=grid.merge(pd.DataFrame(rows),on='date',how='left',validate='one_to_one')
    obs['iv_status']=obs.iv_status.fillna('missing_eligible_options')
    train=obs.loc[obs.split.eq('development')&obs.weekly_selected]
    fit=fit_gap(train.realized_variance_annual,train.ewma_variance_annual,train.iv_variance_annual)
    obs['calibrated_ewma'],obs['gap_forecast']=fit.predict(obs.ewma_variance_annual,obs.iv_variance_annual)
    val=obs.loc[obs.split.eq('validation')]
    report={'scope':'private exploratory predictive statistical research; daily marks, approximate matched horizon; no trade or P&L',
            'horizon_known_sessions':HORIZON,'atm_proxy_calendar_days':TARGET_DAYS,'fit_weekly_development':asdict(fit),
            'primary_weekly_validation':score(val),'secondary_daily_validation':score(val,weekly=False),
            'primary_weekly_by_year':{str(y):score(val.loc[val.date.dt.year.eq(y)]) for y in VALIDATION},
            'iv_status_by_split':{p:g.iv_status.value_counts().to_dict() for p,g in obs.groupby('split')},
            'iv_forward_pairs_by_split':{p:g.groupby(['lower_forward','upper_forward']).size().rename('n').reset_index().to_dict('records') for p,g in obs.groupby('split')},
            'term_decreasing_by_split':{p:int(g.term_decreasing.eq(True).sum()) for p,g in obs.groupby('split')},
            'limitations':['ATM IV, not model-free variance swap strike','29 calendar days approximates 20 sessions, fixed ex ante','asynchronous EOD marks, rates and parity proxy','development-only calibration fixed for validation','overlapping targets and incomplete known calendar; intervals descriptive','daily arm evaluates frozen weekly coefficients; no retuning']}
    OUT.mkdir(parents=True,exist_ok=True)
    obs.to_parquet(OUT/'variance_observations.parquet',index=False)
    (OUT/'variance_report.json').write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps(report,indent=2),flush=True)

if __name__=='__main__':main()
