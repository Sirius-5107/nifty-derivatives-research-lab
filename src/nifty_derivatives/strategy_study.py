"""Fixed nonoverlapping weekly origin experiment; no future-based reselection."""
from dataclasses import asdict
from math import isfinite
from statistics import mean
from .strategy_packages import select_package, fixed_direction, run_package

def run_study(calendar,snapshots,signals,*,cost_scenarios,mark_proxy,
              funding,initial_cash,short_margin_fraction):
    """signals: mapping origin date -> origin-only dict of signed forecasts.
    residual_contract is (actual expiry,strike,side). All six sessions required.
    No-trade slots are preserved; paired summary on common successful support.
    """
    calendar=tuple(calendar)
    if len(set(calendar))!=len(calendar) or tuple(sorted(calendar))!=calendar:
        raise ValueError("Calendar must be strictly increasing")
    origins=[i for i,d in enumerate(calendar) if i==0 or d.isocalendar()[:2]!=calendar[i-1].isocalendar()[:2]]
    rows=[]; accepted=[]; skipped=[]
    for i in origins:
        if i+5>=len(calendar):
            skipped.append(dict(date=str(calendar[i]),reason="terminal_boundary"));continue
        # Non-overlap; keep origin slot, skip if the prior planned path intersects.
        if accepted and i<accepted[-1]+5:
            skipped.append(dict(date=str(calendar[i]),reason="overlap"));continue
        accepted.append(i)
        day=calendar[i]; dates=calendar[i:i+6]
        for family in ("variance","residual","skew","term"):
            sig=signals.get(day,{})
            try:
                direction=fixed_direction(float(sig[family]),family)
                origin=snapshots[day]
                residual=sig.get("residual_contract")
                base=select_package(origin,family,1,residual)
                for l in base:
                    if l.expiry<=dates[-1]:raise ValueError("Expiry before liquidation")
                # Freeze same contract choices for every arm, including cash.
                path=[snapshots[d] for d in dates]
                packages={a:tuple(type(l)(l.expiry,l.strike,l.side,l.lots*n) for l in base) if n else ()
                          for a,n in (("signal",direction),("static_positive",1),("static_negative",-1),("cash",0))}
            except (ValueError,KeyError,TypeError) as e:
                rows.append(dict(date=str(day),family=family,status="origin_or_path_unavailable",reason=str(e)))
                continue
            for cost_name,cost in cost_scenarios.items():
                for arm,legs in packages.items():
                    for hedge in (False,True) if arm!="cash" else (False,):
                        key=dict(date=str(day),family=family,cost=cost_name,arm=arm,hedged=hedge,direction=direction)
                        try:
                            r=run_package(path,legs,mark_proxy=mark_proxy,hedge=hedge,costs=cost,
                                          funding=funding,initial_cash=initial_cash,short_margin_fraction=short_margin_fraction)
                            equity=[z.equity for z in r.timeline]
                            peak=equity[0];dd=0.
                            for v in equity:
                                peak=max(peak,v);dd=max(dd,peak-v)
                            rows.append(dict(**key,status="ok",traded=bool(legs),net=r.net_pnl,
                                             gross=r.gross_pnl,fees=r.fees,slippage=r.slippage,
                                             margin=r.peak_margin,min_free_cash=r.min_free_cash,
                                             drawdown=dd,turnover=r.turnover,reconciliation=r.reconciliation_error))
                        except (ValueError,ArithmeticError) as e:
                            rows.append(dict(**key,status="path_failed",reason=str(e)))
    summary=[]
    for family in ("variance","residual","skew","term"):
        for cost in cost_scenarios:
            for hedged in (False,True):
                x=[r for r in rows if r["family"]==family and r.get("cost")==cost and r["status"]=="ok"
                   and (r["hedged"]==hedged or r["arm"]=="cash")]
                by={}
                for r in x:by.setdefault(r["date"],{})[r["arm"]]=r
                common=[v for v in by.values() if set(v)=={"signal","static_positive","static_negative","cash"}]
                for arm in ("signal","static_positive","static_negative","cash"):
                    vals=[v[arm] for v in common]
                    summary.append(dict(family=family,cost=cost,hedged=hedged,arm=arm,
                        common_dates=len(vals),trades=sum(v["traded"] for v in vals),
                        mean_net=mean(v["net"] for v in vals) if vals else None,
                        mean_excess_cash=mean(v[arm]["net"]-v["cash"]["net"] for v in common) if common else None,
                        worst_net=min((v["net"] for v in vals),default=None),
                        max_episode_drawdown=max((v["drawdown"] for v in vals),default=None)))
    return dict(mark_proxy=mark_proxy,planned_origins=len(origins),scheduled_origins=len(accepted),skipped_origins=skipped,rows=rows,summary=summary,
                capital_assumption=initial_cash,short_margin_fraction=short_margin_fraction,
                caveat="Independent episode mark sensitivities, not compounded portfolio returns or executed fills.")

