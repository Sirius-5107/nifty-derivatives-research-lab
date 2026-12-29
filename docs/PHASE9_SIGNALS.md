# Phase 9A — origin-only strategy signals

The historical marked-P&L experiment remains conditional on reviewed data-use
rights and verified dated contracts and calendar. This module receives an
already-prepared mapping of `DailySnapshot` objects and never reads market
files, applies no outcome-based selection and is not evidence of trading
profitability.

## Frozen hypothesis rules

| Family | Signal units and sign | Matched comparisons |
|---|---|---|
| Variance | Constant +1.0 **direction sentinel**, not annual variance or return: always short near variance via wing-capped short straddle package | Static long, static short (identical control), cash, delta hedged/unhedged |
| Skew | Prior average of 30-calendar-day put-wing minus call-wing IV spread (log strikes -0.05/+0.05) minus origin spread; positive points to long skew | Fixed positive and negative skew packages, cash |
| Term | Prior average of 60-calendar-day ATM IV minus 30-calendar-day ATM IV spread, minus origin spread; positive points to long far-minus-near | Fixed positive and negative calendar packages, cash |

All shape features are expressed as decimal implied volatilities, not percent.
There is no optimized signal threshold. Differences at or below 1e-12 are
numerical equality, not predictive no-trade filtering. The existing runner
computes direction, selects fixed actual listed contracts and signs legs.
Constant-maturity indicators are not the IV of those exact held contracts and
are not a P&L prediction; unequal vegas, theta, gamma, moneyness drift and
execution delay can invalidate a favourable shape forecast. The variance sentinel
represents unconditional short-volatility exposure, not a conditional forecast
or a proof of positive variance premium. The synthetic fixtures do not establish
the existence, frequency, magnitude or tradability of a real edge.

## Origin information and estimation

- First known calendar session of each ISO week is the scheduled origin, even
  when the origin snapshot is missing. No rescheduling.
- The reference is a **rolling origin-only 52-calendar-week trailing mean** with
  at least 26 valid prior weekly origins for each feature. Missing observed
  origins are not forward-filled. When fewer than 26 available, the signal is
  undefined, not zero and not a cash position inferred by the strategy.
- Use only observations prior to the decision date for the mean; today's
  observation enters training after today's decision. No future realised
  variance, option return, path availability, target value or validation loss
  is used to fit or rank signals. The estimator can update causally throughout
  exploratory 2022–24 because its specification is fixed before running and
  only uses information previously available. No separate confirmatory claim
  is made about this already-explored period.
- The runner may skip overlapping weekly paths or paths that extend beyond the
  test window; this does not revise historical feature means. Selection depends
  on current-day support and a fixed rule, not later mark availability.
- Snapshot keys must be contained in the independently prepared calendar; each
  origin snapshot's day and consecutive session index must match that calendar.
  No data or signal generation dates outside 2022–24. In particular, 2025 is
  rejected before fitting. Expiry dates may extend beyond 2024; an origin-time
  observation of such a listed contract does not use its later outcomes.

## Feature support

Use only dated verified strikes and lot evidence, identifiable positive EOD
prices and same-expiry independently observed futures marks. At least 12
distinct strikes and five call/put pairs in each usable slice; no substitution
by spot, parity-derived forward or current contract data. Duplicate expiry
slices and duplicate strike-side marks are rejected rather than selected.
Days to actual expiry must reconcile with ACT/365; discount and forward must
be finite and positive. For risk-neutral IV inversion use the existing Black
forward model and observed OTM marks. Same-date IV nodes use at most a 0.04
log-strike bracket and maturity nodes use at most a 45-calendar-day bracket,
with total-variance interpolation and no extrapolation. The skew wing pair
must share the same maturity brackets; near and far ATM may use separate
brackets. Chain coverage is 7–120 calendar days, supporting 30 and 60 day
targets only if an exact observed slice or suitable complete bracket exists.
No fallback to different maturities or thinner strikes when missing. Exact
same-expiry futures linkage is especially restrictive for weekly option chains,
and there may be too few origins with 60-day support or 26 earlier feature
observations to support the calendar strategy. The correct result in this case
is low coverage and an incomplete test, not an invented signal.

## API

```python
from nifty_derivatives.strategy_signals import generate_origin_signals

signals, audit = generate_origin_signals(calendar, snapshots)
# signals[date] contains as_of, variance, and skew / term if defined.
# audit contains every attempted origin, current feature/support, prior mean,
# count and first and last date of the past-only history, availability and reason.
```

This mapping can be supplied to the existing strategy-study package runner.
Do not interpret omitted features as numeric zero. The cash and fixed static
controls remain necessary to separate signal behaviour from exposure returns.
Store the audit privately with historical output under the existing ignored
outputs folder once authorization/data quality are independently established.
Do not alter the fixed lookback/minimum-history policy after observing P&L.
The optional arguments allow clearly labelled synthetic tests or separately
predeclared research variants; the historical primary defaults above must
remain fixed.

## Reproduction

```powershell
python -m unittest discover -s tests -p test_strategy_signals.py -v
```

Synthetic tests cover orientation and units, no maturity extrapolation, no
unverified forward or lot, duplicate chain rejection, absence of future
influence, missing-origin preservation, lookback expiry, calendar validation
and the 2025 firewall.
