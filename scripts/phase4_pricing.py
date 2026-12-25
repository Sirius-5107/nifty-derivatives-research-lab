"""PRIVATE exploratory actual EOD mark research. No new downloads, no trades.
Final 2025 option file never loaded. Keep outputs under ignored outputs/phase4.
"""
import argparse,json,sys,time
from pathlib import Path
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/"src"))
from nifty_derivatives.market_data import (option_year,source_rates,source_futures,external_forward,
                                            quarterly_dates,candidate_chains,inventory,DEVELOPMENT,VALIDATION)
from nifty_derivatives.empirical import Chain,prep,fit_snapshot,evaluate,MODELS
from nifty_derivatives.baseline import Mark
OUT=ROOT/"outputs/phase4"

def raw_chains(frame,date,rates,futures):
    chains=[]
    for days,expiry,D,g in candidate_chains(frame,date,rates):
        marks=tuple(Mark(float(k),kind,float(p)) for k,kind,p in zip(g.strike,g.option_type,g.close))
        chains.append(Chain(expiry,days/365,D,marks,external_forward(futures,date,expiry)))
    return chains

def prepare(chains,mode):
    ok=[];fail=[]
    for c in chains:
        try:ok.append(prep(c,mode))
        except ValueError as e:fail.append({"expiry":str(c.expiry),"marks":len(c.marks),"why":str(e)})
    return ok,fail

def known_sessions(frame,futures,extra=()):
    """Lower-bound calendar union: never bridge a known missing session."""
    return pd.DatetimeIndex(sorted(set(pd.to_datetime(frame.date.unique()))
                                   |set(futures.index.get_level_values("date"))
                                   |set(pd.to_datetime(list(extra)))))


def previous_known_session(calendar,date):
    i=calendar.get_indexer([date])[0]
    return calendar[i-1] if i>0 else None


def experiment(frame,date,rates,futures,mode,calendar=None):
    raw=raw_chains(frame,date,rates,futures);rejected=[];fitdate=date;targetdate=date
    if mode=="strike":
        train,rejected=prepare(raw,"strike");target=train
    elif mode=="expiry":
        possible=[x for x in raw[1:-1] if x.independent_forward is not None]
        if not possible:return {"status":"no independently anchored interior expiry","date":str(date),"mode":mode},[]
        held=min(possible,key=lambda x:abs(x.T-55/365))
        train,rejected=prepare([c for c in raw if c is not held],"all");target,f=prepare([held],"target");rejected+=f
    else:
        # Require both sources on the preceding session of the known union.
        # Unknown sessions absent from all sources remain a limitation.
        if calendar is None: calendar=known_sessions(frame,futures)
        fitdate=previous_known_session(calendar,date)
        odays=set(pd.to_datetime(frame.date.unique()))
        fdays=set(futures.index.get_level_values("date"))
        if fitdate is None or fitdate not in odays or fitdate not in fdays or date not in fdays:
            return {"status":"no adjacent corroborated known session","date":str(date),"mode":mode},[]
        train,rejected=prepare(raw_chains(frame,fitdate,rates,futures),"all")
        target,failed=prepare([c for c in raw if c.independent_forward is not None],"target");rejected+=failed
    if len(train)<2 or not sum(len(s.target) for s in target):
        return {"status":"insufficient eligible slices or targets","date":str(date),"mode":mode,"rejects":rejected,"train_slices":len(train)},[]
    fits,status,timing=fit_snapshot(train)
    predictions=evaluate(fits,target)
    for p in predictions:p.update({"date":str(date.date()),"fit_date":str(fitdate.date()),"mode":mode,"period":"development" if date.year in DEVELOPMENT else "validation"})
    return {"status":"completed","date":str(date.date()),"fit_date":str(fitdate.date()),"mode":mode,"rejected_chains":rejected,"training_slices":len(train),"target_slices":len(target),"targets":len(predictions),"fit_status":status,"timing":timing},predictions

def summary(rows):
    if not rows:return {}
    df=pd.DataFrame(rows)
    def metrics(d):
        y=d.observed.to_numpy(float);out={"targets":len(d),"dates":int(d.date.nunique())}
        common=d[list(MODELS)].notna().all(axis=1)
        out["all_model_common_n"]=int(common.sum())
        for m in MODELS:
            available=d[m].notna(); p=d.loc[available,m].astype(float)-d.loc[available,"observed"]
            commonerr=(d.loc[common,m].astype(float)-d.loc[common,"observed"])
            pair=available & d.atm.notna()
            a=(d.loc[pair,m].astype(float)-d.loc[pair,"observed"]).abs();b=(d.loc[pair,"atm"].astype(float)-d.loc[pair,"observed"]).abs()
            daily=(a-b).groupby(d.loc[pair,"date"]).mean()
            out[m]={"n":int(available.sum()),"coverage":float(available.mean()),"mae":float(p.abs().mean()) if len(p) else None,
                    "rmse":float(np.sqrt(np.mean(p*p))) if len(p) else None,
                    "common_mae":float(commonerr.abs().mean()) if len(commonerr) else None,
                    "paired_atm_n":len(a),"paired_atm_mae":float(b.mean()) if len(a) else None,
                    "paired_model_mae":float(a.mean()) if len(a) else None,"mean_daily_paired_mae_delta":float(daily.mean()) if len(daily) else None}
        return out
    return {f"{mode}/{period}":{"all":metrics(g),"OTM":metrics(g.loc[g.OTM]) if g.OTM.any() else {}}
            for (mode,period),g in df.groupby(["mode","period"])}

def main():
    parser=argparse.ArgumentParser();parser.add_argument("--mode",choices=["strike","expiry","temporal"],default="strike")
    parser.add_argument("--first",type=int,default=2014);parser.add_argument("--last",type=int,default=2024)
    parser.add_argument("--schedule",choices=["quarterly","additional"],default="quarterly")
    args=parser.parse_args()
    if args.first<2014 or args.last>2024 or args.first>args.last:raise ValueError("Exploratory years 2014--2024 only")
    OUT.mkdir(parents=True,exist_ok=True);rates=source_rates(ROOT);fut=source_futures(ROOT)
    rates=rates.loc[rates.index.year<=2024];fut=fut.loc[fut.index.get_level_values("date").year<=2024]
    reports=[];rows=[];start=time.perf_counter(); prefix=args.mode if args.schedule=="quarterly" else args.mode+"_additional"
    # Known gaps from the Phase 0 audit and spot-calendar cross-check.
    spot=pd.read_parquet(ROOT/"data/raw/phase0/yahoo_nsei_2014_2025.parquet",columns=[])
    gaps=json.loads((ROOT/"outputs/phase0_calendar.json").read_text(encoding="utf-8"))["unresolved_option_dates"]
    extra=list(pd.to_datetime(gaps))+list(pd.to_datetime(spot.index))
    extra=[d for d in extra if d.year<=2024]
    for year in range(args.first,args.last+1):
        frame=option_year(ROOT,year)
        dates=quarterly_dates(frame)
        if args.schedule=="additional":
            if year<2022:raise ValueError("Additional calendar sample restricted to validation years")
            dates=[g.date.min() for _,g in frame.loc[~frame.date.dt.month.isin([2,5,8,11])].groupby(frame.date.dt.month)]
        if args.mode=="temporal" and year>2014:
            # At a January boundary, include only observed prior-year history.
            prior=option_year(ROOT,year-1)
            frame=pd.concat([prior.loc[prior.date.eq(prior.date.max())],frame],ignore_index=True)
        calendar=known_sessions(frame,fut,extra)
        for date in dates:
            t=time.perf_counter();report,pred=experiment(frame,date,rates,fut,args.mode,calendar)
            reports.append(report);rows.extend(pred)
            print(f"{year} {date.date()} {args.mode}: {report['status']} targets={len(pred)} seconds={time.perf_counter()-t:.1f}",flush=True)
        # Checkpoint every year, local-only. Nullable predictions explicitly preserved.
        (OUT/f"{prefix}_fits.json").write_text(json.dumps(reports,indent=2,allow_nan=False),encoding="utf-8")
        if rows:pd.DataFrame(rows).to_parquet(OUT/f"{prefix}_predictions.parquet",index=False)
        (OUT/f"{prefix}_summary.json").write_text(json.dumps({"status":"private exploratory statistical analysis, rights unconfirmed, no fills","seconds":time.perf_counter()-start,"schedule":args.schedule,"attempted_dates":len(reports),"metrics":summary(rows)},indent=2,allow_nan=False),encoding="utf-8")
    print("Finished",len(reports),"dates",len(rows),"targets",flush=True)

if __name__=="__main__":main()
