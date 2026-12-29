# Phase 6 — predictive information study

## Research design (fixed before Phase 6 results)

The user approved equal-priority investigation of three families: volatility premium, cross-strike relative value, and skew/term structure. This phase evaluates **predictive information in daily marks**, not historical trades, option P&L, executable returns or investment recommendations. Existing candidate inputs are analyzed privately at the user's direction. Data-use rights are unresolved; no new acquisition or publication of market-derived outputs. Historical hedge P&L is separately blocked by source-use and independently verified contract metadata.

### Shared calendar and evaluation

- Reuse Phase 4's known-session union (spot, options, known gaps). It is a lower bound on the true exchange calendar, not an exchange certificate. The first known session of each ISO week is the primary decision slot; do not move the slot when data are missing. Daily or horizon alternatives, if produced, are secondary diagnostics.
- Development: 2014–2021. Exploratory validation: 2022–2024. Reject target windows crossing a split or the end of validation; never open 2025 option files. Validation has already been explored in Phase 4 and is not an untouched holdout.
- Time-known inputs only. Each signal has a fixed information date and future target date; mark completeness at target is an outcome eligibility condition, never an input signal. No missing-session price interpolation or future-based replacement of a selected contract. Term interpolation uses a single as-of snapshot only and stays inside support.
- Evaluate on common support against simple controls, preserving no-fit/attrition. Count decision dates separately from contract rows. Aggregate errors by decision date; use contiguous weekly block intervals to reflect serial dependence and overlapping horizons. Multiple families/horizons are exploratory; do not treat nominal confidence intervals as multiplicity-adjusted confirmatory tests.

| Family | Primary outcome | Baselines and incremental question |
|---|---|---|
| Volatility | Mean squared forward spot return across 20 known sessions | EWMA and approximately horizon-matched ATM implied variance; does a development-only implied/physical variance combination improve QLIKE and RMSE? |
| Strike residual | Same-contract residual at five known sessions, estimated independently on both dates | Persistence and zero residual; test development-trained conditional residual estimate and sign/convergence; grouped strike holdout, independent forward and support/vega checks. |
| Skew and term | Change in fixed-moneyness/constant-maturity surface features after five known sessions | Persistence and development mean; fixed development-trained conditional forecast. Constant-maturity changes are not executable calendar-spread returns. |

### Decision rules

The primary question is incremental predictive value relative to the stronger relevant simple control on paired support. Compare magnitude, direction, coverage, yearly stability and uncertainty. A signal that merely forecasts a mechanically mean-reverting fitted residual but does not survive independent surface/mark controls is not evidence of a tradable opportunity. A promising exploratory prediction must be independently retested before moving to a separately frozen execution study. Do not search new thresholds, horizons or combinations to rescue negative results. A fixed candidate with weak or contradictory evidence remains exploratory or is rejected. No final 2025 run in this phase.

### Portfolio combination, deferred

The user wants a combined-strategy experiment after individual economic experiments. Compare stand-alone arms, equal allocated risk/capital and a past-data-only risk-limited combination with shared cash and netted futures exposure, joint margin/costs, Greek limits, tail stress, concentration and dependency. Prediction scores and overlapping mark observations cannot be added to make a P&L series. No portfolio stacking until individual strategies and common executable cash accounting exist.

Private outputs live under `outputs/phase6/` (ignored). Public code and generic methodology only; no empirical statistics, fitted parameters, historical marks or derived report will be published until source terms are resolved.

### Implementation and reproduction

Weekly shape: `python scripts/phase6_shape.py`; residual: `python scripts/phase6_residual.py`. The completed variance experiment uses `python scripts/phase6_variance_cached.py` after shape: 30-calendar-day ATM IV (rough 20-session match), precomputed local feature tables only, no raw-chain scan, socket attempts denied. The planned fresh-chain/daily secondary runner `scripts/phase6_variance.py` is implemented but did not complete; do not represent its output as tested historical evidence. A development-only calibrated-IV diagnostic was added after the initial weekly comparison to distinguish IV calibration from incremental physical forecast information. It is not a new confirmatory arm; original comparisons retained. `python scripts/phase6_audit.py` checks the common weekly decision/target dates and reports coverage, then `python -m unittest discover -s tests -q`. Use single-thread BLAS/OMP for repeatability. All actual results are in ignored `outputs/phase6/`.
