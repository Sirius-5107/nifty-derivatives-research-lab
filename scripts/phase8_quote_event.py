"""Synthetic-only strategy falsification fixtures for E6 and E7."""
import sys
def _offline(event,args):
    if event in ('socket.__new__','socket.connect','socket.connect_ex',
                 'socket.getaddrinfo','socket.gethostbyname','socket.gethostbyname_ex'):
        raise RuntimeError("Synthetic-only runner: network prohibited")
if __name__=='__main__':sys.addaudithook(_offline)
from pathlib import Path
from datetime import datetime,timedelta,timezone
from dataclasses import replace,asdict
from math import sqrt,isfinite
import random,json
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from nifty_derivatives.quote_arbitrage import Quote,enumerate_candidates
from nifty_derivatives.event_variance import EventWindow,matched_event_screen


def quote_fixtures():
    origin=datetime(2021,1,5,9,30,tzinfo=timezone.utc)
    expiry=origin+timedelta(days=30)
    # Arbitrage-free prices under a finite synthetic risk-neutral distribution,
    # plus a valid positive bid/ask spread. No market observations.
    discount=.996
    quotes=[]
    for k in (90.,100.,110.):
        for kind in ('CE','PE'):
            val=discount*sum((max(s-k,0) if kind=='CE' else max(k-s,0))/4
                             for s in (85.,95.,105.,115.))
            quotes.append(Quote(f'{kind}{k:g}','ARTIFICIAL',expiry,origin,k,kind,
                                max(val-.04,0),val+.04,12,12,10))
    assumptions=dict(as_of=origin,discount_low=.995,discount_high=.997,
                     max_age_seconds=1.,execution_fee_per_leg_lot=.02,
                     max_settlement_cost_per_leg_lot=.02)
    # Weak mid-curve violation, genuine worst-side price violation, no available
    # bid depth, and stale quote. All deliberately injected, not discoveries.
    def rich(q,extra,**updates):
        if q.kind=='CE' and q.strike==100:
            return replace(q,bid=q.bid+extra,ask=q.ask+extra,**updates)
        return q
    samples={
        "coherent":quotes,
        "mid_only": [rich(q,.04) for q in quotes],
        "rich_center": [rich(q,2.0) for q in quotes],
        "no_depth": [rich(q,2.0,bid_lots=0) for q in quotes],
        "stale": [rich(q,2.0,observed_at=origin-timedelta(seconds=5)) for q in quotes]
    }
    output={}
    for name,sample in samples.items():
        candidate=enumerate_candidates(sample,**assumptions)
        valid=[(kind,report) for kind,report,error in candidate if report is not None]
        positive=[(kind,r) for kind,r in valid if r.candidate]
        top=sorted(positive,key=lambda x:x[1].minimum_present_value_net,reverse=True)[:5]
        def safe(kind,r):
            item=asdict(r);item["category"]=kind
            for k,v in tuple(item.items()):
                if isinstance(v,float) and not isfinite(v):item[k]=None
            return item
        # Counterfactual mid-price bound is deliberately NOT executable.
        middle=[replace(q,bid=(q.bid+q.ask)/2,ask=(q.bid+q.ask)/2) for q in sample]
        mid_assumptions=dict(assumptions,execution_fee_per_leg_lot=0.,max_settlement_cost_per_leg_lot=0.)
        mid_count=sum(r is not None and r.candidate for _,r,_ in enumerate_candidates(middle,**mid_assumptions))
        output[name]={"packages":len(candidate),"rejected_stale":sum(error is not None for _,_,error in candidate),
                      "mid_counterfactual_count":mid_count,
                      "positive_bound_count":len(positive),"top": [safe(kind,r) for kind,r in top]}
    return output


def event_fixture(extra_premium):
    rng=random.Random(716)
    start=datetime(2014,1,6,16,tzinfo=timezone.utc)
    windows=[]
    for i in range(300):
        t=start+timedelta(weeks=i)
        n=t+timedelta(days=7);f=t+timedelta(days=14)
        event=i%6==5
        near_iv=.19+0.02*rng.random()
        realized=max(.001,near_iv**2+rng.gauss(0,.003)+(.010 if event else 0))
        implied=near_iv**2+.004+(.010+extra_premium if event else 0)+rng.gauss(0,.002)
        far_iv=sqrt((near_iv**2+implied)/2)
        windows.append(EventWindow(origin=t,near=n,far=f,near_iv=near_iv,far_iv=far_iv,
                                   realized_variance=realized,
                                   event_at=n+timedelta(days=2) if event else None,
                                   known_at=t-timedelta(days=30) if event else None))
    return windows


def main():
    report={"scope":"synthetic illustrations only, no real contract quotes or events or strategy P&L",
            "quote_fixtures":quote_fixtures(),"event_fixtures":{}}
    for name,premium in (("no_extra_event_premium",0),("injected_event_premium",.025)):
        windows=event_fixture(premium)
        report["event_fixtures"][name]={"event":matched_event_screen(windows),
                                        "placebo":matched_event_screen(windows,placebo=True)}
    out=ROOT/'outputs/phase8';out.mkdir(parents=True,exist_ok=True)
    (out/'quote_event_synthetic.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    print("Quote fixture bounds:",[(k,v["positive_bound_count"]) for k,v in report["quote_fixtures"].items()])
    for name,v in report["event_fixtures"].items():
        print(name,v['event']['matched_count'],v['event']['means'], 'placebo:',v['placebo']['means'])


if __name__=='__main__':main()
