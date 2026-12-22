# Research phases and stage gates

**Core:** data reliability → simple benchmarks → constrained SSVI surface → Heston stochastic volatility → independent out-of-sample tests → common-ledger hedge economics → conditional residual strategy. Each phase has an explicit output, pass/fail and user review. Timings are estimates of focused collaborative work, not a guarantee; archive access may dominate.

## Phase 0 — Feasibility (4–8 hours)

Perform DATA_AND_EXECUTION audit. Establish dates, liquidity, contract changes, cost feasibility and counts before selecting filters. Decide EOD vs quote route, classify what can and cannot be claimed, freeze data/source manifest, chronological boundaries and primary tests. Deliver coverage report, sample parser, data dictionary, rights/quality audit. **Gate:** legitimate data, sufficient observations, correct units, documented timestamp limits and no major unresolved alignment issue. Otherwise stop or narrow.

## Phase 1 — Mathematics and baseline (6–10 hours)

Implement forward option pricing, parity, robust IV inversion, Greeks verified by finite differences and QuantLib as independent oracle. Estimate flat ATM vol per expiry from training contracts only, and pre-specified simple log-moneyness practitioner curve as stronger baseline, using comparable weights and eligible samples. Choose price scaling and maturity interpolation before testing. Synthetic test inputs carry explicit labels. Deliver tested baseline library and numerical accuracy report. **Gate:** price/IV round-trip, bounds, parity, limiting cases, Greeks, independent engine comparisons and date conventions pass.

## Phase 2 — Arbitrage-aware surface (8–14 hours)

Build constrained SSVI total variance versus log-forward moneyness and maturity, jointly calibrated on training snapshots. Study the original sufficient constraints, solver choice, fit stability, and checks for butterfly/calendar violations. Compare to simple curve and optionally unconstrained raw SVI only as a diagnostic, not a second competing project. Extract valid implied density and tail/truncation diagnostics. Deliver surface library, tests, residual plots, arbitrage report and sensitivity to bad marks. **Gate:** all analytic constraints satisfied and dense-grid validation passed within numerical tolerance; disclose failed fits and extrapolation.

## Phase 3 — Heston model (8–14 hours)

Implement stable characteristic-function pricing (start with a reliable numerical integrator; optimize only if profiled), constrained parameter bounds, deterministic multi-start, warm-start from preceding eligible day, independent QuantLib validation. Test Feller condition as diagnostic, not a universally necessary empirical restriction; handle numerical issues explicitly. Report calibration time/failed fits, parameter variability and objective sensitivity, then test unseen options. Deliver model, convergence benchmark, parameter diagnostics. **Gate:** correct prices under test cases and independent comparisons, pre-defined convergence status and documented fallback/no-fit outcomes, optima reproducible.

## Phase 4 — Model-risk evaluation (6–12 hours)

Run frozen splits and identical data cohorts. Evaluate (a) held-out strikes in same snapshot, (b) held-out whole expiries where available, (c) next-session conditional repricing with parameters known from previous date, observed new forward and maturity clearly distinguished from a true forecast. True predictive prices require forward forecasts or explicit targets known at signal time; report separately. Compare by moneyness, maturity, liquidity and market stress regime. Cluster confidence intervals by date/expiry where appropriate. Deliver reproducible evaluation, error distribution, uncertainty, no-fit counts and sensitivity. **Gate:** honest out-of-sample test and material effect size; negative/indeterminate results are valid.

## Phase 5 — Economic value of hedging (8–14 hours)

Implement self-financing common-ledger futures hedging of identical option positions and dates. Initial premiums from observations, compare ordinary Black delta, practitioner/model delta, SSVI delta with explicit sticky-strike and sticky-moneyness conventions, Heston delta, unhedged diagnostic. No optimizing hedge frequency using final data. Test lagged delta adjustment only on train/validation if justified. Include turnover, costs, basis, rounding, funding, tail losses. Deliver reproducible hedge ledger, P&L attribution and matched comparison. **Gate:** coherent cash reconciliation, no look-ahead, costs/time conventions, meaningful sample. Lower errors with equal/less cost is useful even without positive strategy P&L.

## Phase 6 — Conditional residual opportunity (8–16+ hours)

Only pursue if prior phases and data reveal a pre-specified credible mechanism, sufficient events and executable evidence. Build leave-target-out residuals and test subsequent delta-hedged outcomes, not raw option returns. Use fixed liquidity criteria, neutralization and matched controls, date/expiry dependence, conservative entry/exit and tail/capital constraints. No live trading. Deliver economic report with friction, uncertainty, capacity and failure analysis. If quote history is absent, treat EOD result as hypothesis-generating, do not label as tradeable. **Gate:** positive after-cost excess outcomes with uncertainty, stress robustness and no undue concentration; otherwise report no validated edge.

## Phase 7 — Research publication and engineering cleanup (5–8 hours)

Reproducible commands and environment, concise README, data contract and manifests, experiment registry, unit/integration tests and CI, compact result notebook/figures, final research report (results plus failures and limitations). No dashboard until the question is answered. If Phase 6 is blocked, lead with model risk and hedging. Optional extensions (Bank NIFTY, SABR, intraday, local vol, exotics, deep hedging) require separate hypothesis and gate.

Core phases 0–5 plus final publication: approximately 45–80 focused hours; optional economic strategy phase adds roughly 8–16+ hours. Data access, study time and tool availability create substantial uncertainty. User decisions at every phase gate; do not silently optimize models or relax tests.
