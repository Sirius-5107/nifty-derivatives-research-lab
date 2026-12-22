# Research knowledge base

The [original annotated literature and project survey](LITERATURE_SURVEY.md) contains 31 core papers, six additional readings and 13 GitHub references. It is the full bibliography for this project. Survey evidence is abstracts, accessible paper sections and repository documentation/structure, not complete close reading or reproduced results; direct Google Scholar was unavailable, some SSRN pages were blocked. The research brain below is a task-indexed synthesis: retrieve original papers before implementing their method or stating their empirical results.

## Problem → paper → concrete use

**B01 — Pricing and IV**

- [Black & Scholes (1973)](https://doi.org/10.1086/260062), survey #15: replication and no-arbitrage foundations. Implement forward Black prices, derivatives, bounds, put-call parity, and bracketed IV inversion. Prove IV price round-trip; do not label it independent accuracy.

- [Dumas, Fleming & Whaley (1998)](https://www.nber.org/papers/w5500), #18: practitioner deterministic implied-vol functions. Build an intentionally simple benchmark with pre-specified complexity. Do not assume Heston beats a practitioner smile.

- [Jain, Varma & Agarwalla (2019)](https://doi.org/10.1002/fut.21971), #8; [Singh & Kumar (2024)](https://doi.org/10.1057/s41260-024-00348-1), #10: local evidence for simple models and liquidity effects. Compare identical held-out cohorts by maturity and moneyness.

**B02 — Surface arbitrage and dirty observations**

- [Gatheral & Jacquier (2014)](https://ssrn.com/abstract=2033323), #21: static arbitrage-free SVI/SSVI; implement the precise sufficient conditions from the paper, document assumptions, use dense strike/maturity checks and price convexity. Do not assume an unconstrained per-expiry SVI fit is arbitrage-free.

- [Fengler (2009)](https://doi.org/10.1080/14697680802595585), #20: smoothing under arbitrage constraints; optional nonparametric comparator or troubleshooting.

- [Cohen, Reisinger & Wang (2020)](https://arxiv.org/abs/2008.09454), #24: detect/repair inconsistent option prices. When true quotes exist, quantify minimal violations within bid/ask; with EOD prices, flag or use transparently hypothetical sensitivity bands, never invent historical quotes.

- [Cohort et al. (2018)](https://arxiv.org/abs/1804.04924): consistent interpolation of SSVI slices. Consult when maturity constraints fail.

- [Vipul (2008)](https://ideas.repec.org/a/wly/jfutmk/v28y2008i9p889-910.html), #2: Indian parity and synchronous transactions; forward consistency audit, no false EOD arbitrage claim.

**B03 — Stochastic volatility and numerical stability**

- [Heston (1993)](https://doi.org/10.1093/rfs/6.2.327), #16: risk-neutral variance dynamics and Fourier pricing. Check limit as deterministic variance approaches the Black case; verify parity and integration convergence.

- [Cui, del Baño Rollin & Germano (2017)](https://arxiv.org/abs/1511.08718), #22: stable characteristic function and faster calibration; inspect flat objective valleys and parameter identifiability, multi-start stability, Jacobian conditioning and parameter trajectories.

- [Fang & Oosterlee (2008)](https://doi.org/10.1137/080718061), #23: COS method; optional independent integration benchmark.

- [Hagan et al. (2002)](https://www.maths.univ-evry.fr/pages_perso/crepey/Equities/SABR.pdf), #17: alternative smile model, only if core benchmarks establish a need.

- [Singh (2013)](https://doi.org/10.5539/ijef.v5n2p141), #4 and [Singh & Pachori (2013)](https://doi.org/10.1177/0256090920130204), #5: Indian precedent for stochastic volatility pricing. Merely repeating Heston calibration is insufficient.

**B04 — Evaluation and hedge decisions**

- [Bakshi, Cao & Chen (1997)](https://ssrn.com/abstract=9296), #19: separate parameter stability, held-out pricing and hedging. Primary empirical blueprint.

- [Hull & White (2017)](https://ssrn.com/abstract=2658343), #26: minimum-variance delta accounting for IV/spot comovement. Candidate lagged-data hedge comparator after ordinary delta passes.

- [Nandan & Agrawal (2016)](https://doi.org/10.1177/0973801015625390), #6: benchmark choice and India; discrepancy is not necessarily tradable.

- [Dash (2019)](https://doi.org/10.1142/S2424786319500282), #9: local surface evidence; investigate parity and construction before separately fitting calls and puts.

**B05 — Distributions and economic hypotheses**

- [Breeden & Litzenberger (1978)](https://www.gsb.stanford.edu/faculty-research/working-papers/prices-state-contingent-claims-implicit-option-prices), #25: risk-neutral density from call curvature. Positivity, integral, first moment, tail bounds.

- [Varma (2002)](https://www.iima.ac.in/publication/mispricing-volatility-theindian-index-options-market), #1: India-specific smile and risk-neutral distribution precedent. Do not extrapolate early-market estimates to today.

- [Carr & Wu (2009)](https://ssrn.com/abstract=1359527), #28; [Bakshi & Kapadia (2003)](https://doi.org/10.1093/rfs/hhg002), #27: variance risk premium and delta-hedged gains; horizon matching and risk compensation.

- [Garg & Vipul (2015)](https://doi.org/10.1002/fut.21680), #7: India and friction erosion, essential before strategy tests.

- [Bollen & Whaley (2004)](https://ssrn.com/abstract=319261), #29; [Gârleanu, Pedersen & Poteshman](https://www.nber.org/papers/w11843), #30: demand pressure and intermediary risk mechanism; daily volume/OI do not identify signed flow.

- Survey #12–14 (Patra, Pillai, Angarkhe): recent Indian working-paper directions on forecasting, costs, variance premium and tails. Treat as hypotheses to replicate, not proof; do not build premia strategy until actual data qualify.

- [Bühler et al. (2019)](https://ssrn.com/abstract=3355706), #31: deep hedging under frictions, extension only. Model-simulated profits are not market validation.

## Reference repositories — when stuck

- [QuantLib](https://github.com/lballabio/QuantLib): independent pricing and Greeks oracle, date/day-count conventions; compare numeric outputs rather than wrapping its API as a project.

- [fypy](https://github.com/jkirkby3/fypy) and [StochVolModels](https://github.com/ArturSepp/StochVolModels): characteristic functions, Fourier methods, calibration objectives, chain schemas and test organization.

- [pysvi](https://github.com/marwinsteiner/pysvi), [SVI-Volatility-Surface-Calibration](https://github.com/wangys96/SVI-Volatility-Surface-Calibration), [SSVI slice interpolation](https://github.com/Theo-Sullivan/Arbitrage-free-interpolation-of-SSVI-slices): constraints and forward estimation; independently verify assumptions.

- [heston-model-calibration](https://github.com/drmshoaib/heston-model-calibration): multistart and synthetic parameter diagnostics.

- [PFHedge](https://github.com/pfnet-research/pfhedge): hedge objectives and costs; later simulation comparison.

- [NSE-FNO-Data-bank](https://github.com/SantoshSrinivas79/NSE-FNO-Data-bank), [IndexVol](https://github.com/nesarw/IndexVol): historic file format and ingestion precedents; NSE remains authoritative.

- [nifty-iv-event-vol-tracker](https://github.com/kfinance/nifty-iv-event-vol-tracker): event design and placebo pitfalls; verify claimed trading vs calendar days and real vs synthetic files.

- [stochastic-vol-desk](https://github.com/prem24-29/stochastic-vol-desk): direct competing NIFTY dashboard; reason to emphasize unseen evaluation, not model zoo.

- [exotic-derivatives-pricing-engine](https://github.com/siddhantsingh-1/exotic-derivatives-pricing-engine): convergence tests and C++ engineering when vanilla foundation is complete.

These are reference projects, not a permission to reproduce their code, interfaces or results. Review licenses before adopting any dependency. None were independently executed in the survey.

## Ongoing knowledge-card format

For each paper actually studied, add: ID, citation/DOI, problem, assumptions, equation/algorithm in our own words, source section, implementation location, validation test, counterexample/limitations, and status (screened/read/replicated). Record failed approaches and relevant experiment IDs. Before changing models, consult the matching problem above and document why it solves a measured failure. Never store copyrighted papers or proprietary data in the public repository; store citations and original notes.
