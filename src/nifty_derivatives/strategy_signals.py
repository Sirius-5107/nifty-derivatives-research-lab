"""Origin-only mean-reversion signals for verified EOD option snapshots.

Input rights, exchange calendar and contract identity must be independently
validated before constructing these snapshots. No prices, future outcomes,
or metadata are read by this module. A constant-maturity IV spread direction
is a feature hypothesis, not a claim about marked or executable package P&L.
"""
from datetime import date, timedelta
from math import isfinite, isclose
from numbers import Integral
from statistics import mean
import pandas as pd

from .hedge_pipeline import DailySnapshot
from .predict_shape import expiry_nodes, maturity_nodes

FAMILIES = ("variance", "skew", "term")
DEFAULT_LOOKBACK_WEEKS = 52
DEFAULT_MIN_HISTORY = 26
MIN_STRIKES = 12
MIN_PAIRS = 5


def _positive_int(x):
    return isinstance(x, Integral) and not isinstance(x, bool) and x > 0


def _chain_nodes(snapshot, chain):
    """Extract supported nodes using only independently observed forward marks."""
    dte = (chain.expiry - snapshot.day).days
    if not 7 <= dte <= 120:
        raise ValueError("outside_dte_support")
    if not isfinite(chain.T) or not isclose(chain.T, dte / 365, rel_tol=0, abs_tol=1e-12):
        raise ValueError("inconsistent_maturity")
    if not isfinite(chain.D) or chain.D <= 0:
        raise ValueError("invalid_discount")
    _, future = snapshot.future(chain.expiry)
    F = chain.independent_forward
    if F is None or not isfinite(F) or F <= 0 or not isclose(F, future.price, rel_tol=1e-8, abs_tol=1e-8):
        raise ValueError("unreconciled_forward")
    seen = set()
    rows = []
    for mark in chain.marks:
        key = (mark.strike, mark.kind)
        if key in seen:
            raise ValueError("duplicate_strike_side")
        seen.add(key)
        lot = snapshot.option_lots.get((chain.expiry, mark.strike, mark.kind))
        if not _positive_int(lot):
            # Do not use a contract with unresolved dated lot evidence.
            continue
        if mark.kind not in ("CE", "PE") or not isfinite(mark.strike) or mark.strike <= 0:
            continue
        if not isfinite(mark.price) or mark.price <= 0:
            continue
        rows.append((float(mark.strike), mark.kind, float(mark.price)))
    frame = pd.DataFrame(rows, columns=["strike", "option_type", "close"])
    if frame.strike.nunique() < MIN_STRIKES:
        raise ValueError("insufficient_verified_strikes")
    if frame.groupby("strike").option_type.nunique().eq(2).sum() < MIN_PAIRS:
        raise ValueError("insufficient_verified_pairs")
    return dte, expiry_nodes(frame, F, chain.T, chain.D), "same_expiry_future"


def origin_shape(snapshot):
    """Return JSON-compatible shape values and support diagnostics at t only.

    Thirty-day skew is OTM put-minus-call IV at log(K/F) +/- 0.05.
    Term is sixty-day ATM IV minus thirty-day ATM IV. IV is a decimal.
    No interpolations outside an observed strike or maturity bracket. The
    existing helpers require strike-node gap <= 0.04, DTE gap <= 45 days.
    """
    if not isinstance(snapshot, DailySnapshot) or type(snapshot.day) is not date:
        raise ValueError("Expected independently prepared DailySnapshot")
    if not 2022 <= snapshot.day.year <= 2024:
        raise ValueError("Exploratory signal dates must be 2022-24; 2025 sealed")
    counts = {}
    for chain in snapshot.chains:
        if type(chain.expiry) is not date:
            raise ValueError("Invalid actual expiry identity")
        counts[chain.expiry] = counts.get(chain.expiry, 0) + 1
    slices = []
    rejected = []
    for chain in snapshot.chains:
        if counts[chain.expiry] != 1:
            rejected.append({"expiry": chain.expiry.isoformat(), "reason": "duplicate_expiry"})
            continue
        try:
            slices.append(_chain_nodes(snapshot, chain))
        except (ValueError, TypeError, ArithmeticError) as exc:
            rejected.append({"expiry": chain.expiry.isoformat(), "reason": str(exc)})
    near, near_status = maturity_nodes(slices, 30, (0.,))
    far, far_status = maturity_nodes(slices, 60, (0.,))
    wing, wing_status = maturity_nodes(slices, 30, (-.05, .05))
    return {
        "skew": float(wing[-.05] - wing[.05]) if wing is not None else None,
        "term": float(far[0.] - near[0.]) if near is not None and far is not None else None,
        "atm30": float(near[0.]) if near is not None else None,
        "atm60": float(far[0.]) if far is not None else None,
        "support": {"near": near_status, "far": far_status, "wings": wing_status,
                    "usable_slices": len(slices), "rejected_slices": rejected},
    }


def generate_origin_signals(calendar, snapshots, *, lookback_weeks=DEFAULT_LOOKBACK_WEEKS,
                            min_history=DEFAULT_MIN_HISTORY):
    """Stream first-session-of-week signals; each estimate predates its origin.

    Fixed naive mean reversion: mean of valid weekly first-session observations
    in the past 52 calendar weeks, minimum 26 before activation, minus today's
    value. Current observation enters training only AFTER today's decision.
    The calendar determines origins even if no data exists on that first
    session. No replacement, filling missing history or future-path inspection.
    The unconditional variance short signal is a positive direction sentinel
    for the pre-existing package runner, not a predicted variance or return.
    """
    if not _positive_int(lookback_weeks) or not _positive_int(min_history) or min_history > lookback_weeks:
        raise ValueError("Invalid weekly history settings")
    cal = tuple(calendar)
    if not cal or any(type(d) is not date or not 2022 <= d.year <= 2024 for d in cal):
        raise ValueError("Exploratory calendar must be nonempty, 2022-24; 2025 sealed")
    if any(b <= a for a, b in zip(cal, cal[1:])):
        raise ValueError("Calendar must be strictly increasing")
    if not set(snapshots).issubset(set(cal)):
        raise ValueError("Snapshot keys outside exploratory calendar")
    signals = {}
    attempts = []
    history = {"skew": [], "term": []}
    for i, day in enumerate(cal):
        if i and cal[i-1].isocalendar()[:2] == day.isocalendar()[:2]:
            continue
        signal = {"as_of": day.isoformat(), "variance": 1.0}
        attempt = {"date": day.isoformat(), "variance": {"status": "unconditional_short", "forecast": None}}
        snapshot = snapshots.get(day)
        if snapshot is None:
            current = {"skew": None, "term": None, "support": {"reason": "missing_origin_snapshot"}}
        else:
            if snapshot.day != day or snapshot.session != i:
                raise ValueError("Snapshot origin identity disagrees with calendar")
            current = origin_shape(snapshot)
        attempt["shape_support"] = current["support"]
        for family in ("skew", "term"):
            start = day - timedelta(weeks=lookback_weeks)
            history[family] = [(d, v) for d, v in history[family] if start <= d < day]
            prior = history[family]
            current_value = current[family]
            prior_mean = mean(v for _, v in prior) if prior else None
            detail = {"current": current_value, "prior_mean": prior_mean,
                      "prior_count": len(prior),
                      "prior_start": prior[0][0].isoformat() if prior else None,
                      "prior_end": prior[-1][0].isoformat() if prior else None,
                      "signal": None}
            if current_value is None:
                detail["status"] = "missing_current_feature"
            elif len(prior) < min_history:
                detail["status"] = "insufficient_prior_history"
            else:
                delta = prior_mean - current_value
                # Numerical equality only, not a threshold tuned on outcomes.
                if abs(delta) <= 1e-12:
                    delta = 0.
                signal[family] = float(delta)
                detail.update(status="signal_available", signal=float(delta))
            attempt[family] = detail
            # Update AFTER the decision. No entry/exit P&L or path completeness
            # enters the history, even when the origin cannot execute a trade.
            if current_value is not None:
                history[family].append((day, current_value))
        signals[day] = signal
        attempts.append(attempt)
    return signals, {"scope": "origin-only features; no outcomes, P&L or fill evidence",
                     "lookback_weeks": int(lookback_weeks), "min_history": int(min_history),
                     "variance_direction": "unconditional_short",
                     "origin_schedule": "first calendar session each ISO week, no reschedule",
                     "attempts": attempts}
