# Phase 7 — economic feasibility and strategy packages

## Status
Implementation and local feature-screen completed; actual market package P&L remains untested. A daily close is not a synchronized executable quote. Do not infer trading returns from feature movement or publish private empirical outputs. No 2025 option input opened.

## Implementation
- Shared integer-lot, multi-leg cash/variation-margin ledger: next-session execution, full target books, netting before fees, explicit costs and funding, daily reconciliation, modeled free-cash and terminal liquidation. No post-expiry settlement, exchange spread-margin offsets or intra-session fill simulation.
- Four frozen packages: near ATM wing-capped variance (unconditional short and conditional signed premium), symmetric same-strike residual butterfly, near put vertical versus call vertical, far versus near straddle. One lot per leg (two at butterfly center). Controls: positive and negative package, cash, observed-IV delta hedge versus unhedged.
- Fixed origin eligibility, near 21–45 and far 46–90 calendar days, target log-moneyness ±5% and wings ±10%, strict support; residual exact contract in 15–90-day support. Select only on origin; missing future mark rejects path, never substitutes. Signal at t, entry at t+1 close, liquidation t+5 close. One-session target cannot be traded after next-close delay. Variance signal band ±0.005 annual variance; residual ±0.001 decimal IV. No optimized threshold. Skew/term flags follow predicted feature direction, not guaranteed Greek exposure; one-lot packages are not vega-matched. Term exposure is particularly vulnerable to gamma/carry and event risk. For residual, positive means rich center.
- Costs zero / illustrative option premium fee 5bp + slippage 10bp; futures notional fee and slippage .5bp each / 3x. Margin scenarios use 20% underlying notional per short option and 15% futures; additive, not exchange margin. Capital scenario 1m. These are assumptions, not actual historical brokerage/taxes/spreads. No annualized return or Sharpe derived from independent episodes.
- Minimum-variance delta shrinkage correction: rolling 252 completed observations, 60 minimum, 1% winsorization, shrinkage n/(n+60), cap ±0.5. Synthetic three-world comparison; per-unit fractional hedge experiment distinct from integer-lot package ledger. It reduces risk only if dependence learned in past remains relevant.
- Local feature diagnostics on cached Phase 6 tables: signed change, strict absolute residual shrink, strong origin threshold dev-only Q75, variance gap and comparisons with unconditional/static controls, equal-date summaries, 4/8/12-week block uncertainty. Scores are not Rupee P&L and feature costs are not executable spreads. Validation already seen.
- Verified-input runner checks reviewed rights for strategy and hedge research, independent exact contract/lot/calendar normalization, separate reviewed origin signal provenance. External origin-only signals must be constructed from qualifying as-of data; the schema cannot independently prove a signal is causal. The runner does not automatically convert unverified Phase 6 feature tables to portfolio signals. No official fee schedule, synchronized quotes, exchange capital/margin or authorized market execution study yet.

## Reproduction
From repository root, with source on PYTHONPATH:
- python scripts/phase7_packages.py (artificial integration fixtures)
- python scripts/phase7_minvar.py (artificial hedge estimator)
- python scripts/phase7_features.py (offline cached local daily-mark features; requires private Phase 6 outputs)
- python -m pytest -q
- python scripts/phase7_packages.py --help (verified mode; no automatic historical source ingestion)
All generated work is in ignored outputs/phase7. Public source only.

## Economic decision
Advance only a fixed candidate with a plausible mechanism, stable incremental after-cost P&L versus same-risk simple exposure, opportunity count, tail risk, and capacity on authorized marks. Actual P&L has not been established. No stacking claims. Net target-book primitives permit shared execution netting; simultaneous allocations, margin offsets, synchronized cost models and a risk-controlled portfolio walk-forward remain future work. Do not use the reserved holdout for threshold tuning.
