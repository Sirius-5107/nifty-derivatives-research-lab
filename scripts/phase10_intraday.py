"""Read only the checksum-pinned CC0 research archive; local exploratory outputs."""
import sys
def guard(event,args):
    if (event.startswith("socket.") and event!="socket.gethostname") or event in ("subprocess.Popen","os.system","os.startfile"):
        raise OSError("Offline research: network and external process disabled")
if __name__=="__main__":sys.addaudithook(guard)
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from nifty_derivatives.phase10_intraday import read_archive,build_origins,tournament
import json
def main():
    src=ROOT/"data/external/zenodo_10899828/Nifty spot and futures data.zip"
    x=read_archive(src);f,a=build_origins(x);r=tournament(f)
    out=ROOT/"outputs/phase10";out.mkdir(parents=True,exist_ok=True)
    payload={"scope":"Public CC0 2017-20 study archive; nearby F1 intraday mark proxies, no exact IDs or executable fills. No actual option P&L.",
             "development":"2017-18","exploratory_test":"2019-20","audit":a,"results":r}
    (out/"intraday_tournament.json").write_text(json.dumps(payload,indent=2,allow_nan=False),encoding="utf-8")
    print("minute rows",len(x),"observed days",len(a),"rule/time arms",len(r))
    print("top exploratory at 5 bps",[(z["time"],z["rule"],round(z["net"]["5"]["mean"],3),z["active"],z["paired"]) for z in sorted(r,key=lambda z:z["net"]["5"]["mean"],reverse=True)[:15]])
    for c in ("0","2","5","10","20"):
        print("positive at",c,"bps",sum(z["net"][c]["mean"]>0 for z in r))
    survivors=[z for z in r if all(v is not None and v>0 for b in z.get("simultaneous_lower_5bp",{}).values() for v in b.values()) and len(z.get("simultaneous_lower_5bp",{}))==3]
    print("all-baseline simultaneous survivors",[(z["time"],z["rule"]) for z in survivors])
if __name__=="__main__":main()
