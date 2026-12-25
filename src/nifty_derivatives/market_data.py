"""Local daily source adapters. No fetching, price imputation, or fills."""
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

OPTION_COLUMNS = ["date","expiry","strike","option_type","close","preliminary_eligible"]
FUTURE_COLUMNS = ["date","expiry","actual_expiry","close","lot_size","non_expiry_mark_eligible"]
TENORS = (91,182,364)
DTE_BANDS = ((7,14),(15,30),(31,60),(61,90),(91,180))
# Exploratory design fixed before first fit, final year deliberately unopened.
DEVELOPMENT = range(2014,2022)
VALIDATION = range(2022,2025)
FINAL_YEAR = 2025

def inventory(root):
    root=Path(root)
    opt=sorted((root/"data/processed/options").glob("NIFTY_options_*.parquet"))
    fut=root/"data/processed/futures/nifty_futures_daily.parquet"
    report={}
    for p in [*opt,fut]:
        pf=pq.ParquetFile(p)
        required=FUTURE_COLUMNS if p==fut else OPTION_COLUMNS
        missing=sorted(set(required)-set(pf.schema_arrow.names))
        report[str(p.relative_to(root))]={"rows":pf.metadata.num_rows,"missing_fields":missing}
    return report

def option_year(root, year):
    if year not in DEVELOPMENT and year not in VALIDATION:
        raise ValueError("Final year sealed for this exploratory runner")
    p=Path(root)/f"data/processed/options/NIFTY_options_{year}.parquet"
    x=pd.read_parquet(p,columns=OPTION_COLUMNS)
    for c in ("date","expiry"): x[c]=pd.to_datetime(x[c],errors="raise").dt.normalize()
    keys=["date","expiry","strike","option_type"]
    if x[keys].isna().any(axis=None) or x.duplicated(keys).any() or not x.date.dt.year.eq(year).all():
        raise ValueError("Invalid option keys or source year")
    return x

def source_rates(root):
    x=pd.read_csv(Path(root)/"data/processed/rates/tbill_daily.csv")
    for c in ("date","available_date"): x[c]=pd.to_datetime(x[c],errors="coerce").dt.normalize()
    if x.duplicated(["date","tenor_days"]).any(): raise ValueError("Duplicate date/tenor")
    good=np.isfinite(x.zero_rate_cc)&x.available_date.notna()&x.available_date.le(x.date)&x.age_days.between(0,28)
    return x.loc[good].pivot(index="date",columns="tenor_days",values="zero_rate_cc")

def discount(rates, date, days):
    if not 0<days<=364 or date not in rates.index: return None
    r=rates.loc[date].reindex(TENORS).to_numpy(float)
    if days<=91:
        val=-r[0]*days/365
    elif days in TENORS: val=-r[TENORS.index(days)]*days/365
    else:
        i=np.searchsorted(TENORS,days)
        if not np.isfinite(r[i-1:i+1]).all(): return None
        val=np.interp(days,TENORS[i-1:i+1],-r[i-1:i+1]*np.array(TENORS[i-1:i+1])/365)
    return float(np.exp(val)) if np.isfinite(val) else None

def source_futures(root):
    x=pd.read_parquet(Path(root)/"data/processed/futures/nifty_futures_daily.parquet",columns=FUTURE_COLUMNS)
    for c in ("date","expiry","actual_expiry"): x[c]=pd.to_datetime(x[c],errors="coerce").dt.normalize()
    x["expiry"]=x.actual_expiry.fillna(x.expiry)
    if x.duplicated(["date","expiry"]).any(): raise ValueError("Duplicate future date-expiry")
    good=x.non_expiry_mark_eligible&x.expiry.gt(x.date)&np.isfinite(x.close)&x.close.gt(0)
    return x.loc[good].set_index(["date","expiry"]).sort_index()

def external_forward(futures,date,expiry):
    try: return float(futures.loc[(date,expiry),"close"])
    except KeyError: return None

def eligible(frame):
    return frame.loc[frame.preliminary_eligible & frame.strike.gt(0) & np.isfinite(frame.strike)
                     & frame.close.gt(0)&np.isfinite(frame.close)&frame.option_type.isin(["CE","PE"])]

def quarterly_dates(frame):
    """First observed session of Feb/May/Aug/Nov, selected without price values."""
    dates=pd.DatetimeIndex(sorted(frame.date.unique()))
    return [d[0] for month in (2,5,8,11) if len(d:=dates[dates.month==month])]

def candidate_chains(frame,date,rates):
    """Choose up to five DTE buckets using coverage, not fit or outcome."""
    x=eligible(frame.loc[frame.date.eq(date)])
    candidates=[]
    for expiry,g in x.groupby("expiry"):
        days=(expiry-date).days;D=discount(rates,date,days)
        if D is None: continue
        pairs=g.groupby("strike").option_type.nunique().eq(2).sum()
        if pairs>=5 and g.strike.nunique()>=12:
            candidates.append((days,expiry,D,g))
    result=[]
    for lo,hi in DTE_BANDS:
        choices=[v for v in candidates if lo<=v[0]<=hi]
        if choices: result.append(min(choices,key=lambda v:(abs(v[0]-(lo+hi)/2),v[0])))
    return result
