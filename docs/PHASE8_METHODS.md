# Phase 8 — economic breadth, delay and joint execution

## Objective
Investigate the broad E1–E10 roadmap and H3 hedge efficiency, not maximize attractive in-sample results. Phase 7 fixed package comparisons and Phase 8 experiments are exploratory. No final holdout access. Historical trading P&L remains blocked pending independently verified source permission, actual contract metadata and cost/execution inputs. Do not claim these are backtested returns.

## New work
- **Delay falsification (E3):** exact same origin key and contract intersection across t+1, t+5 and t+10 cached residual tables; freeze direction at t, compare residual change from t+1 to t+h versus naive t-to-h, same support. Development-only absolute residual Q75. Five-session horizon is not five sessions of post-entry exposure. Re-fit reference differs by endpoint.
- **Risk prediction (E10 adjacent):** forecast a high realized-variance event defined by dev Q75 with logistic ridge (fixed L2), compare unconditional frequency, ATM IV, ATM+EWMA and ATM+EWMA+skew/term. ATM IV change ridge conditional on shape compared to persistence/own-level mean reversion. Brier/log-loss and RMSE, common dates, 4/8/12-week moving blocks. Cached data does not contain density features or signed physical downside label; true E10 remains untested.
- **E6 event:** synthetic scheduled event windows matched on known event-time information, non-event placebo, annual incremental variance proxy with verified chronology; not actual event trades.
- **E7 arbitrage:** synchronized quote, depth and no-arbitrage payoff bound, costs and financing; deliberately injected mid-only and rich-center synthetic cases, stale and no-depth controls. Requires actual executable package quotes, settlement costs and fill feasibility.
- **E8 flow:** lagged imbalance forecast, taker vs queue-aware passive fill proxy under narrow/wide/no-prediction synthetic worlds. See [flow/dispersion methods](PHASE8_FLOW_DISPERSION.md).
- **E9 dispersion:** weighted covariance identity, implied vs realized correlation and fixed long/short/conditional synthetic variance exposure; crisis shock and cost scenarios. Not an option basket backtest.
- **Stacking:** identical signed integer-lot sleeve targets from all four Phase 7 packages, same dates, cost netting only. Compare separate cash accounts to shared cash; same gross exposure and separately rounded futures targets, explicit margin/free-cash scenarios. 32 independently reset artificial six-session blocks in each of three worlds, zero / illustrative / 3x costs. No annualization or portfolio return from resetting capital. Scenario-generated signals and artificial smiles are not empirical evidence and may violate static no-arbitrage. Joint margin reserve is a scenario, not exchange SPAN.
- **Offline regression:** source-only temporary workspace plus optional local installed QuantLib dependency path; no private data, outputs, credentials, git history or market samples copied, pytest plugin auto-load disabled, Python network and process audit guard, protected data path guard. This addresses the earlier full-suite risk. Not an OS-level guarantee against native extension behavior, so no private data is present.

## Reproduction
Run from repo root:
- python scripts/run_offline_tests.py
- python scripts/phase8_quote_event.py
- python scripts/phase8_flow_dispersion.py
- python scripts/phase8_stack.py
- python scripts/phase8_extra_features.py (local cached derived tables only, not public)
All output in ignored outputs/phase8.

## Decision ladder
1. Evaluate post-delay gross economic opportunity before tuning signals.
2. Establish qualified local contract inputs and realistic spreads/fees/margin. Daily closes are descriptive mark sensitivities, not fills.
3. Compare unconditional variance, simple skew and term mean-reversion, large independent residuals against their respective controls on fixed dates. No extra conditional filtering unless incremental effect survives.
4. Freeze common capital/tail/turnover/cost stress gates before any final evaluation, reject weak strategies, optionally stack surviving individual sleeves.
5. E6/E7/E8/E9/E10 require distinct inputs; don't create guessed order flow, implied correlation, event labels or physical density from inadequate daily marks.
6. Keep 2025 sealed. Statistical screens on 2022–24 have already been inspected; multiple comparisons and exploratory tuning limit inference. Non-trading feature proxy values are not economic return estimates.

Regression result: **201 passed, 37 subtests passed, zero skips and failures**, including independent QuantLib numerical oracles, in 43.23 seconds. The source-only runner exited successfully.
