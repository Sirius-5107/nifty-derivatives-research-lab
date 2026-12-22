# Work products and failure modes

## Deliverables

1. Research brain: annotated citations and targeted retrieval map, notes updated when reading/replicating.

2. Data feasibility and quality report: actual dates, contracts, volume, missingness, stale marks, parity, source rights, effective sample, quote route.

3. Tested pricing library: Black, practitioner volatility fit, constrained SSVI and Heston; deterministic config and numeric oracle tests.

4. Surface diagnostics: strike/maturity holdouts, arbitrage and residual plot matrices, density diagnostics and extrapolation disclaimer.

5. Walk-forward research report: common sample, matched model comparison, confidence intervals, failure counts, timing and limitations.

6. Hedge simulator and audit ledger: option and futures positions, capital/funding, costs, P&L reconciliation, paired metrics and stress tests.

7. Conditional signal investigation: independent residual hypothesis, controls, capacity and risk-adjusted net outcomes, including negative results or explicit data-blocked status.

8. Final public repo: README, reproducibility guide, environment/configs, data manifests/schema, tests/CI, final study and research decision log. No proprietary raw data, credentials, or unsupported claims.

## Risk register

- **Critical — unavailable data rights/history:** verify authorization, sample archive and costs before modelling; EOD route narrows claims, insufficient route stops. Do not purchase without approval.

- **Critical — misleading EOD execution:** distinguish settlement and last trades, no fabricated spreads, lag assumptions, only quote-backed economic claims.

- **Critical — look-ahead and leakage:** time-indexed data availability, held-out calls/puts grouped, walk-forward estimation, purge cross-boundary overlapping outcomes, chronological final freeze and tests.

- **High — short-dated sensitivity/stale marks:** record liquidity and time-to-expiry, flag near-zero vegas and data quality, report coverage loss and segment results.

- **High — cross-expiry/forward basis and contract changes:** historically versioned specifications, rate/time sources, parity forward estimation on training marks, explicit rounding/rollover.

- **High — Heston instability:** stable formulation, multiple starts, fixed bounds, convergence reporting, price and parameter sensitivity, independent engine and fair runtime budget.

- **High — SSVI arbitrage/sparse strikes:** analytic conditions, dense grid, flag repair vs observation; mark extrapolation and avoid unsupported tail conclusions.

- **High — no real-world edge:** cost and hedge study remain valid if alpha fails, report null, do not fish for a profitable combination. Stop if events/power/market access are inadequate.

- **High — volatility/short-gamma tail losses:** separate risk premium from mispricing; scenario stress and tail metrics, margins and capital, no unhedged short proposal.

- **Medium — scope creep:** no rough volatility, RL, event forecasting, intraday, exotics, Bank NIFTY or C++ rewrite until core evidence supports a question.

- **Medium — code quality:** small pure numerical core, named abstractions only when reused, independent unit and integration tests, lint/CI, fixed seeds, no empty folders or unused files.

- **Medium — overclaiming CV impact:** describe scope, observation counts, verified error/bias reductions and limitations only after results. Pricing is not proof of alpha. A thoughtful null is preferable to fictitious profitability.

## Definition of success

Scientific: clean dataset lineage; independently evaluated math; genuine unseen comparisons and uncertainty; evidence of model-generated no-arbitrage consistency; fully reconciled hedge accounting. Economic: measurable hedge-risk/cost improvements, and only if data permit, significant realistic residual signal economics. Recruiting: defend mathematical assumptions, calibration, numerical validation, statistical design and at least one result or credible null; no claim of being first in India. Portfolio quality comes from what was actually built and evidenced, not the number of models.
