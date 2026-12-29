"""Shared portfolio netting of independently dated option/futures strategies."""
from math import isclose
from .portfolio_ledger import PortfolioSession, PortfolioDecision, net_targets, portfolio_episode

def merge_episodes(episodes):
    """Net independent signed targets on same sessions, preserving gross exposure.
    Do not change each sleeve's pre-rounded futures hedge. A different hedge
    rounding rule is a different strategy rather than execution netting.
    """
    episodes=tuple(episodes)
    if not episodes: raise ValueError("Require at least one sleeve")
    base,dec=episodes[0]
    if not base or len(dec)!=len(base)-2:raise ValueError("Malformed base path")
    sessions=[]; decisions=[]
    for i,b in enumerate(base):
        marks={}
        for ss,ds in episodes:
            if len(ss)!=len(base) or len(ds)!=len(dec) or (ss[i].day,ss[i].session)!=(b.day,b.session):
                raise ValueError("Portfolio sleeves must share the complete path")
            for k,m in ss[i].marks.items():
                if k in marks and marks[k]!=m:raise ValueError("Conflicting marks "+k)
                marks[k]=m
        sessions.append(PortfolioSession(b.day,b.session,marks))
        if i<len(dec):
            if any(ds[i].as_of!=b.day for ss,ds in episodes):
                raise ValueError("Non-contemporaneous sleeve decision")
            decisions.append(PortfolioDecision(b.day,net_targets(*(ds[i].targets for ss,ds in episodes))))
    return sessions,decisions

def stack_comparison(episodes, *, costs, funding, capital_per_sleeve, mark_proxy):
    """Compare joint versus separated capital for identical signed sleeve targets.
    Require all individual results; fails rather than replace a sleeve. Funding,
    margin and fees are explicitly scenario-dependent.
    """
    episodes=tuple(episodes)
    if capital_per_sleeve<=0:raise ValueError("Positive capital required")
    combined=merge_episodes(episodes)
    individual=[portfolio_episode(s,d,costs=costs,funding=funding,mark_proxy=mark_proxy,
                    initial_cash=capital_per_sleeve) for s,d in episodes]
    joint=portfolio_episode(*combined,costs=costs,funding=funding,mark_proxy=mark_proxy,
                            initial_cash=capital_per_sleeve*len(individual))
    if not isclose(sum(r.gross_pnl for r in individual),joint.gross_pnl,rel_tol=1e-9,abs_tol=1e-7):
        raise ArithmeticError("Gross economics changed during identical-target netting")
    if joint.fees+joint.slippage>sum(r.fees+r.slippage for r in individual)+1e-7:
        raise ArithmeticError("Linear cost netting cannot increase cost")
    return individual,joint
