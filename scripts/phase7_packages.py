"""Run fixed strategy packages on synthetic fixtures, or separately verified inputs."""
import argparse,json,sys
from pathlib import Path
from datetime import date
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from phase5_synthetic import synthetic_calendar,COSTS
from nifty_derivatives.futures_ledger import Funding
from nifty_derivatives.strategy_study import run_study

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--verified',action='store_true')
    for k in ('calendar','options','futures','lots','review','signals'):p.add_argument('--'+k)
    p.add_argument('--capital',type=float,default=1000000)
    p.add_argument('--margin-fraction',type=float,default=.20)
    args=p.parse_args()
    if args.verified:
        from nifty_derivatives.hedge_data import load_verified_inputs,reviewed_permission
        if not all(getattr(args,k) for k in ('calendar','options','futures','lots','review','signals')):
            p.error('Explicit reviewed source, calendar, prices, lots and dated signals required')
        rec=reviewed_permission(args.review)
        if rec.get('offline_strategy_mark_research_permitted') is not True or not rec.get('signal_provenance_reference'):
            p.error('Separately reviewed strategy and signal provenance required')
        calendar,snapshots,unresolved,rec=load_verified_inputs(args.calendar,args.options,args.futures,args.lots,args.review)
        raw=json.loads(Path(args.signals).read_text(encoding='utf-8-sig'))
        signals={}
        for key,v in raw.items():
            d=date.fromisoformat(key)
            if d not in calendar or d.year>2024:raise ValueError('Signal date outside authorized calendar')
            if v.get('as_of')!=key:raise ValueError('Explicit origin timestamp required')
            if 'residual_contract' in v:
                e,k,side=v['residual_contract'];v['residual_contract']=(date.fromisoformat(e),float(k),side)
            signals[d]=v
        label='Verified EOD mark proxy; scenario costs, NOT executable fills'
        name='verified_package_study.json'
    else:
        calendar,snapshots=synthetic_calendar();signals={}
        for i,d in enumerate(calendar):
            c=snapshots[d].chains[1]
            signals[d]={'variance':.02 if i%2 else -.02,'skew':.01,'term':-.01,
                        'residual':.01,'residual_contract':(c.expiry,100.,'CE')}
        label='Artificial marks only; no market P&L'
        name='synthetic_package_study.json'
    report=run_study(calendar,snapshots,signals,cost_scenarios=COSTS,mark_proxy=label,
                     funding=Funding(future_margin_fraction=.15,model_short_option_margin=True,enforce_free_cash=True),
                     initial_cash=args.capital,short_margin_fraction=args.margin_fraction)
    out=ROOT/'outputs/phase7';out.mkdir(parents=True,exist_ok=True)
    (out/name).write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8')
    print(label, 'planned origins',report['planned_origins'],'rows',len(report['rows']),
          'success',sum(r['status']=='ok' for r in report['rows']))
if __name__=='__main__':main()
