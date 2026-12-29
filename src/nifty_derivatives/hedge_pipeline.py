"""Model-independent cohort selection and causally dated model hedge decisions.

Daily snapshots are externally supplied, already authorized and resolved to
actual contract IDs, documented lot sizes and actual expiry dates. No loader
silently converts historical close columns to executable prices.
"""
from dataclasses import dataclass
from datetime import date
from typing import Mapping
import numpy as np
from .empirical import Chain, prep, fit_snapshot
from .futures_ledger import FutureMark, SessionMark, HedgeDecision
from .hedge_study import Episode, choose_pair, monthly_decisions, compare_episode, summarize
from .hedge_models import hedge_delta, observed_iv_delta


@dataclass(frozen=True)
class DailySnapshot:
    day: date
    session: int
    chains: tuple[Chain,...]
    futures: Mapping[str,FutureMark]
    option_lots: Mapping[tuple[date,float,str],int]
    # Map each actual expiry to the documented, independently observed future ID.
    expiry_future: Mapping[date,str]

    def option(self, expiry, strike, side):
        matches=[(c,m) for c in self.chains if c.expiry==expiry for m in c.marks if m.strike==strike and m.kind==side]
        if len(matches)!=1: raise ValueError('Missing or duplicate selected option on path')
        return matches[0]

    def future(self, expiry):
        fid=self.expiry_future.get(expiry)
        f=self.futures.get(fid)
        if f is None or f.expiry!=expiry:raise ValueError('Missing documented same-expiry future')
        return fid,f


def make_pair_episodes(snapshots, *, models, mark_proxy):
    """Use one frozen pair chosen on the first supplied information session.

    All session marks and documented multipliers must exist; loss of the chosen
    pair rejects its original planned path, never replaces it. Fit on dated
    chains at i only; a decision at i will execute at i+1 in the ledger.
    """
    ss=tuple(snapshots)
    if len(ss)<3 or any(b.session!=a.session+1 or b.day<=a.day for a,b in zip(ss,ss[1:])):
        raise ValueError('Known session gap in planned path')
    if not mark_proxy.strip():raise ValueError('Mark proxy required')
    choice=choose_pair(ss[0].chains,ss[0].day)
    if ss[-1].day>=choice.expiry:raise ValueError('Selected pair expires before fixed exit')
    # Path coverage/metadata are outcome-side diagnostics, never entry selection.
    result=[]; failures={}; model_names=tuple(models)
    fit_names=tuple(dict.fromkeys(m.split(':',1)[0] for m in model_names if m!='black_observed'))
    prepared=[]
    # Prepare only the decision dates, not the execution/terminal future chain.
    for s in ss[:-2]:
        slices=[]
        for c in s.chains:
            if c.T<=0:continue
            try:slices.append(prep(c,'all'))
            except ValueError:continue
        fits,_,_=fit_snapshot(slices,fit_names) if slices and fit_names else ({},{},{})
        prepared.append((s,slices,fits))
    for side in ('CE','PE'):
        try:
            ident=f'{ss[0].day.isoformat()}:{choice.expiry.isoformat()}:{choice.strike:g}:{side}'
            marks=[]; lot_sizes=[]
            selected_ids=[]
            for s in ss:
                c,m=s.option(choice.expiry,choice.strike,side)
                fid,f=s.future(choice.expiry)
                if c.independent_forward is None or not np.isclose(c.independent_forward,f.price,rtol=1e-10,atol=1e-8):
                    raise ValueError('Option-forward and same-expiry future marks disagree')
                if not np.isclose(c.T,(choice.expiry-s.day).days/365.,rtol=0,atol=1e-12):
                    raise ValueError('Non-ACT/365F or incorrect actual expiry')
                lot=s.option_lots.get((choice.expiry,choice.strike,side))
                if lot is None:raise ValueError('Missing documented option contract lot')
                marks.append(SessionMark(s.day,s.session,m.price,{fid:f}));lot_sizes.append(lot);selected_ids.append(fid)
            if len(set(selected_ids))!=1:raise ValueError('Unexpected change of same-expiry futures contract ID')
            if len({next(iter(m.futures.values())).lot_size for m in marks})!=1:raise ValueError('Unreconciled future multiplier amendment')
            ds={}; bad={}
            for name in model_names:
                try:
                    decisions=[]
                    for s,slices,fits in prepared:
                        c,m=s.option(choice.expiry,choice.strike,side)
                        target=next((x for x in slices if x.expiry==choice.expiry),None)
                        # Observed-IV Black uses the same observed prior-session
                        # target mark, not a held-out price. Fits use that day's
                        # chain as would be available after its close.
                        if target is None:raise ValueError('Selected expiry unavailable for causal hedge fit')
                        fid,f=s.future(choice.expiry)
                        parts=name.split(':',1)
                        convention=parts[1] if len(parts)==2 else None
                        h=observed_iv_delta(target,m,f.price) if name=='black_observed' else hedge_delta(fits,parts[0],target,m,convention=convention,hedge_forward=f.price)
                        decisions.append(HedgeDecision(s.day,fid,float(h.futures_delta)))
                    ds[name]=tuple(decisions)
                except (ValueError,RuntimeError,FloatingPointError,OverflowError) as e:bad[name]=str(e)
            ep=Episode(ident,side,choice.expiry,choice.strike,tuple(marks),tuple(lot_sizes),ds,bad,mark_proxy)
            ep.validate(len(ss)-2);result.append(ep)
        except (ValueError,RuntimeError) as e:failures[side]=str(e)
    return result,failures


def run_calendar(calendar, snapshot_by_day, *, models, mark_proxy, holding_sessions=5, **ledger_options):
    """Enumerate monthly scheduled attempts; failures remain in attempt log.

    `calendar` must be independently supplied; dates missing in all price files
    cannot be inferred from the price files. No fallback to a later date.
    """
    calendar=tuple(calendar); rows=[]; attempts=[]
    for i in monthly_decisions(calendar):
        days=calendar[i:i+holding_sessions+2]
        if len(days)!=holding_sessions+2:
            attempts.append({'date':calendar[i].isoformat(),'status':'incomplete calendar at sample boundary'});continue
        if any(d not in snapshot_by_day for d in days):
            attempts.append({'date':calendar[i].isoformat(),'status':'missing known session snapshot'});continue
        snapshots=[snapshot_by_day[d] for d in days]
        if any(s.day!=d or s.session!=i+j for j,(d,s) in enumerate(zip(days,snapshots))):
            raise ValueError('Snapshot does not match declared known-session calendar')
        try:
            eps, failures=make_pair_episodes(snapshots,models=models,mark_proxy=mark_proxy)
        except ValueError as e:
            attempts.append({'date':calendar[i].isoformat(),'status':'selection/path failed','reason':str(e)});continue
        for ep in eps:rows+=compare_episode(ep,models,holding_sessions=holding_sessions,**ledger_options)
        attempts.append({'date':calendar[i].isoformat(),'status':'complete' if len(eps)==2 else 'partial_or_failed',
                         'episodes':len(eps),'path_failures':failures})
    return {'attempts':attempts,'rows':rows,'summary':summarize(rows,models,scheduled_dates=[x['date'] for x in attempts]) if rows else {}}
