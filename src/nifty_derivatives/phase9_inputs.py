"""Strict normalization for authorized, independently sourced contract inputs."""
from collections import Counter
from datetime import date
import pandas as pd
import numpy as np
from .hedge_data import reviewed_permission,snapshots_from_frames,OPTION_FIELDS,FUTURE_FIELDS
from .verified_metadata import VerifiedCalendar,VerifiedContractMaster

OPTION_SOURCE_FIELDS=["date","source_id","listed_expiry","strike","option_type","close","eligible","discount"]
FUTURE_SOURCE_FIELDS=["date","source_id","listed_expiry","close","eligible"]

def normalize_source(frame,master,calendar,*,option):
    fields=OPTION_SOURCE_FIELDS if option else FUTURE_SOURCE_FIELDS
    if not set(fields)<=set(frame.columns):raise ValueError("Missing source fields")
    if not pd.api.types.is_bool_dtype(frame.eligible) or frame.eligible.isna().any():
        raise ValueError("Explicit source eligibility boolean required")
    x=frame.loc[:,fields].copy()
    for k in ("date","listed_expiry"):x[k]=pd.to_datetime(x[k],errors="raise").dt.date
    if x.date.isna().any() or x.listed_expiry.isna().any() or not x.date.map(lambda d:2022<=d.year<=2024).all():
        raise ValueError("Invalid/sealed source date")
    if x.duplicated(["date","source_id"]).any():raise ValueError("Duplicate source-ID/date market mark")
    days=set(calendar.sessions); records=[];diag=Counter()
    seen={}
    for r in x.itertuples(index=False):
        if r.date not in days:diag["outside_open_calendar"]+=1;continue
        if not isinstance(r.source_id,str) or not r.source_id.strip():diag["missing_source_id"]+=1;continue
        try:
            e=master.resolve("OPTIDX" if option else "FUTIDX",r.listed_expiry,
                             r.strike if option else None,r.option_type if option else None,r.date,r.source_id)
        except (ValueError,TypeError) as ex:
            diag["metadata_unresolved_or_conflicting"]+=1;continue
        seen.setdefault(e.source_id,set()).add(e.key.contract_id)
        if e.actual_expiry<=r.date:diag["expiry_or_past"]+=1;continue
        if not r.eligible or not np.isfinite(r.close) or r.close<=0:
            diag["ineligible_mark"]+=1;continue
        row=dict(date=r.date,actual_expiry=e.actual_expiry,close=float(r.close),eligible=True,
                 actual_expiry_verified=True,_source_id=e.source_id,_canonical_id=e.key.contract_id)
        if option:
            if not np.isfinite(r.discount) or r.discount<=0:diag["missing_discount"]+=1;continue
            row.update(strike=float(e.key.strike),option_type=e.key.option_type,discount=float(r.discount))
        records.append(row)
    # No implicit position migration when a source ID or canonical contract
    # changes. Remove all affected marks, rather than joining across amendment.
    by_key={}
    for r in records:by_key.setdefault(r["_canonical_id"],set()).add(r["_source_id"])
    ids_bad={k for k,v in seen.items() if len(v)>1}
    keys_bad={k for k,v in by_key.items() if len(v)>1}
    safe=[r for r in records if r["_source_id"] not in ids_bad and r["_canonical_id"] not in keys_bad]
    diag["unreconciled_identity_amendment"]=len(records)-len(safe)
    output=pd.DataFrame(safe,columns=(OPTION_FIELDS if option else FUTURE_FIELDS))
    # Keep empty tables typed correctly for downstream quality validation.
    output=output.astype({"eligible":bool,"actual_expiry_verified":bool,"close":float})
    if option:output=output.astype({"strike":float,"discount":float})
    diag["matched_eligible"]=len(output)
    return output,{"input_rows":len(x),"counts":dict(diag),"observed_dates":sorted({str(d) for d in x.date})}

def prepare_from_frames(calendar,master,options,futures):
    if not isinstance(calendar,VerifiedCalendar) or not isinstance(master,VerifiedContractMaster):
        raise ValueError("Explicit verified sources required")
    o,od=normalize_source(options,master,calendar,option=True)
    f,fd=normalize_source(futures,master,calendar,option=False)
    audit=calendar.reconcile([date.fromisoformat(d) for d in od["observed_dates"]],
                             [date.fromisoformat(d) for d in fd["observed_dates"]])
    snapshots,unresolved=snapshots_from_frames(calendar.sessions,o,f,master.lot_resolver)
    return calendar.sessions,snapshots,{"options":od,"futures":fd,"calendar":audit,
                                      "unresolved_after_join":unresolved,"snapshot_dates":len(snapshots)}

def load_authorized_source(calendar_path,master_path,option_path,future_path,review_path):
    # Source-use record is independently reviewed; never created by runner.
    # Gate BEFORE metadata or market price I/O.
    rec=reviewed_permission(review_path)
    if rec.get("offline_strategy_mark_research_permitted") is not True or not rec.get("signal_provenance_reference"):
        raise ValueError("Explicit reviewed research and signal source permission required")
    cal=VerifiedCalendar.from_csv(calendar_path)
    if cal.start != date(2022,1,1) or cal.end != date(2024,12,31):
        raise ValueError("Full 2022-24 reviewed calendar required for fixed historical screen")
    master=VerifiedContractMaster.from_csv(master_path)
    filters=[("date",">=",cal.start.isoformat()),("date","<=",cal.end.isoformat())]
    options=pd.read_parquet(option_path,columns=OPTION_SOURCE_FIELDS,filters=filters)
    futures=pd.read_parquet(future_path,columns=FUTURE_SOURCE_FIELDS,filters=filters)
    days,snapshots,report=prepare_from_frames(cal,master,options,futures)
    return days,snapshots,report,rec
