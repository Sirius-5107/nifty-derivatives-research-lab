"""Private exploratory stress strata on matched option-mark predictions.

No trading simulation, no regime selection, no inference that sparse
subgroups are independent. Thresholds are fixed before subgroup analysis.
"""
from pathlib import Path
import json
import sys
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/"src"))
from nifty_derivatives.empirical import MODELS
OUT=ROOT/"outputs/phase4"

def group_metrics(g):
    common=g[list(MODELS)].notna().all(axis=1)&np.isfinite(g.observed)
    out={"targets":len(g),"dates":int(g.date.nunique()),"common_targets":int(common.sum()),
         "common_dates":int(g.loc[common,"date"].nunique()),"models":{}}
    for model in MODELS:
        v=g.loc[common,model]-g.loc[common,"observed"]
        delta=v.abs()-(g.loc[common,"quadratic"]-g.loc[common,"observed"]).abs()
        daily=v.abs().groupby(g.loc[common,"date"]).mean()
        out["models"][model]={"available":int(g[model].notna().sum()),
             "common_mae":float(v.abs().mean()) if len(v) else None,
             "date_weighted_mae":float(daily.mean()) if len(daily) else None,
             "daily_delta_vs_quadratic":float(delta.groupby(g.loc[common,"date"]).mean().mean()) if len(delta) else None}
    return out

def stress(frame,vol):
    x=frame.copy()
    x["date"]=pd.to_datetime(x.date,errors="raise")
    if x.date.dt.year.ge(2025).any():raise ValueError("Final year not allowed")
    x=x.loc[x.period.eq("validation")].merge(vol,on="date",how="left",validate="many_to_one")
    x["DTE"]=pd.cut(np.rint(x["T"]*365),[0,14,30,60,90,180.00001],labels=["7-14","15-30","31-60","61-90","91-180"],include_lowest=False)
    x["abs_log_moneyness"]=pd.cut(x.k.abs(),[-1e-12,.05,.10,.25+1e-12],labels=["near","moderate","far"])
    x["volatility_state"]=x["volatility_state"].fillna("unavailable")
    return {col:{str(key):group_metrics(g) for key,g in x.groupby(col,observed=True)}
            for col in ("DTE","abs_log_moneyness","kind","OTM","forward_source","volatility_state")}

def main():
    z=pd.read_parquet(OUT/"variance_forecasts.parquet",columns=["date","ewma94"])
    z["date"]=pd.to_datetime(z.date)
    # Training-period quantiles, computed without validation outcomes.
    lo,hi=z.loc[z.date.dt.year.le(2021),"ewma94"].dropna().quantile([1/3,2/3]).tolist()
    z["volatility_state"]=pd.cut(z.ewma94,[-np.inf,lo,hi,np.inf],labels=["lower","middle","upper"]).astype(object)
    result={"scope":"private exploratory subgroup description, no significance or strategy filtering",
            "thresholds":{"EWMA_daily_variance_development_tertiles":[lo,hi],"moneyness_abs":[.05,.10,.25]},
            "samples":{}}
    for path in sorted(OUT.glob("*_predictions.parquet")):
        result["samples"][path.stem]=stress(pd.read_parquet(path),z[["date","volatility_state"]])
    (OUT/"stress_report.json").write_text(json.dumps(result,indent=2,allow_nan=False),encoding="utf-8")
    print("Stress report written for",len(result["samples"]),"separate datasets.")
if __name__=="__main__":main()
