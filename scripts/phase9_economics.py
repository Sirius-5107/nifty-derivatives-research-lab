"""Phase9A smoke test and authorized-only historical evaluation entry point."""
import sys
def _guard(event,args):
    if event in ("socket.__new__","socket.connect","socket.connect_ex","socket.getaddrinfo",
                 "socket.gethostbyname","socket.gethostbyname_ex","os.system","subprocess.Popen"):
        # Windows platform discovery handles OSError; no child execution.
        raise OSError("Phase 9 offline: network and external processes disabled")
if __name__=="__main__":sys.addaudithook(_guard)
import argparse,json
from datetime import date,timedelta
from pathlib import Path
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/"src"))
from nifty_derivatives.black import black76
from nifty_derivatives.verified_metadata import (ContractEvidence,CalendarEvidence,VerifiedCalendar,VerifiedContractMaster)
from nifty_derivatives.phase9_inputs import prepare_from_frames,load_authorized_source
from nifty_derivatives.strategy_signals import generate_origin_signals
from nifty_derivatives.economic_study import run_economic_study

def synthetic_inputs():
    """Artificial weekdays only, no claim these are actual NSE sessions.
    Chosen to span the Oct 2024 charge boundary; no future market data."""
    start=date(2024,9,2);end=date(2024,10,25)
    all_days=[start+timedelta(days=i) for i in range((end-start).days+1)]
    cal=VerifiedCalendar(CalendarEvidence(d,d.weekday()<5,"artificial calendar") for d in all_days)
    expiries=(date(2024,9,26),date(2024,10,31),date(2024,11,28),date(2024,12,26),date(2025,1,30))
    ks=np.arange(16000.,24001.,200.)
    meta=[];o=[];f=[];rng=np.random.default_rng(9001)
    for e in expiries:
        last=min(end,e)
        fid="SYN-F-"+str(e)
        meta.append(ContractEvidence(fid,"FUTIDX",e,e,None,None,start,last,25,".05","dated_contract_master",start,"artificial fixture"))
        for k in ks:
            for kind in ("CE","PE"):
                sid=f"SYN-O-{e}-{k:g}-{kind}"
                meta.append(ContractEvidence(sid,"OPTIDX",e,e,k,kind,start,last,25,".05","dated_contract_master",start,"artificial fixture"))
    for j,d in enumerate(cal.sessions):
        spot=20000*np.exp(.012*np.sin(j/6)+rng.normal(0,.002))
        for e in expiries:
            t=(e-d).days/365
            if t<=0:continue
            F=spot*np.exp(.02*t);D=np.exp(-.05*t)
            f.append(dict(date=d,source_id="SYN-F-"+str(e),listed_expiry=e,close=F,eligible=True))
            k=np.log(ks/F)
            iv=np.maximum(.10,.22+.03*t+(.18+.12*np.sin(j/4))*t - (.35+.12*np.sin(j/6))*k+.5*k*k)
            for side in ("CE","PE"):
                for K,p in zip(ks,black76(F,ks,t,iv,D,side)):
                    o.append(dict(date=d,source_id=f"SYN-O-{e}-{K:g}-{side}",listed_expiry=e,strike=K,option_type=side,close=float(p),eligible=True,discount=D))
    return prepare_from_frames(cal,VerifiedContractMaster(meta),pd.DataFrame(o),pd.DataFrame(f))

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--verified",action="store_true",help="Explicit reviewed, authorized source only; never use unverified candidate prices")
    for k in ("calendar","master","options","futures","review"):p.add_argument("--"+k)
    args=p.parse_args()
    if args.verified:
        if not all(getattr(args,k) for k in ("calendar","master","options","futures","review")):p.error("All reviewed inputs required")
        cal,snaps,data_audit,_=load_authorized_source(args.calendar,args.master,args.options,args.futures,args.review)
        signals,signal_audit=generate_origin_signals(cal,snaps)
        scope="Authorized EOD mark sensitivity only; not executable returns"
        filename="authorized_eod_study.json"
    else:
        cal,snaps,data_audit=synthetic_inputs()
        # Reduced warm-up for short integration fixture only; real default
        # remains 26 valid prior weekly observations over 52 calendar weeks.
        signals,signal_audit=generate_origin_signals(cal,snaps,min_history=2)
        scope="Artificial fixture only; no historical market trade or P&L"
        filename="synthetic_economic_pipeline.json"
    report=run_economic_study(cal,snaps,signals,mark_proxy=scope)
    report.update(data_audit=data_audit,signal_audit=signal_audit)
    out=ROOT/"outputs/phase9";out.mkdir(parents=True,exist_ok=True)
    (out/filename).write_text(json.dumps(report,indent=2,allow_nan=False),encoding="utf-8")
    print(scope,"sessions",len(cal),"origins",len(signals),"scenarios",len(report["scenarios"]))
    for z,s in report["studies"].items():
        print(z,"scheduled",s["scheduled_origins"],"successful ledger rows",sum(r["status"]=="ok" for r in s["rows"]))
if __name__=="__main__":main()
