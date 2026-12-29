"""Walk-forward shrinkage correction to a Black futures hedge.

Only completed outcomes from dated, non-overlapping single-episode intervals
may enter the fit. Data provenance, actual fills and exchange lots are the
caller's responsibility; this module does not load market data.
"""
from dataclasses import dataclass
from datetime import date
from typing import Iterable
import numpy as np


@dataclass(frozen=True)
class HedgeObservation:
    """One contract, decision at t, entry later, exit later still.

    Prices and delta are per underlying unit. The decision delta must be
    computed from the decision-time information set, not from entry prices.
    Futures marks must identify the same contract at entry and exit.
    """
    decision_on: date
    entry_on: date
    exit_on: date
    option_id: str
    future_id: str
    option_entry: float
    option_exit: float
    future_entry: float
    future_exit: float
    black_delta: float

    def __post_init__(self):
        if not all(type(d) is date for d in (self.decision_on, self.entry_on, self.exit_on)):
            raise ValueError("Use daily date keys")
        if not self.decision_on < self.entry_on < self.exit_on:
            raise ValueError("Require decision before entry before exit")
        if not self.option_id or not self.future_id:
            raise ValueError("Contract identifiers are required")
        values = [self.option_entry, self.option_exit, self.future_entry,
                  self.future_exit, self.black_delta]
        if not np.isfinite(values).all() or min(values[:2]) < 0 or min(values[2:4]) <= 0:
            raise ValueError("Invalid prices or delta")

    @property
    def x(self):
        return (self.future_exit - self.future_entry) / self.future_entry

    @property
    def residual(self):
        return (self.option_exit - self.option_entry) / self.future_entry - self.black_delta*self.x


@dataclass(frozen=True)
class MinimumVarianceFit:
    correction: float
    unshrunk: float
    n: int
    latest_exit: date | None
    status: str


# Fixed in advance, not tuned on evaluation P&L.
MIN_OBS = 60
LOOKBACK_OBS = 252
SHRINKAGE_OBS = 60
MAX_CORRECTION = .5
WINSOR_Q = .01


def _ordered(rows: Iterable[HedgeObservation]):
    rows = sorted(rows, key=lambda r: (r.entry_on, r.exit_on))
    for a, b in zip(rows, rows[1:]):
        if a.exit_on > b.entry_on or a.decision_on >= b.decision_on:
            raise ValueError("Intervals overlap or decisions duplicate: supply one episode per decision/session")
    return rows


def fit_correction(history: Iterable[HedgeObservation], as_of: date) -> MinimumVarianceFit:
    """Robust minimum-variance delta slope correction, available at close of as_of.

    x = dF/F_entry and y = (dV - BlackDelta*dF)/F_entry.
    Unshrunk slope Cov(x,y)/Var(x) minimizes centered residual variance
    of normalized changes (using training-only winsorized observations).
    The 1%/99% clips protect against single outliers; n/(n+60) shrinks to
    Black; an absolute 0.5 cap bounds the additional futures units.
    """
    if type(as_of) is not date:
        raise ValueError("Use a daily date key")
    # Filter before validating or sorting: unseen outcomes cannot influence
    # coefficient or even its training availability at the current decision.
    rows = _ordered(r for r in history if r.exit_on <= as_of)[-LOOKBACK_OBS:]
    n = len(rows)
    latest = rows[-1].exit_on if n else None
    if n < MIN_OBS:
        return MinimumVarianceFit(0., 0., n, latest, "insufficient_history")
    x = np.array([r.x for r in rows]); y = np.array([r.residual for r in rows])
    x = np.clip(x, *np.quantile(x, [WINSOR_Q, 1-WINSOR_Q]))
    y = np.clip(y, *np.quantile(y, [WINSOR_Q, 1-WINSOR_Q]))
    x -= x.mean(); y -= y.mean()
    denom = float(x@x)
    if denom <= 1e-14:
        return MinimumVarianceFit(0., 0., n, latest, "degenerate_forward_variance")
    raw = float(x@y / denom)
    correction = float(np.clip(raw*n/(n+SHRINKAGE_OBS), -MAX_CORRECTION, MAX_CORRECTION))
    return MinimumVarianceFit(correction, raw, n, latest, "ok")


@dataclass(frozen=True)
class RoundTripCosts:
    """Illustrative bps of premium and futures notional at each execution."""
    option_bps: float = 15.
    future_bps: float = 1.

    def __post_init__(self):
        if not np.isfinite([self.option_bps, self.future_bps]).all() or min(self.option_bps, self.future_bps) < 0:
            raise ValueError("Nonnegative finite execution costs required")


def episode_pnl(r: HedgeObservation, delta: float, *, option_side: int, costs: RoundTripCosts):
    """Independent one-episode trade; both legs opened/closed, fractional units.

    Output is in points per underlying unit; no margin, interest or lots.
    Option-side +1 is long, -1 is short. Held hedge futures = -side*delta.
    """
    if option_side not in (-1, 1) or not np.isfinite(delta):
        raise ValueError("Invalid side or delta")
    gross = option_side*((r.option_exit - r.option_entry) - delta*(r.future_exit - r.future_entry))
    cost = (costs.option_bps*(r.option_entry+r.option_exit) + costs.future_bps*abs(delta)*(r.future_entry+r.future_exit))*1e-4
    return {"gross":float(gross), "cost":float(cost), "net":float(gross-cost),
            "net_normalized":float((gross-cost)/r.future_entry)}


def walk_forward(rows: Iterable[HedgeObservation], test_start: date, *,
                 option_side: int, costs: RoundTripCosts):
    """Same episodes, sides, costs and lag for Black and corrected delta.

    The estimator may causally update using completed previous test outcomes
    (rolling live policy), never the target episode. No selection by test P&L.
    """
    history = _ordered(rows)
    paired = []
    for r in history:
        if r.decision_on < test_start:
            continue
        fit = fit_correction(history, r.decision_on)
        paired.append({"decision_on":r.decision_on.isoformat(),
                       "entry_on":r.entry_on.isoformat(), "exit_on":r.exit_on.isoformat(),
                       "training_n":fit.n, "latest_training_exit":fit.latest_exit.isoformat() if fit.latest_exit else None,
                       "fit_status":fit.status, "correction":fit.correction,
                       "black_delta":r.black_delta, "corrected_delta":r.black_delta+fit.correction,
                       "black":episode_pnl(r,r.black_delta,option_side=option_side,costs=costs),
                       "corrected":episode_pnl(r,r.black_delta+fit.correction,option_side=option_side,costs=costs)})
    return paired
