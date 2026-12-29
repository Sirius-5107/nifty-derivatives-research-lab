"""Adapter for independently authorized and contract-verified local inputs.

This intentionally does NOT normalize the unverified Phase 0 candidate files.
Required columns encode actual expiry, an independent discount factor and
verified eligibility. User/source authorization must be independently reviewed.
"""
from pathlib import Path
from datetime import date
import json
import pandas as pd
import numpy as np
from .baseline import Mark
from .empirical import Chain
from .futures_ledger import FutureMark
from .hedge_pipeline import DailySnapshot
from .hedge_study import monthly_decisions
from .contract_metadata import ContractKey,LotResolver

OPTION_FIELDS=['date','actual_expiry','strike','option_type','close','eligible','discount','actual_expiry_verified']
FUTURE_FIELDS=['date','actual_expiry','close','eligible','actual_expiry_verified']


def reviewed_permission(path):
    """Check presence/structure of an externally reviewed authorization record.

    Not legal verification: a self-created JSON file cannot grant rights.
    Do not populate this record unless the source explicitly covers offline
    historical hedge research and the data have been independently reviewed.
    """
    p=Path(path)
    if not p.is_file():raise ValueError('Missing independently reviewed data-use record')
    record=json.loads(p.read_text(encoding='utf-8-sig'))
    for key in ('source','permission_reference','reviewed_by','review_date','calendar_reference','contract_reference'):
        if not isinstance(record.get(key),str) or not record[key].strip():raise ValueError('Missing '+key)
    date.fromisoformat(record['review_date'])
    if record.get('offline_historical_hedge_research_permitted') is not True:
        raise ValueError('Source-use permission not established for hedge research')
    return record


def calendar_load(path):
    x=pd.read_csv(path, usecols=['date']); days=tuple(pd.to_datetime(x.date,errors='raise').dt.date)
    if not days or any(d.year not in (2022,2023,2024) for d in days):raise ValueError('Only exploratory 2022–24 calendar permitted; final year sealed')
    monthly_decisions(days)
    return days


def _clean(x, option=True):
    x=x.copy()
    required=OPTION_FIELDS if option else FUTURE_FIELDS
    if not set(required)<=set(x.columns):raise ValueError('Verified input schema missing fields')
    for k in ('date','actual_expiry'):x[k]=pd.to_datetime(x[k],errors='raise').dt.date
    if x.date.isna().any() or x.actual_expiry.isna().any() or not x.date.map(lambda d:d.year in (2022,2023,2024)).all():
        raise ValueError('Invalid dates or reserved final-year records')
    keys=['date','actual_expiry']+(['strike','option_type'] if option else [])
    if x.duplicated(keys).any():raise ValueError('Duplicate independently resolved contract mark')
    for col in ('eligible','actual_expiry_verified'):
        if not pd.api.types.is_bool_dtype(x[col]) or x[col].isna().any():raise ValueError('Explicit boolean required: '+col)
    clean=x.eligible & x.actual_expiry_verified & x.actual_expiry.gt(x.date) & np.isfinite(x.close) & x.close.gt(0)
    if option:clean &= x.option_type.isin(['CE','PE']) & np.isfinite(x.strike) & x.strike.gt(0) & np.isfinite(x.discount) & x.discount.gt(0)
    return x.loc[clean]


def snapshots_from_frames(calendar, options, futures, resolver):
    """Construct planned-session input only; unresolved lot means absent metadata.

    Always preserve missing calendar slots; no substitute spot, no imputation.
    `options`/`futures` contain authorized independently verified marks only;
    eligibility must have been based on the row's own information date.
    """
    if not isinstance(resolver,LotResolver):raise ValueError('Dated lot resolver required')
    calendar=tuple(calendar); monthly_decisions(calendar)
    if any(d.year not in (2022,2023,2024) for d in calendar):raise ValueError('Final year sealed')
    o=_clean(options,True); f=_clean(futures,False)
    if not (set(o.date)|set(f.date))<=set(calendar):raise ValueError('Source date outside independent calendar')
    om={d:g for d,g in o.groupby('date')}; fm={d:g for d,g in f.groupby('date')}
    snapshots={}; unresolved={'option':0,'future':0}
    for i,d in enumerate(calendar):
        if d not in om or d not in fm:continue
        futures_by_id={}; emap={}; forward={}
        for r in fm[d].itertuples():
            expiry=r.actual_expiry; key=ContractKey('FUTIDX',expiry);forward[expiry]=float(r.close)
            try:lot=resolver.lot_size(key,d)
            except ValueError:unresolved['future']+=1;continue
            fid=key.contract_id; futures_by_id[fid]=FutureMark(float(r.close),lot,expiry);emap[expiry]=fid
        chains=[];lots={}
        for expiry,g in om[d].groupby('actual_expiry'):
            ds=g.discount.to_numpy(float)
            if not np.allclose(ds,ds[0],rtol=1e-12,atol=1e-12):raise ValueError('Conflicting discount factor within expiry')
            marks=tuple(Mark(float(r.strike),r.option_type,float(r.close)) for r in g.itertuples())
            chains.append(Chain(expiry,(expiry-d).days/365.,float(ds[0]),marks,forward.get(expiry)))
            for m in marks:
                try:lots[(expiry,m.strike,m.kind)]=resolver.lot_size(ContractKey('OPTIDX',expiry,m.strike,m.kind),d)
                except ValueError:unresolved['option']+=1
        snapshots[d]=DailySnapshot(d,i,tuple(chains),futures_by_id,lots,emap)
    return snapshots,unresolved


def load_verified_inputs(calendar_path, option_path, future_path, lot_path, review_path):
    record=reviewed_permission(review_path) # deliberately before any price IO
    calendar=calendar_load(calendar_path)
    # Filter by date at read time; no final-test option rows are loaded.
    dates=[d.isoformat() for d in calendar]
    # Normalized verified parquet uses ISO date string columns. This requirement
    # makes predicate pushdown explicit; conversion belongs to the source audit.
    opts=pd.read_parquet(option_path,columns=OPTION_FIELDS,filters=[('date','in',dates)])
    futs=pd.read_parquet(future_path,columns=FUTURE_FIELDS,filters=[('date','in',dates)])
    snapshots,unresolved=snapshots_from_frames(calendar,opts,futs,LotResolver.from_csv(lot_path))
    return calendar,snapshots,unresolved,record
