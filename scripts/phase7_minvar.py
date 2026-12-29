"""Phase 7: synthetic causal minimum-variance hedge research only."""
import json
import sys
from datetime import date, timedelta
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from nifty_derivatives.black import black76, forward_greeks
from nifty_derivatives.minimum_variance import (
    HedgeObservation, RoundTripCosts, walk_forward, episode_pnl,
    MIN_OBS, LOOKBACK_OBS, SHRINKAGE_OBS, MAX_CORRECTION, WINSOR_Q,
)

SEED = 701
SESSIONS = 756
TEST_DECISION_INDEX = 252
COSTS = {
    "zero": RoundTripCosts(0,0),
    "illustrative": RoundTripCosts(15,1),
    "stress_3x": RoundTripCosts(45,3),
}
WORLDS = {
    "negative_iv_return_dependence": (-1.0,-1.0),
    "uncorrelated_iv": (0.,0.),
    "dependence_reverses_at_test": (-1.0,1.0),
}


def synthetic_rows(train_beta, test_beta):
    """Artificial option marks, not exchange observations or calibrated dynamics."""
    rng = np.random.default_rng(SEED)
    z_ret = rng.normal(size=SESSIONS+2)
    z_vol = rng.normal(size=SESSIONS+2)
    F=np.empty(SESSIONS+2); iv=np.empty_like(F)
    F[0]=100.; iv[0]=.22
    # Synthetic business weekdays for chronological keys only, not NSE calendar.
    dates=[]; current=date(2020,1,2)
    while len(dates)<len(F)+60:
        if current.weekday()<5:
            dates.append(current)
        current += timedelta(days=1)
    for j in range(1,len(F)):
        ret=.20/np.sqrt(252)*z_ret[j]-.5*.20**2/252
        F[j]=F[j-1]*np.exp(ret)
        beta=train_beta if j<=TEST_DECISION_INDEX else test_beta
        iv[j]=np.clip(.22+.96*(iv[j-1]-.22)+beta*ret+.003*z_vol[j],.08,.6)
    rows=[]
    for i in range(SESSIONS):
        # ATM strike set at start of a 20-session selection cycle; actual
        # option contract has fixed strike and 40-business-session expiry.
        anchor=i//20*20
        expiry=dates[anchor+40]
        strike=float(F[anchor])
        times=[(expiry-dates[j]).days/365. for j in (i,i+1,i+2)]
        delta=forward_greeks(F[i],strike,times[0],iv[i],0.,"CE").delta
        option_entry=black76(F[i+1],strike,times[1],iv[i+1],1.,"CE")
        option_exit=black76(F[i+2],strike,times[2],iv[i+2],1.,"CE")
        rows.append(HedgeObservation(dates[i],dates[i+1],dates[i+2],
                    "SYN-CE-"+expiry.isoformat(),"SYN-FUT-"+expiry.isoformat(),
                    option_entry,option_exit,float(F[i+1]),float(F[i+2]),delta))
    return rows, dates[TEST_DECISION_INDEX]


def stats(pnls):
    net=np.array([p["net_normalized"] for p in pnls])*1e4
    gross=np.array([p["gross"] for p in pnls])
    cost=np.array([p["cost"] for p in pnls])
    return {"n":len(net), "mean_net_bps_of_entry_forward":float(net.mean()),
            "std_net_bps_of_entry_forward":float(net.std(ddof=1)),
            "rmse_net_bps_of_entry_forward":float(np.sqrt(np.mean(net**2))),
            "p05_net_bps_of_entry_forward":float(np.quantile(net,.05)),
            "mean_gross_points":float(gross.mean()),"mean_cost_points":float(cost.mean())}


def evaluate():
    report={"scope":"Synthetic only. One-day independent round trips, fractional futures units. Not a market backtest, trading edge, return on capital, or claim of executable hedge. No margin, financing, lots or actual quotes.",
            "simulation":{"seed":SEED,"sessions":SESSIONS,"test_decision_index":TEST_DECISION_INDEX,
                          "worlds_train_and_test_iv_return_beta":WORLDS},
            "fixed_estimator":{"min_history":MIN_OBS,"window":LOOKBACK_OBS,
                               "shrinkage":SHRINKAGE_OBS,"clip":MAX_CORRECTION,"winsor_quantile":WINSOR_Q},
            "costs":{k:v.__dict__ for k,v in COSTS.items()},"results":{}}
    for name, beta in WORLDS.items():
        rows,start=synthetic_rows(*beta)
        causal=walk_forward(rows,start,option_side=1,costs=COSTS["zero"])
        tests=[r for r in rows if r.decision_on>=start]
        corrections=np.array([r["correction"] for r in causal])
        result={"n_test":len(tests),"first_decision":start.isoformat(),
                "first_training_exit":causal[0]["latest_training_exit"],
                "fit_status_counts":{status:sum(r["fit_status"]==status for r in causal)
                                     for status in sorted({r["fit_status"] for r in causal})},
                "correction_mean":float(corrections.mean()),"correction_first":float(corrections[0]),
                "correction_last":float(corrections[-1]),"arms":{}}
        for side in [-1,1]:
            for cost_name,cost in COSTS.items():
                a=stats([episode_pnl(r,r.black_delta,option_side=side,costs=cost) for r in tests])
                b=stats([episode_pnl(r,r.black_delta+f["correction"],option_side=side,costs=cost)
                         for r,f in zip(tests,causal)])
                result["arms"][f"{'long' if side==1 else 'short'}/{cost_name}"]={
                    "black":a,"corrected":b,
                    "paired_mean_net_difference_bps":b["mean_net_bps_of_entry_forward"]-a["mean_net_bps_of_entry_forward"],
                    "net_std_reduction_pct":100*(1-b["std_net_bps_of_entry_forward"]/a["std_net_bps_of_entry_forward"]),
                }
        # Predeclared consecutive 63-test-session windows; exposes the
        # adaptation lag after the artificial regime reversal, without picking
        # a favorable subperiod. Short side shown for one cost assumption.
        windows=[]
        for lo in range(0,len(tests),63):
            subset=tests[lo:lo+63]; fits=causal[lo:lo+63]
            a=stats([episode_pnl(r,r.black_delta,option_side=-1,costs=COSTS["illustrative"]) for r in subset])
            b=stats([episode_pnl(r,r.black_delta+f["correction"],option_side=-1,costs=COSTS["illustrative"])
                     for r,f in zip(subset,fits)])
            windows.append({"first_test_number":lo+1,"last_test_number":lo+len(subset),
                            "correction_mean":float(corrections[lo:lo+63].mean()),
                            "net_std_reduction_pct":100*(1-b["std_net_bps_of_entry_forward"]/a["std_net_bps_of_entry_forward"]),
                            "paired_mean_net_difference_bps":b["mean_net_bps_of_entry_forward"]-a["mean_net_bps_of_entry_forward"]})
        result["short_illustrative_consecutive_63_session_windows"]=windows
        report["results"][name]=result
    return report


if __name__ == "__main__":
    report=evaluate()
    out=ROOT/'outputs/phase7/minvar_synthetic.json'
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(report,indent=2,allow_nan=False),encoding="utf-8")
    for k,v in report["results"].items():
        a=v["arms"]["short/illustrative"]
        print(k,v["n_test"],"correction mean",round(v["correction_mean"],4),
              "net std reduction %",round(a["net_std_reduction_pct"],2),
              "net mean difference bps",round(a["paired_mean_net_difference_bps"],4))
    print(out)
