"""Private Phase 4 inference. No data acquisition, trading, P&L or publication."""
from pathlib import Path
import argparse
import json
import sys
import pandas as pd
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from nifty_derivatives.research_stats import (PRICE_MODELS,VARIANCE_MODELS,
                                               price_comparison,variance_comparison)
OUT=ROOT/"outputs/phase4"

def pricing_file(path,repetitions):
    frame=pd.read_parquet(path)
    date=pd.to_datetime(frame.date,errors="raise")
    if (date.dt.year>=2025).any():raise ValueError("Final-year predictions forbidden")
    required={"date","mode","period","observed","OTM",*PRICE_MODELS}
    if not required.issubset(frame.columns):raise ValueError("Missing pricing schema")
    # Keep alternate/additional samples independently labelled. No silent pooling.
    mode=path.name.removesuffix("_predictions.parquet")
    result={"sample":mode,"source":path.name,"periods":{}}
    fit_path=path.with_name(f"{mode}_fits.json")
    if fit_path.exists():
        records=json.loads(fit_path.read_text(encoding="utf-8-sig"))
        result["attempted_dates"]=len(records)
        result["fit_outcomes"]=dict(pd.Series([r["status"] for r in records]).value_counts().astype(int))
    for period,g in frame.groupby("period",sort=True):
        rows={}
        for label,x in (("all",g),("OTM",g[g.OTM])):
            if x.empty:continue
            common=np.isfinite(x[list(PRICE_MODELS)].to_numpy(float)).all(axis=1)&np.isfinite(x.observed)
            entry={"targets":len(x),"dates":int(x.date.nunique()),"common_targets":int(common.sum()),
                   "common_dates":int(x.loc[common,"date"].nunique()),"comparisons":{}}
            for base in ("atm","quadratic"):
                for model in PRICE_MODELS:
                    if base==model:continue
                    entry["comparisons"][f"{model}_vs_{base}"]={
                        scope:price_comparison(x,model,base,scope=scope,repetitions=repetitions)
                        for scope in ("pairwise","common")}
            rows[label]=entry
        result["periods"][period]=rows
    return result

def variance_file(path,repetitions,*,horizon=1,blocks=(10,20,40)):
    frame=pd.read_parquet(path)
    if horizon>1:
        frame=frame.rename(columns={"future_mean_squared_return":"next_squared_return"})
    years=pd.to_datetime(frame.date,errors="raise").dt.year
    if (years>=2025).any():raise ValueError("Final-year forecasts forbidden")
    val=frame[years.between(2022,2024)].copy()
    result={}
    for label,x in [("all_validation",val),*((str(y),val[pd.to_datetime(val.date).dt.year.eq(y)]) for y in range(2022,2025))]:
        if x.empty:continue
        result[label]={"session_grid":len(x),"horizon_sessions":horizon,"blocks":list(blocks),"comparisons":{}}
        for model in VARIANCE_MODELS:
            if model=="ewma94":continue
            result[label]["comparisons"][f"{model}_vs_ewma94"]={
                scope:variance_comparison(x,model,scope=scope,repetitions=repetitions,blocks=blocks)
                for scope in ("pairwise","common")}
    return result

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--repetitions",type=int,default=3000)
    parser.add_argument("--exclude-additional",action="store_true",help="Explicit quarterly-only report")
    args=parser.parse_args()
    if args.repetitions<100:raise ValueError("At least 100 bootstrap repetitions")
    inputs=sorted(OUT.glob("*_predictions.parquet"))
    if args.exclude_additional:inputs=[p for p in inputs if "_additional_" not in p.name]
    report={"scope":"private local exploratory estimates; no simulation or trade; final 2025 excluded from estimation and scoring",
            "sample_separation":"Each file is evaluated independently; additional dates are not pooled.",
            "method":{"pricing":"paired MAE on identical targets, equally weighted across dates; contiguous moving-block bootstrap of quarterly/monthly/weekly slots, or observed dates if frequent; missing slots retained",
                      "variance":"paired QLIKE on complete known-session validation grid, missing outcomes and forecasts retained as holes",
                      "price_blocks":[1,2,4],"variance_blocks":[10,20,40],"variance_multisession_blocks":[20,40,60],"bootstrap_repetitions":args.repetitions,"seed":5107,
                      "interval_caution":"Percentile 95% intervals are descriptive exploratory uncertainty, not multiplicity-adjusted tests. Sparse dates and few effective blocks limit inference. No claim of model superiority from intervals alone."},
            "pricing":{},"variance":{},"variance_horizons":{}}
    for p in inputs:
        result=pricing_file(p,args.repetitions)
        report["pricing"][result["sample"]]=result
        print("Pricing",result["sample"], "periods",list(result["periods"]),flush=True)
    vp=OUT/"variance_forecasts.parquet"
    if vp.exists():report["variance"]=variance_file(vp,args.repetitions)
    for h in (5,20):
        hp=OUT/f"variance_horizon_{h}.parquet"
        if hp.exists():
            report["variance_horizons"][str(h)]=variance_file(hp,args.repetitions,horizon=h,blocks=(20,40,60))
    # Multi-session targets overlap, so block lengths are at least the horizon.
    # Year breakdown is by forecast origin session; a window may straddle
    # validation years but never the final holdout.
    dst=OUT/("inference_quarterly.json" if args.exclude_additional else "inference_report.json")
    dst.write_text(json.dumps(report,indent=2,allow_nan=False,default=lambda x:int(x) if isinstance(x,np.integer) else x.item()),encoding="utf-8")
    print("Written",dst,flush=True)
if __name__=="__main__":main()
