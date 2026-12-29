"""Private Phase 6 E4/E5: predict constant-maturity IV shape; never simulate fills."""
import json,sys,time
from pathlib import Path
import pandas as pd
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from nifty_derivatives.market_data import option_year,source_rates,source_futures,DEVELOPMENT,VALIDATION
from nifty_derivatives.predict_shape import weekly_windows,snapshot_shape,shape_comparison

OUT=ROOT/'outputs/phase6'

def main():
    cal=pd.DatetimeIndex(pd.read_parquet(ROOT/'outputs/phase4/variance_horizon_20.parquet',columns=['date']).date)
    cal=cal[cal.year<=2024]
    obs=weekly_windows(cal)
    requested=set(obs.date)|set(obs.target_date.dropna())
    fut=source_futures(ROOT);fut=fut.loc[fut.index.get_level_values('date').year<=2024]
    rates=source_rates(ROOT);rates=rates.loc[rates.index.year<=2024]
    records={};started=time.perf_counter()
    for year in (*DEVELOPMENT,*VALIDATION):
        frame=option_year(ROOT,year)
        frame=frame.loc[frame.date.isin(requested)]
        for d,g in frame.groupby('date'):
            records[d]=snapshot_shape(g,d,rates,fut)
        print(f'{year}: cumulative snapshots={len(records)} seconds={time.perf_counter()-started:.1f}',flush=True)
    features=pd.DataFrame.from_dict(records,orient='index').rename_axis('date').reset_index()
    obs=obs.merge(features,on='date',how='left',validate='many_to_one')
    target=features.rename(columns={c:c+'_target' if c!='date' else 'target_date' for c in features})
    obs=obs.merge(target,on='target_date',how='left',validate='many_to_one')
    obs['status']=np.where(obs.target_date.isna(),'boundary',np.where(obs[['skew','term','skew_target','term_target']].notna().all(axis=1),'both_pairs',np.where(obs[['skew','term']].isna().all(axis=1),'no_signal','partial_or_missing_target')))
    report={'scope':'private exploratory shape-level statistical prediction; daily marks and parity approximations, no P&L, final year not loaded','protocol':{'primary_horizon_sessions':5,'schedule':'first known session per ISO week','skew':'30-calendar-day IV(-5% log-forward-moneyness) minus IV(+5%)','term':'60-calendar-day ATM IV minus 30-day ATM IV','interpolation':'linear IV in log-forward strike, maximum 0.04 bracket; total variance in maturity, maximum 45-calendar-day bracket; no extrapolation','forward':'eligible local same-expiry futures close or same-day parity with five pairs and 30bp max MAD','forecast':'OLS target level on current level, development only; persistence and development target mean baselines'},'shape':{},'elapsed_seconds':time.perf_counter()-started}
    for feature in ('skew','term'):
        report['shape'][feature]=shape_comparison(obs,feature)
    report['forward_basis_validation']={c:{str(k):int(v) for k,v in obs.loc[obs.period=='validation',c].value_counts(dropna=False).items()} for c in ('skew_basis','term_basis')}
    OUT.mkdir(parents=True,exist_ok=True)
    obs.to_parquet(OUT/'shape_observations.parquet',index=False)
    (OUT/'shape_report.json').write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps(report,indent=2,allow_nan=False))

if __name__=='__main__':main()
