"""Scheduled-public-event variance proxy experiment, with causal controls.

An ATM IV bracket is NOT a trade or model-free variance swap. A forward-
variance difference includes every shock in the bracket, not only the event.
Synthetic fixtures deliberately separate information time and realization time.
"""
from dataclasses import dataclass
from datetime import datetime,timedelta
from math import isfinite
from statistics import mean


@dataclass(frozen=True)
class EventWindow:
    origin: datetime
    near: datetime
    far: datetime
    near_iv: float
    far_iv: float
    realized_variance: float | None
    known_at: datetime | None = None
    event_at: datetime | None = None

    def __post_init__(self):
        times=(self.origin,self.near,self.far)
        if any(x.tzinfo is None for x in times) or not self.origin < self.near < self.far:
            raise ValueError("Require dated, timezone-aware expiry bracket")
        if not all(isfinite(x) and x>0 for x in (self.near_iv,self.far_iv)):
            raise ValueError("Invalid IV")
        if self.realized_variance is not None and (not isfinite(self.realized_variance) or self.realized_variance<0):
            raise ValueError("Invalid realized variance")
        if (self.known_at is None)!=(self.event_at is None):
            raise ValueError("Provide publication and event together")
        if self.known_at is not None and (self.known_at.tzinfo is None or self.event_at.tzinfo is None
                                           or not self.known_at<self.event_at):
            raise ValueError("Invalid event chronology")

    @property
    def event_eligible(self):
        return (self.known_at is not None and self.known_at<=self.origin
                and self.near < self.event_at <= self.far)

    @property
    def bracket_days(self):
        return (self.far-self.near).total_seconds()/86400

    @property
    def near_days(self):
        return (self.near-self.origin).total_seconds()/86400

    @property
    def implied_variance(self):
        t1=self.near_days/365
        t2=t1+self.bracket_days/365
        return (self.far_iv**2*t2-self.near_iv**2*t1)/(t2-t1)


def matched_event_screen(windows, *, lookback_days=3650,
                         max_iv_distance=.03, max_days_distance=1,
                         placebo=False):
    """One-to-one backward-only nearest control (no reused controls).

    For placebo, ordinary windows are target slots and controls remain past
    ordinary slots. A control's completed bracket must be known by origin.
    Unknown evidence is retained as attrition, never substituted by near/far
    changes. Only window-level differences; no traded-return claim.
    """
    windows=tuple(sorted(windows,key=lambda w:w.origin))
    if len({w.origin for w in windows})!=len(windows):
        raise ValueError("Unique scheduled origins required")
    if lookback_days<=0 or min(max_iv_distance,max_days_distance)<0:
        raise ValueError("Invalid matching assumptions")
    used=set()
    matches=[]; skips=[]
    targets=[w for w in windows if (w.event_at is None if placebo else w.event_eligible)]
    for w in targets:
        if w.realized_variance is None or w.implied_variance<0:
            skips.append((w.origin.isoformat(),"invalid_target"));continue
        candidates=[c for c in windows if c.event_at is None and c.origin not in used
                    and c.far<=w.origin and c.origin>=w.origin-timedelta(days=lookback_days)
                    and c.origin.weekday()==w.origin.weekday()
                    and abs(c.near_iv-w.near_iv)<=max_iv_distance
                    and abs(c.near_days-w.near_days)<=max_days_distance
                    and abs(c.bracket_days-w.bracket_days)<=max_days_distance
                    and c.realized_variance is not None and c.implied_variance>=0]
        if not candidates:
            skips.append((w.origin.isoformat(),"no_past_matched_control"));continue
        c=min(candidates,key=lambda x:(abs(x.near_iv-w.near_iv),
                                       abs(x.near_days-w.near_days)+abs(x.bracket_days-w.bracket_days),
                                       -x.origin.timestamp()))
        used.add(c.origin)
        matches.append({"origin":w.origin.isoformat(),"control":c.origin.isoformat(),
                        "implied_difference":w.implied_variance-c.implied_variance,
                        "realized_difference":w.realized_variance-c.realized_variance,
                        "incremental_premium":(w.implied_variance-w.realized_variance)-
                                              (c.implied_variance-c.realized_variance)})
    keys=("implied_difference","realized_difference","incremental_premium")
    return {"scope":"annualized ATM bracket variance proxy, not P&L",
            "target_count":len(targets),"matched_count":len(matches),"matches":matches,"skipped":skips,
            "unpublished_or_off_bracket":sum(w.event_at is not None and not w.event_eligible for w in windows),
            "means":{k:mean(m[k] for m in matches) if matches else None for k in keys}}
