"""Synthetic end-to-end daily hedge research smoke test (no market data reads)."""
import json,sys
from datetime import date,timedelta
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from nifty_derivatives.baseline import Mark
from nifty_derivatives.black import black76
from nifty_derivatives.empirical import Chain
from nifty_derivatives.futures_ledger import FutureMark,LedgerCosts
from nifty_derivatives.hedge_pipeline import DailySnapshot,run_calendar

MODELS=('black_observed','atm','quadratic','quadratic:sticky_strike','ssvi','essvi','essvi:sticky_strike')
COSTS={'zero':LedgerCosts(),
       'illustrative':LedgerCosts(option_fee_bps=5,option_slippage_bps=10,futures_fee_bps=.5,futures_slippage_bps=.5),
       'stress_3x':LedgerCosts(option_fee_bps=15,option_slippage_bps=30,futures_fee_bps=1.5,futures_slippage_bps=1.5)}

def synthetic_calendar():
    # Artificial independent paths, each of seven dated observed sessions.
    # Not actual exchange calendar; prices and unit size entirely invented.
    paths=((100,101,104,102,105,107,106),(100,99,95,96,92,91,94),
           (100,103,99,105,97,101,98),(100,99.8,100.1,100.2,100.,100.1,100.4))
    levels=(.20,.27,.32,.16)
    calendar=[]; snapshots={}
    for month,(path,vol) in enumerate(zip(paths,levels),1):
        start=date(2020,month,3)
        expiries=tuple(start+timedelta(days=d) for d in (18,32,58))
        for j,F0 in enumerate(path):
            day=start+timedelta(days=j);chains=[];futures={};emap={};lots={}
            for expiry in expiries:
                T=(expiry-day).days/365.;D=np.exp(-.03*T);F=F0*np.exp(.01*T)
                # Illustrative smile, negative skew, changing level: not a claim
                # of arbitrage-free synthetic truth or options price behavior.
                strikes=np.arange(84.,117.,2.)
                k=np.log(strikes/F);iv=np.maximum(.08,vol*(1+.10*np.sin(j))-.35*k+.65*k*k+.05*T)
                marks=tuple(Mark(float(K),side,float(black76(F,K,T,v,D,side))) for K,v in zip(strikes,iv) for side in ('CE','PE'))
                c=Chain(expiry,T,float(D),marks,float(F));chains.append(c)
                fid=f'SYN-{expiry.isoformat()}';futures[fid]=FutureMark(float(F),5,expiry);emap[expiry]=fid
                for m in marks:lots[(expiry,m.strike,m.kind)]=5
            i=len(calendar);calendar.append(day)
            snapshots[day]=DailySnapshot(day,i,tuple(chains),futures,lots,emap)
    return calendar,snapshots

def main():
    calendar,snapshots=synthetic_calendar()
    report=run_calendar(calendar,snapshots,models=MODELS,mark_proxy='artificial scenario marks; not real fills',cost_scenarios=COSTS)
    report['scope']='Synthetic smoke test only. No market-data P&L or empirical performance.'
    report['costs']={k:v.__dict__ for k,v in COSTS.items()}
    out=ROOT/'outputs/phase5';out.mkdir(parents=True,exist_ok=True)
    (out/'synthetic_hedge_study.json').write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8')
    print('Synthetic scheduled windows:',len(report['attempts']))
    print('Cohort/path statuses:',[(x['status'],x.get('episodes',0)) for x in report['attempts']])
    print('Ledger model/cost/scale/side outcomes:',len(report['rows']))
    print('Successful outcomes:',sum(r['status']=='ok' for r in report['rows']))
    for key,data in report['summary'].items():
        if key=='CE/-10/illustrative':
            print('Illustrative short CE fixture (not evidence of edge):')
            for m,v in data['models'].items():print(m,v['own'])
if __name__=='__main__':main()
