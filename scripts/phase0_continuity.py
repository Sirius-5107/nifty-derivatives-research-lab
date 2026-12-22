"""Opportunity-count diagnostic: actual consecutive date coverage, not trades.

Known-session union is a lower bound on the exchange calendar. A run requires
eligible option closes, bounded rate proxy and an exact-expiry live futures
mark on each observed session; no data filling or profit calculation.
"""
from pathlib import Path
import json

import pandas as pd

from phase0_join_coverage import add_rates, add_futures

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
CONTRACT = ["expiry", "strike", "option_type"]


def runs(frame):
    frame = frame.sort_values(CONTRACT+["session_number"]).copy()
    if frame.duplicated(CONTRACT+["session_number"]).any():
        raise ValueError("Duplicate contract/session")
    same_contract = frame[CONTRACT].eq(frame[CONTRACT].shift()).all(axis=1)
    new_run = ~same_contract | frame.session_number.diff().ne(1)
    return frame.assign(run_id=new_run.cumsum()).groupby("run_id").agg(
        length=("session_number", "size"), first_date=("date", "min"), expiry=("expiry", "first"))


def main():
    pieces = []
    dates = set()
    for path in sorted((ROOT/"data/processed/options").glob("NIFTY_options_*.parquet")):
        df = pd.read_parquet(path, columns=["date","expiry","strike","option_type","preliminary_eligible"])
        for col in ["date","expiry"]:
            df[col] = pd.to_datetime(df[col]).dt.normalize()
        dates.update(df.date.unique())
        pieces.append(df.loc[df.preliminary_eligible & df.date.ge("2020-04-13")].drop(columns="preliminary_eligible"))
    cal = json.loads((OUT/"phase0_calendar.json").read_text())
    dates.update(pd.to_datetime(cal["unresolved_option_dates"]))
    session_map = {date:i for i,date in enumerate(sorted(dates))}
    rows = pd.concat(pieces,ignore_index=True)
    chain = rows[["date","expiry"]].drop_duplicates().copy()
    chain["dte"] = (chain.expiry-chain.date).dt.days
    add_rates(chain)
    add_futures(chain)
    rows=rows.merge(chain.loc[chain.rate_proxy_available & chain.exact_expiry_future,["date","expiry"]],on=["date","expiry"],how="inner",validate="many_to_one")
    rows["session_number"]=rows.date.map(session_map)
    r=runs(rows)
    def counts(group):
        return {"runs":len(group), "observations":int(group.length.sum()),
                "possible_start_observations_by_horizon_sessions":{str(h):int((group.length-h).clip(lower=0).sum()) for h in (1,5,10,20)},
                "distinct_expiries":int(group.expiry.nunique())}
    report={"definition":"consecutive candidate option marks + rate + exact-expiry non-expiry futures marks on every currently known session; a horizon h requires h+1 marks; no gap filling; no exercise-day payoff or lot validation", "known_calendar_dates":len(dates), "overall":counts(r),
            "run_start_year":{str(y):counts(g) for y,g in r.groupby(r.first_date.dt.year)},
            "limitations":"Overlapping potential starts, not independent episodes or trades; known calendar is incomplete; original expiry labels and daily marks not executable"}
    (OUT/"phase0_continuity.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()
