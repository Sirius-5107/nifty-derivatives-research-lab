"""Authorized local market runner. Does not use unverified Phase 0 price files."""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from nifty_derivatives.hedge_data import load_verified_inputs
from nifty_derivatives.hedge_pipeline import run_calendar
from phase5_synthetic import COSTS


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('calendar','options','futures','lots','review'):
        p.add_argument('--'+key,required=True,type=Path)
    a=p.parse_args()
    calendar,snapshots,unresolved,_=load_verified_inputs(a.calendar,a.options,a.futures,a.lots,a.review)
    models=('black_observed','atm','quadratic','quadratic:sticky_strike','ssvi','essvi','essvi:sticky_strike','heston','bates')
    result=run_calendar(calendar,snapshots,models=models,mark_proxy='authorized historical daily close mark proxy, not executable fills',cost_scenarios=COSTS)
    result['scope']='Exploratory daily mark hedge research only; not executable profitability; cost scenarios not historical charges.'
    result['unresolved_lot_mark_counts']=unresolved;result['cost_scenarios']={k:v.__dict__ for k,v in COSTS.items()}
    path=ROOT/'outputs/phase5';path.mkdir(parents=True,exist_ok=True)
    (path/'private_historical_hedges.json').write_text(json.dumps(result,indent=2,allow_nan=False),encoding='utf-8')
    print('Completed local mark-ledger research, subject to reviewed source permission; no executable-return claim.')
if __name__=='__main__':main()
