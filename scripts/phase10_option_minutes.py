"""Option marks from only the two checksum-pinned public research archives.
Run with python -I -S scripts/phase10_option_minutes.py; no site packages.
"""
import sys
import os
from pathlib import Path
import runpy
import json

ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/"data/external/zenodo_10899828"
OUT=ROOT/"outputs/phase10"
INPUTS={str((SRC/"Nifty Options Data.zip").resolve()).lower(),str((SRC/"Nifty spot and futures data.zip").resolve()).lower()}
OUTPUT=str((OUT/"option_minute_tournament.json").resolve()).lower()
MODULE=str((ROOT/"src/nifty_derivatives/phase10_option_minutes.py").resolve()).lower()
# Block network/process calls and constrain workspace I/O to exactly the two
# public archives, the standard-library-only module, and one report.
def guard(event,args):
    if event.startswith(("socket.","subprocess.")) or event in ("os.system","os.startfile","os.exec","os.spawn","ctypes.dlopen"):
        raise OSError("Offline-only archive study")
    if event=="open" and args and isinstance(args[0],(str,bytes,os.PathLike)):
        path=os.path.abspath(os.fsdecode(args[0])).lower()
        root=str(ROOT).lower()
        if path.startswith(root+os.sep) and path not in INPUTS|{OUTPUT,MODULE}:
            raise OSError("Unrelated workspace file denied")
        mode=args[1] if len(args)>1 else None
        if isinstance(mode,str) and any(c in mode for c in "wax+") and path != OUTPUT:
            raise OSError("Write restricted to report")
if __name__=="__main__":
    if not sys.flags.isolated or not sys.flags.no_site:
        raise SystemExit("Use python -I -S for the public archive runner")
    OUT.mkdir(parents=True,exist_ok=True)
    sys.dont_write_bytecode=True
    sys.addaudithook(guard)
    m=runpy.run_path(MODULE)
    groups=m["read_under"](SRC/"Nifty spot and futures data.zip")
    origins=m["schedule"](groups)
    print("scheduled origins",len(origins),flush=True)
    marks,audit,expiries=m["source_marks"](SRC/"Nifty Options Data.zip",origins,lambda month,n:print("read option month",month,"matched marks",n,flush=True))
    print("source audit",audit["requested_keys"],audit["matched"],"mixed",audit["mixed_expiry_months"],flush=True)
    eps=list(m["episodes"](origins,marks,expiries));result,inference=m["tournament"](eps,{d for d,_ in groups})
    report=dict(scope="Public CC0 2017-20 trade-bar marks; bps of underlying (not account return), modeled charges, no quotes, real margin or integer hedge.",
        data_audit=audit,scheduled=len(origins),package_episodes=len(eps),inference=inference,results=result)
    Path(OUTPUT).write_text(json.dumps(report,indent=2,allow_nan=False),encoding="utf-8")
    good=[z for z in result if z["paired"]>=30 and z["active"]>=20 and z["rule"]!="cash"]
    print("option arms",len(result),">=30 paired and >=20 active",len(good),flush=True)
    print("positive base",sum(z["net"]["base"]["mean"]>0 for z in good),"positive stress",sum(z["net"]["stress"]["mean"]>0 for z in good),flush=True)
    print("top base",[(z["mode"],z["family"],z["hedged"],z["rule"],round(z["net"]["base"]["mean"],3),z["active"],z["paired"]) for z in sorted(good,key=lambda z:z["net"]["base"]["mean"],reverse=True)[:15]],flush=True)
    surviving=[z for z in good if all(x is not None and x>0 for v in z.get("simultaneous_lower_base",{}).values() for x in v.values()) and len(z.get("simultaneous_lower_base",{}))==3]
    print("all required adjusted comparisons positive",[(z["mode"],z["family"],z["rule"],z["hedged"]) for z in surviving],flush=True)
