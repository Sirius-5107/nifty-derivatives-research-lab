"""Existing local cached features only, no market price or final-test access."""
import sys
def guard(event,args):
    if (event.startswith("socket.") and event!="socket.gethostname") or event in ("subprocess.Popen","os.system"):
        raise OSError("Offline only")
if __name__=="__main__":sys.addaudithook(guard)
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
import json
import pandas as pd
from nifty_derivatives.phase10_feature_tournament import features, run
def main():
    inp=ROOT/"outputs/phase6"
    s=pd.read_parquet(inp/"shape_observations.parquet")
    v=pd.read_parquet(inp/"variance_observations.parquet")
    x=features(s,v);r=run(x)
    out=ROOT/"outputs/phase10";out.mkdir(parents=True,exist_ok=True)
    (out/"feature_tournament.json").write_text(json.dumps({"scope":"Private cached feature proxies, reused exploratory 2022-24. No prices, trades, costs or capital. IV and variance units differ; no stacking P&L.","results":r},indent=2,allow_nan=False),encoding="utf-8")
    print("feature arms",len(r))
    for k in ("variance","atm","skew","term"):
        s=[z for z in r if z["family"]==k]
        print(k,"arms",len(s),"top",[(z["rule"],round(z["proxy"]["mean"],4),z["active"],z["paired"]) for z in sorted(s,key=lambda z:z["proxy"]["mean"],reverse=True)[:5]])
    survivors=[z for z in r if len(z.get("simultaneous_lower",{}))==3 and all(v is not None and v>0 for b in z["simultaneous_lower"].values() for v in b.values())]
    print("all-baseline simultaneous survivors",[(z["family"],z["rule"]) for z in survivors])
if __name__=="__main__":main()
