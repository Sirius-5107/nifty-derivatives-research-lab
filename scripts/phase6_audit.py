"""Produce a date-level common-availability audit, never a combined strategy."""
import json,sys
from pathlib import Path
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from nifty_derivatives.predictive_audit import weekly_grid,validate_observation_dates,eligibility_grid
OUT=ROOT/'outputs/phase6'


def finite(frame,cols):
    return np.isfinite(frame[cols].apply(pd.to_numeric,errors='coerce')).all(axis=1)


def main():
    known=pd.DatetimeIndex(pd.read_parquet(ROOT/'outputs/phase4/variance_horizon_20.parquet',columns=['date']).date)
    v=pd.read_parquet(OUT/'variance_observations.parquet');v=v.loc[v.weekly_selected].copy()
    s=pd.read_parquet(OUT/'shape_observations.parquet')
    r=pd.read_parquet(OUT/'residual_observations.parquet');r=r.loc[r.horizon.eq(5)].copy()
    mask_v=finite(v,['realized_variance_annual','iv_variance_annual','ewma_variance_annual','calibrated_ewma','gap_forecast'])
    mask_s=finite(s,['skew','term','skew_target','term_target'])
    mask_r=finite(r,['quadratic_t','quadratic_future'])
    availability={};details={}
    for name,x,mask,h,full in [('variance',v,mask_v,20,True),('shape',s,mask_s,5,True),('residual',r,mask_r,5,False)]:
        a=validate_observation_dates(x,known,h,all_slots=full)
        if (a.crosses_split.to_numpy()&mask.to_numpy()).any():raise ValueError('Scored crossing boundary: '+name)
        if (a.target_date.isna().to_numpy()&mask.to_numpy()).any():raise ValueError('Scored missing future target: '+name)
        availability[name]=pd.to_datetime(x.loc[mask,'date']).unique()
        details[name]={'rows':len(x),'complete_rows':int(mask.sum()),'calendar_slots_observed':int(pd.to_datetime(x.date).nunique())}
    grid=eligibility_grid(known,availability)
    result={'scope':'private cross-family coverage only; each family forecasts a different outcome, no portfolio P&L or prediction-score aggregation','details':details,'periods':{}}
    for key,m in [('development',grid.date.dt.year<=2021),('validation',grid.date.dt.year.between(2022,2024))]:
        g=grid.loc[m];result['periods'][key]={'scheduled_dates':len(g),**{c:int(g[c].sum()) for c in (*availability,'all_families')}}
    grid.to_parquet(OUT/'common_coverage.parquet',index=False)
    (OUT/'common_coverage.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result,indent=2))
if __name__=='__main__':main()
