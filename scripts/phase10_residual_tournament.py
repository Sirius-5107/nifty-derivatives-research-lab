"""Offline residual tournament on cached derived observations only."""
import sys
def guard(event,args):
    if (event.startswith("socket.") and event!="socket.gethostname") or event in ("subprocess.Popen","os.system"):raise OSError("Offline only")
if __name__=="__main__":sys.addaudithook(guard)
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/"src"))
import json
import pandas as pd
from nifty_derivatives.phase10_residual_tournament import run
def main():
    inp=ROOT/"outputs/phase6";out=ROOT/"outputs/phase10"
    raw=pd.read_parquet(inp/"residual_observations.parquet")
    g=pd.read_parquet(inp/"common_coverage.parquet",columns=["date"])
    grid=pd.DatetimeIndex(pd.to_datetime(g.date));grid=grid[grid.year>2021]
    if (grid.year>2024).any() or not grid.is_unique:raise ValueError("Invalid grid")
    if not raw.loc[pd.to_datetime(raw.date).dt.year>2021,"date"].isin(grid).all():raise ValueError("Grid mismatch")
    r=run(raw,grid);out.mkdir(exist_ok=True,parents=True)
    (out/"residual_tournament.json").write_text(json.dumps({"scope":"Private delayed t+1 to t+5/10 residual IV point diagnostic, not P&L; changing reference surface; repeated exploratory dates.","results":r},indent=2,allow_nan=False),encoding="utf-8")
    print("residual arms",len(r))
    for m in ("quadratic","ssvi"):
        for h in (5,10):
            s=[z for z in r if z["model"]==m and z["horizon"]==h]
            print(m,h,[(z["rule"],round(z["proxy"]["mean"],4),z["active_contracts"],z["proxy"]["n"]) for z in sorted(s,key=lambda z:z["proxy"]["mean"],reverse=True)[:5]])
    print("all-baseline simultaneous survivors",[(z["model"],z["horizon"],z["rule"]) for z in r if len(z.get("simultaneous_lower",{}))==3 and all(v is not None and v>0 for b in z["simultaneous_lower"].values() for v in b.values())])
if __name__=="__main__":main()
