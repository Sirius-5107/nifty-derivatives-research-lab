"""Phase 9A fixed economic-screen infrastructure. No actual execution claims."""
from dataclasses import dataclass
from math import isfinite
from statistics import mean
import numpy as np
from .historical_costs import HistoricalCosts
from .futures_ledger import LedgerCosts,Funding
from .strategy_study import run_study

FAMILIES=("variance","skew","term")

@dataclass(frozen=True)
class Scenario:
    name:str
    costs:object
    funding:Funding
    short_margin_fraction:float
    def __post_init__(self):
        if not self.name or not isfinite(self.short_margin_fraction) or not 0<self.short_margin_fraction<=1:
            raise ValueError("Explicit short option margin scenario required")
        if not self.funding.enforce_free_cash or not self.funding.model_short_option_margin:
            raise ValueError("Capital and modeled margin enforcement required")

def scenarios():
    # Fixed exploratory scenarios, not estimated exchange margin or spreads.
    base=Funding(credit_rate=0.,debit_rate=0.,future_margin_fraction=.15,
                 model_short_option_margin=True,enforce_free_cash=True)
    stressed=Funding(credit_rate=0.,debit_rate=0.,future_margin_fraction=.25,
                     model_short_option_margin=True,enforce_free_cash=True)
    return (
        Scenario("gross",LedgerCosts(),base,.20),
        Scenario("explicit_charges",HistoricalCosts(),base,.20),
        Scenario("base_friction",HistoricalCosts(option_slippage_bps=15.,futures_slippage_bps=1.),base,.20),
        Scenario("double_friction",HistoricalCosts(option_slippage_bps=30.,futures_slippage_bps=2.),base,.20),
        Scenario("triple_friction",HistoricalCosts(option_slippage_bps=45.,futures_slippage_bps=3.),base,.20),
        Scenario("stress_margin",HistoricalCosts(option_slippage_bps=15.,futures_slippage_bps=1.),stressed,.35),
    )

def _stats(rows):
    x=np.asarray([r["excess_cash"] for r in rows],float)
    if not len(x):return {"n":0}
    n_tail=max(1,int(np.ceil(.05*len(x))))
    turnover=sum(r["turnover"] for r in rows)
    # Uniform additional symmetric bps of combined traded premium/notional;
    # not a quote spread and not interchangeable between futures/options.
    explicit_surplus=sum(r["gross"]+r["funding_pnl"]-r["fees"]-r["cash_net"] for r in rows)
    net_surplus=float(x.sum())
    return {"n":len(rows),"active":sum(r["traded"] for r in rows),"mean_excess_cash":float(x.mean()),
            "net_excess_cash_sum":net_surplus,"std":float(x.std(ddof=1)) if len(x)>1 else None,
            "win_fraction":float((x>0).mean()),"worst":float(x.min()),
            "expected_shortfall_95":float(np.sort(x)[:n_tail].mean()),
            "max_episode_drawdown":max(r["drawdown"] for r in rows),
            "total_explicit_fees":sum(r["fees"] for r in rows),
            "total_slippage":sum(r["slippage"] for r in rows),
            "total_turnover":turnover,"peak_modeled_margin":max(r["margin"] for r in rows),
            "min_modeled_free_cash":min(r["min_free_cash"] for r in rows),
            "signed_break_even_total_friction_bps":explicit_surplus*1e4/turnover if turnover else None,
            "signed_remaining_friction_bps":net_surplus*1e4/turnover if turnover else None}

def run_economic_study(calendar,snapshots,signals,*,mark_proxy,initial_cash=1_000_000.,scenario_set=None):
    """Fixed origin schedule, paired scenarios, retain rejection and missing slots.
    Independent reset-capital windows: no compounded performance/annualization.
    """
    calendar=tuple(calendar)
    if not calendar or any(d.year not in (2022,2023,2024) for d in calendar):
        raise ValueError("Only 2022-24 exploratory sessions; 2025 remains sealed")
    if not isfinite(initial_cash) or initial_cash<=0:raise ValueError("Positive fixed capital")
    scenario_set=tuple(scenarios() if scenario_set is None else scenario_set)
    if not scenario_set or len({z.name for z in scenario_set})!=len(scenario_set):
        raise ValueError("Unique scenarios required")
    studies={}; index={}
    for z in scenario_set:
        s=run_study(calendar,snapshots,signals,cost_scenarios={z.name:z.costs},mark_proxy=mark_proxy,
                   funding=z.funding,initial_cash=initial_cash,short_margin_fraction=z.short_margin_fraction,families=FAMILIES)
        studies[z.name]=s
        good=[r for r in s["rows"] if r["status"]=="ok"]
        cash={(r["date"],r["family"]):r["net"] for r in good if r["arm"]=="cash"}
        for r in good:
            if (r["date"],r["family"]) in cash:
                r["cash_net"]=cash[r["date"],r["family"]]
                r["excess_cash"]=r["net"]-r["cash_net"]
                index[z.name,r["date"],r["family"],r["arm"],r["hedged"]]=r
    summary=[]
    for f in FAMILIES:
        for hedge in (False,True):
            # Strict common support across every arm and scenario, no silent
            # selection of easier stress-scenario dates. Report both raw
            # acceptance and intersection, not just surviving economics.
            arms=("signal","static_positive","static_negative")
            dates=sorted({k[1] for k in index if k[2]==f})
            common=[d for d in dates if all((z.name,d,f,a,hedge) in index for z in scenario_set for a in arms)]
            for z in scenario_set:
                for a in arms:
                    eligible=[index[z.name,d,f,a,hedge] for d in dates if (z.name,d,f,a,hedge) in index]
                    paired=[index[z.name,d,f,a,hedge] for d in common]
                    summary.append({"scenario":z.name,"family":f,"hedged":hedge,"arm":a,
                                    "scheduled_origins":studies[z.name]["scheduled_origins"],
                                    "successful_own":len(eligible),"common":_stats(paired),
                                    "own":_stats(eligible)})
    return {"scope":mark_proxy,"initial_cash_per_episode":initial_cash,
            "warning":"Independent reset-capital mark sensitivities; no compounded returns, Sharpe or executable fills.",
            "scenarios":[{"name":z.name,"costs":vars(z.costs),"funding":vars(z.funding),
                           "short_option_margin_fraction":z.short_margin_fraction} for z in scenario_set],
            "studies":studies,"summary":summary}
