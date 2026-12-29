"""Synthetic stress and stack experiments: actual NIFTY P&L is not computed."""
import sys
def guard(event,args):
    if event in ("socket.__new__","socket.connect","socket.connect_ex","socket.getaddrinfo","socket.gethostbyname","socket.gethostbyname_ex"):
        raise RuntimeError("Offline synthetic study")
if __name__=="__main__":sys.addaudithook(guard)
from datetime import date,timedelta
from pathlib import Path
import json
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/"src"))
from nifty_derivatives.baseline import Mark
from nifty_derivatives.black import black76
from nifty_derivatives.empirical import Chain
from nifty_derivatives.hedge_pipeline import DailySnapshot
from nifty_derivatives.futures_ledger import FutureMark,Funding
from nifty_derivatives.strategy_packages import select_package,fixed_direction,build_episode
from nifty_derivatives.portfolio_ledger import portfolio_episode
from nifty_derivatives.portfolio_stack import stack_comparison
from phase5_synthetic import COSTS

FAMILIES=("variance","residual","skew","term")
WORLDS={
    "positive_carry_mean_reversion":(.14,.23,.55,.55,0.),
    "fair_carry_persistent_shapes":(.22,.22,1.,1.,0.),
    "crash_and_slow_reversion":(.22,.23,.95,.95,.12),
}
CAPITAL=5000.
FUNDING=Funding(future_margin_fraction=.15,model_short_option_margin=True,enforce_free_cash=True)

def fixture(rng,w,index):
    """Independent artificial six-session blocks: shape and residual process
    intentionally modeled, not recurrent market observations or calibrated data.
    Signal uses origin state plus fixed naive expectation, not realized future."""
    realized,atm,shape_phi,residual_phi,jump_prob=w
    start=date(2030,1,7)+timedelta(days=index*14)
    days=[start+timedelta(days=j if j<5 else 7) for j in range(6)]
    exp=(start+timedelta(days=32),start+timedelta(days=62))
    f0=100.
    slope=rng.normal(-.35,.25)
    term=rng.normal(.025,.035)
    anomaly=rng.normal(0,.015)
    origin=(slope,term,anomaly)
    paths=[];k=np.arange(84.,117.,2.)
    for j,day in enumerate(days):
        if j:
            shock=rng.normal(0,realized/np.sqrt(252))
            if rng.random()<jump_prob/5:shock-=.085
            f0*=np.exp(shock)
            slope=-.35+shape_phi*(slope+.35)+rng.normal(0,.04)
            term=.025+shape_phi*(term-.025)+rng.normal(0,.006)
            anomaly=residual_phi*anomaly+rng.normal(0,.003)
        chains=[];futures={};lots={};emap={}
        for e,expiry in enumerate(exp):
            t=(expiry-day).days/365.; d=np.exp(-.03*t);f=f0*np.exp(.01*t)
            lm=np.log(k/f)
            iv=np.clip(atm+(term if e else 0)+slope*lm+.45*lm**2+((k==100)*anomaly if not e else 0),.06,.60)
            # Arbitrary smile perturbations may violate static arbitrage; stress
            # world is an accounting and economics oracle, never a market claim.
            marks=tuple(Mark(float(K),side,float(p)) for side in ("CE","PE")
                        for K,p in zip(k,black76(f,k,t,iv,d,side)))
            chains.append(Chain(expiry,t,float(d),marks,float(f)))
            fid="SYN-"+str(expiry);futures[fid]=FutureMark(float(f),5,expiry);emap[expiry]=fid
            lots.update({(expiry,m.strike,m.kind):5 for m in marks})
        paths.append(DailySnapshot(day,index*6+j,tuple(chains),futures,lots,emap))
    s,t,r=origin
    signals={"variance":atm**2-.20**2,"skew":.10*(s+.35),"term":.025-t,"residual":r}
    return paths,signals,(exp[0],100.,"CE")

def stats(x):
    x=np.asarray(x,float)
    if not len(x):return {"n":0}
    return {"n":len(x),"net_sum":float(x.sum()),"mean":float(x.mean()),
            "std":float(x.std(ddof=1)) if len(x)>1 else 0.,
            "win":float((x>0).mean()),"worst":float(x.min()),
            "es95":float(np.sort(x)[:max(1,int(np.ceil(.05*len(x))))].mean())}

def main():
    out={"scope":"Synthetic independently reset artificial sessions; no market prices, executable returns or annualization.",
         "capital_per_sleeve":CAPITAL,"worlds":{}}
    for name,w in WORLDS.items():
        rng=np.random.default_rng(8201);records=[];fails=[]
        for i in range(32):
            path,signals,residual=fixture(rng,w,i)
            try:
                variants={};sleeves=[]
                for family in FAMILIES:
                    n=fixed_direction(signals[family],family)
                    base=select_package(path[0],family,1,residual)
                    for arm,direction in (("signal",n),("positive",1),("negative",-1)):
                        from dataclasses import replace
                        legs=[replace(l,lots=l.lots*direction) for l in base] if direction else []
                        episode=build_episode(path,legs,hedge=True,short_margin_fraction=.20)
                        variants[(family,arm)]=episode
                        if arm=="signal":sleeves.append(episode)
                for cost_name,cost in COSTS.items():
                    standalone,joint=stack_comparison(sleeves,costs=cost,funding=FUNDING,
                            capital_per_sleeve=CAPITAL,mark_proxy="artificial")
                    for (family,arm),episode in variants.items():
                        r=portfolio_episode(*episode,costs=cost,funding=FUNDING,initial_cash=CAPITAL,mark_proxy="artificial")
                        records.append({"episode":i,"cost":cost_name,"family":family,"arm":arm,"net":r.net_pnl,"gross":r.gross_pnl,
                                        "fees_and_slip":r.fees+r.slippage,"margin":r.peak_margin})
                    separated=sum(r.net_pnl for r in standalone)
                    records.append({"episode":i,"cost":cost_name,"family":"stack","arm":"separate","net":separated,
                                    "gross":sum(r.gross_pnl for r in standalone),"fees_and_slip":sum(r.fees+r.slippage for r in standalone),
                                    "margin":sum(r.peak_margin for r in standalone)})
                    records.append({"episode":i,"cost":cost_name,"family":"stack","arm":"netted","net":joint.net_pnl,
                                    "gross":joint.gross_pnl,"fees_and_slip":joint.fees+joint.slippage,"margin":joint.peak_margin,
                                    "cost_saving":joint.net_pnl-separated})
            except (ValueError,ArithmeticError) as e:fails.append({"episode":i,"reason":str(e)})
        summary={}
        for cost in COSTS:
            summary[cost]={}
            for family in (*FAMILIES,"stack"):
                arms=("signal","positive","negative") if family!="stack" else ("separate","netted")
                summary[cost][family]={}
                for arm in arms:
                    y=[r for r in records if (r["cost"],r["family"],r["arm"])==(cost,family,arm)]
                    summary[cost][family][arm]={**stats([r["net"] for r in y]),
                        "fees_slip":float(sum(r["fees_and_slip"] for r in y)),
                        "gross":float(sum(r["gross"] for r in y)),
                        "peak_margin_scenario":max((r["margin"] for r in y),default=0.)}
        out["worlds"][name]={"summary":summary,"failures":fails,"rows":records}
    folder=ROOT/"outputs/phase8";folder.mkdir(parents=True,exist_ok=True)
    (folder/"synthetic_stack.json").write_text(json.dumps(out,indent=2,allow_nan=False),encoding="utf-8")
    for name,v in out["worlds"].items():
        b=v["summary"]["illustrative"]
        print(name,"failed",len(v["failures"]),"sleeves",[(f,round(b[f]["signal"].get("mean",0),4)) for f in FAMILIES],
              "stack separate/netted",b["stack"]["separate"].get("net_sum"),b["stack"]["netted"].get("net_sum"))
if __name__=="__main__":main()
