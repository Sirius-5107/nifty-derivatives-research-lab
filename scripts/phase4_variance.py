"""Private causal variance forecasts on the existing local daily index series.
No trading, only option calendar dates used. Final 2025 observations excluded before fitting/scoring.
"""
import json,sys
from pathlib import Path
from dataclasses import asdict
import pandas as pd
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/"src"))
from nifty_derivatives.variance import *
from nifty_derivatives.market_data import option_year,DEVELOPMENT,VALIDATION
OUT=ROOT/"outputs/phase4"

def main():
    # Known-session union, not a certified exchange calendar.
    spot=pd.read_parquet(ROOT/"data/raw/phase0/yahoo_nsei_2014_2025.parquet")
    spot=spot.loc[spot.index.year<=2024,("Close","^NSEI")].astype(float)
    if spot.index.duplicated().any() or (spot<=0).any():raise ValueError("Bad index spot data")
    known=set(spot.index)
    for y in (*DEVELOPMENT,*VALIDATION):known.update(option_year(ROOT,y).date.unique())
    cal=json.loads((ROOT/"outputs/phase0_calendar.json").read_text())
    known.update(d for d in pd.to_datetime(cal["unresolved_option_dates"]) if d.year<=2024)
    index=pd.DatetimeIndex(sorted(known));prices=spot.reindex(index);r=np.log(prices).diff().to_numpy()
    fitmask=index.year<=2021; g=fit_garch(r[fitmask]);sv=fit_logsv(r[fitmask])
    initial=float(np.nanmean(r[fitmask]**2))
    forecasts,ess=forecast_horizon(r,initial,g,sv);y=future_realized(r)
    # Exclude cross-split target sessions.
    years=index.year.to_numpy();val=(years>=2022)&(years<=2024)&(np.r_[years[1:],9999]<=2024)
    score,valid=score_forecasts(y,forecasts,val)
    report={"scope":"private local historical close-to-close variance forecast; final 2025 excluded; physical variance proxy",
            "garch":asdict(g),"logsv":asdict(sv),"training_returns":int(np.isfinite(r[fitmask]).sum()),
            "candidate_validation_days":int(val.sum()),"missing_spot_marks":int(prices.isna().sum()),
            "particle_ESS_median":float(np.nanmedian(ess[val])),"metrics":score,"by_year":{}}
    for yr in range(2022,2025):report["by_year"][str(yr)]=score_forecasts(y,forecasts,val&(years==yr))[0]
    # Sensitivity to Monte Carlo seed, predeclared here. No seed selection.
    alt,_=particle_logsv(r,sv,seed=1701)
    report["particle_seed_1701"]=score_forecasts(y,{"particle_logsv":alt},valid)[0]
    OUT.mkdir(parents=True,exist_ok=True)
    pd.DataFrame({"date":index,"return":r,"next_squared_return":y,**forecasts,"common_validation":valid}).to_parquet(OUT/"variance_forecasts.parquet",index=False)
    (OUT/"variance_report.json").write_text(json.dumps(report,indent=2,allow_nan=False),encoding="utf-8")
    print(json.dumps(report,indent=2),flush=True)
    # Secondary, exploratory horizon sensitivity, distinct from the original
    # one-day target. Overlapping target windows require time-block inference.
    multi={}
    for h in (5,20):
        preds,_=forecast_horizon(r,initial,g,sv,h=h)
        future=future_realized(r,h=h)
        allowed=(years>=2022)&(years<=2024)&(np.r_[years[h:],np.full(h,9999)]<=2024)
        metrics,common=score_forecasts(future,preds,allowed)
        multi[str(h)]={"eligible_dates":int(allowed.sum()),"metrics":metrics}
        pd.DataFrame({"date":index,"return":r,"future_mean_squared_return":future,**preds,"common_validation":common}).to_parquet(OUT/f"variance_horizon_{h}.parquet",index=False)
    (OUT/"variance_horizons_report.json").write_text(json.dumps({"scope":"Secondary exploratory overlapping future-return windows, physical variance only", "horizons":multi},indent=2,allow_nan=False),encoding="utf-8")
    print(json.dumps(multi,indent=2),flush=True)
if __name__=="__main__":main()
