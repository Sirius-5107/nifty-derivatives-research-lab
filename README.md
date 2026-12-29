# NIFTY Derivatives Research Lab

**Status: Strategy-discovery study concluded — no validated net options alpha; modelling and research infrastructure retained. 29 December 2026.**

A reproducible quantitative research project investigating whether arbitrage-aware volatility surfaces and stochastic volatility models improve held-out pricing and cost-adjusted hedging of NIFTY 50 index options. A separate, conditional research stream investigates whether independently estimated pricing residuals have predictive economic value after realistic frictions.

## Why this project exists

Indian index option pricing is not unexplored. Published work already compares Black–Scholes, practitioner Black and Heston, and studies volatility premia and smile behavior. Our contribution is an integrated modern, reproducible comparison that separates pricing accuracy, hedge effectiveness and trade economics, respects data availability and does not mistake a fitted implied volatility for a prediction.

**30-second explanation:** An option is a contract that pays based on where NIFTY finishes. Its price reflects uncertainty and demand for risk protection. We estimate that price using a simple Black benchmark, an arbitrage-constrained volatility surface and a stochastic volatility model. We test contracts and dates the models did not see, and simulate how well the models hedge the risk of real options after costs. Only if the data support a tradeable hypothesis do we investigate net risk-adjusted P&L.

**Scope approved:** NIFTY 50 European index options first; daily historical data first; expand to timestamped intraday quotes, Bank NIFTY, exotics or deep hedging only when justified. Public GitHub portfolio repository, now closed as a research study. A candidate 2014–2025 daily option panel has been audited; no performance has been measured. See the Phase 0 report for provenance and remaining checks.

## Questions, in priority order

1. Do model prices generalize to held-out strikes, maturities and future dates?

2. Do the same models produce useful, stable Greeks and lower after-cost delta-hedging error?

3. Can a risk-neutral density be inferred consistently, and how does it differ from realized outcomes?

4. Is there a persistent residual with incremental predictive value that survives execution, costs, funding and tail risk? This is a conditional experiment, not a promised edge.

## Repository map

- README.md — motivation, scope, explanation, reproducibility and results links.

- [docs/EXPLAINER.md](docs/EXPLAINER.md) — first principles, examples and interview discussion.

- [knowledge/BRAIN.md](knowledge/BRAIN.md) — indexed problem-to-reference guide; knowledge cards and research decisions.

- [knowledge/LITERATURE_SURVEY.md](knowledge/LITERATURE_SURVEY.md) — original annotated survey.

- [docs/RESEARCH_PLAN.md](docs/RESEARCH_PLAN.md) — stage gates, hypotheses and execution order.

- [docs/DATA_AND_EXECUTION.md](docs/DATA_AND_EXECUTION.md) — data contract, provenance, quality, frictions.

- [docs/EXPERIMENT_PROTOCOL.md](docs/EXPERIMENT_PROTOCOL.md) — benchmarks, splits, metrics, ledger and evidence requirements.

- [docs/DELIVERABLES_AND_RISKS.md](docs/DELIVERABLES_AND_RISKS.md) — artifacts and limitations.

- [docs/HANDOFF.md](docs/HANDOFF.md) — decision log and next task.

- [docs/WORKFLOW.md](docs/WORKFLOW.md) — collaborating in VS Code, diagrams and plots.

- [docs/PHASE0_AUDIT.md](docs/PHASE0_AUDIT.md) — actual data feasibility findings, source manifest and open gates.

- [docs/PHASE0_INTEGRATION.md](docs/PHASE0_INTEGRATION.md) — recovered options, rate proxies, futures acquisition and joined coverage.

- [docs/PHASE0_CLOSEOUT.md](docs/PHASE0_CLOSEOUT.md) — final feasibility checks and empirical-use blockers.

- [docs/PHASE0_PERMISSIONS.md](docs/PHASE0_PERMISSIONS.md) — source permissions and official academic access request draft.

- [docs/PHASE0_CALENDAR.md](docs/PHASE0_CALENDAR.md) — special sessions and historical contract conventions.

- [docs/PHASE1_BASELINES.md](docs/PHASE1_BASELINES.md) — mathematical pricing engines, IV, Greeks, training-only baselines and synthetic validation.

- [docs/phase1_synthetic_results.json](docs/phase1_synthetic_results.json) — reproducible numerical oracle and synthetic holdout results.

- [docs/PHASE2_SURFACES.md](docs/PHASE2_SURFACES.md) - raw SVI, constrained SSVI, analytic conditions, calibration, density and synthetic holdout comparisons.

- [docs/phase2_synthetic_results.json](docs/phase2_synthetic_results.json) - seven controlled experiments and numerical diagnostics.

- [Synthetic volatility surface figure](docs/figures/phase2_surface.png).

- src/nifty_derivatives/, scripts/ and tests/ — implemented modules and tests; no redistributed market data.

**Final decision:** [Research closeout](docs/FINAL_RESEARCH_CLOSEOUT.md) and [release freeze / reproduction](docs/RESEARCH_FREEZE.md). Active exploration ended after the US replication; no further strategy search planned.

## Exploratory branch: surface model-risk lab

[Phase 2 extension report](docs/PHASE2_EXTENSIONS.md) expands restricted SSVI with variable-exponent SSVI, globally constrained time-varying skew eSSVI, a HiGHS convex normalized call lattice, alternative PyTorch/DE calibration, Numba audit and synthetic jump/event scenarios. This is intentionally isolated; main stays frozen. [Results](docs/phase2_extensions_results.json), [surface figure](docs/figures/phase2_extensions.png), [density comparison](docs/figures/phase2_extension_density.png). No historical market fit.

## Phase 3: dynamic pricing and hedge model risk

[Dynamic models report](docs/PHASE3_DYNAMICS.md), [synthetic results](docs/phase3_synthetic_results.json), [variance-adjusted hedge follow-up](docs/phase3_hedge_projection.json), [figure](docs/figures/phase3_dynamics.png). Heston, Bates, Dupire local-vol PDE, Monte Carlo simulation and common hedge ledger. 64 tests pass; 400 independent QuantLib price comparisons. Matched-truth pricing recovery but ordinary dynamic deltas underperform Black on synthetic Heston/Bates paths. An oracle variance-adjusted hedge improves synthetic Heston risk, but latent variance is not observable and the frozen-state version lacks robust advantage. No historical NIFTY model results in the Phase 3 deliverables or economic edge claim.

## Phase 4: empirical evaluation and hedge accounting

[Methods and reproduction](docs/PHASE4_METHODS.md). Daily chain adapters, grouped strike/expiry holdouts, prior-session conditional repricing, causal physical-variance forecasts, paired time-block inference and an explicit next-session futures cash ledger. Private exploratory market outputs are intentionally not tracked. No real-market hedge P&L, executable returns or economic edge established.

## Phase 5: matched hedging study

[Methods and reproduction](docs/PHASE5_METHODS.md), [dated contract metadata](docs/PHASE5_CONTRACT_METADATA.md), [economic research roadmap](docs/PHASE5_EDGE_ROADMAP.md). Model-specific futures delta conventions, deterministic pre-expiry cohort, explicit multiplier evidence, paired cost and risk accounting, holdout firewall, and a synthetic end-to-end integration run. Historical hedge performance remains pending source-use confirmation and exact-contract metadata; executable outcomes further require credible quote and cost data.

## Phase 6: predictive information

[Protocol](docs/PHASE6_PROTOCOL.md). Independent weekly variance, held-strike residual and constant-maturity skew/term forecasts, development-only calibration, comparable decision calendar and paired inference. Private exploratory results are not public; no trading performance is claimed. Portfolio combination is a later experiment contingent on individual strategy feasibility and risk accounting.

## Phase 7: economic feasibility and multi-leg strategy infrastructure

[Methods and reproduction](docs/PHASE7_METHODS.md). Shared option/futures portfolio ledger, lag-trained minimum-variance hedge correction, fixed wing-capped variance, residual butterfly, skew and term packages with matched controls and cost scenarios. Synthetic accounting validated; private predictive feature screens remain non-trading evidence. No empirical strategy P&L, executable alpha or portfolio stacking result is claimed.

## Phase 8: broader hypotheses and execution feasibility

[Methods](docs/PHASE8_METHODS.md) and [order-flow/dispersion methods](docs/PHASE8_FLOW_DISPERSION.md). Delayed residual and other cached-feature diagnostics (private), quote arbitrage/event variance/flow/dispersion synthetic tests, and four-sleeve shared accounting comparison. Source-only offline regression suite. Real market strategy P&L remains untested; no edge or executable fill is asserted.

## Phase 9A: historical cost and execution feasibility

[Methods and reproduction](docs/PHASE9_METHODS.md), [historical charges](docs/PHASE9_COSTS.md), [contract and calendar evidence](docs/PHASE9_METADATA.md), [origin-only signals](docs/PHASE9_SIGNALS.md). Dated fees, explicit capital/margin and friction sensitivity, independent controls and exact-contract evidence gates. A public-notice-derived candidate calendar is available for review, not an exchange-certified input. Offline synthetic integration passed; no historical strategy profitability claimed. Data access and exact metadata remain conditional.

## Phase 10: exploration beyond daily options

[Hypothesis catalog](docs/PHASE10_HYPOTHESIS_CATALOG.md) and [methods](docs/PHASE10_METHODS.md). A separate public research minute-bar archive (2017–20, CC0 at the record, checksums verified) enables intraday mark diagnostics. Broader futures, volatility-surface and delayed-residual screens completed; no robust incremental edge established. Multi-leg day/night option mark evaluation subsequently completed in the user-local environment; no candidate passed all simultaneous control comparisons. New regression validation remains incomplete. No 2025 access, no execution or confirmed return claim.

## Phase 11: final cross-market replication

[Protocol](docs/PHASE11_CROSS_MARKET_PROTOCOL.md) and [final research closeout](docs/FINAL_RESEARCH_CLOSEOUT.md). SPY and QQQ fixed candidate replication completed; no adjusted survivor. Matched ETF comparisons and approximate delta attribution do not establish incremental options alpha. Market-derived outcomes remain local. Active strategy research closed rather than continue tuning.
