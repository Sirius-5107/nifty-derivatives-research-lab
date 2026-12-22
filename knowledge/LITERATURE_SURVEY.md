# Indian options pricing and derivatives: literature and project survey
**Research date:** 21 December 2026  
**Scope:** 31 distinct papers and 13 public GitHub repositories. Literature discovery only; no code, signals, market data downloads, or backtests initiated.

## Executive conclusion
Do not make a generic Black–Scholes calculator, a dashboard that fits today's option chain, or a model zoo comparing in-sample RMSE. A strong project would test whether modern, arbitrage-aware pricing and hedging models produce better *held-out prices, robust Greeks and lower cost-adjusted hedging error* on Indian index options. A separate economic test can examine whether a persistent residual predicts subsequently executable, risk-adjusted P&L. Neither pricing accuracy nor a positive raw volatility premium establishes arbitrage.

India already has considerable research on deterministic/stochastic pricing, implied volatility surfaces, put-call parity and volatility risk premia. It is not correct to claim that no Indian options pricing models exist. The promising contribution is a reproducible, modern comparison of model robustness, realistic hedge economics, and market-specific features, with recent data and a clear question. This is a candidate research gap, not an exhaustive novelty claim.

### Search and evidence limitations
Searches covered SSRN, GitHub, scholarly Web indexes, journal/publisher pages, university repositories and scholarly author bibliographies. Direct Google Scholar results were inaccessible through the search tool, and several SSRN direct pages were blocked after indexed abstracts were retrieved. I used publisher/institution records where available. This is an annotated screening of abstracts, accessible sections/full text and README/repository structures, not a claim that every paper was read cover to cover or the repositories executed. Recent SSRN papers are working papers, not peer-reviewed proof. All reported numerical findings from the literature are the original authors' claims, not independently reproduced results.

## A. India-specific literature (14 papers)

| # | Citation / source | Contribution and research use | Important limitation |
|---|---|---|---|
| 1 | J. R. Varma (2002), [Mispricing of Volatility in the Indian Index Options Market](https://www.iima.ac.in/publication/mispricing-volatility-theindian-index-options-market), IIMA working paper | Uses index futures and option smiles to infer risk-neutral densities; reports volatility underpricing in the nascent market. Motives: forward construction, tail probabilities. | Early market, working paper; risk-neutral and realized distributions are not equivalent. |
| 2 | Vipul (2008), [Cross-market efficiency in the Indian derivatives market: A test of put-call parity](https://ideas.repec.org/a/wly/jfutmk/v28y2008i9p889-910.html), J Futures Markets | Time-stamped transactions reveal temporary violations of put-call-index and futures parity; cash shorting constraints explain some. Design a parity and synchronous quote audit. | Old data; rapid disappearance makes a closing-price arbitrage claim invalid. |
| 3 | Narayanamurthy & Sehgal (2009), [Tests of Pricing Efficiency of the Indian Index Options Market](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2284731), IJBS | Compares historical and weighted implied volatility for 2004–05 NIFTY options; historical-volatility pricing consistent with efficiency under trading asymmetry. | Older sample and benchmark; no modern forward or quote validation. |
| 4 | V. K. Singh (2013), [Empirical Performance of Option Pricing Models: Evidence from India](https://doi.org/10.5539/ijef.v5n2p141), IJEF | Daily re-estimation and out-of-sample tests across moneyness/maturity; practitioner BS and Heston reported smaller valuation errors than several alternatives. | A direct precedent: merely calibrating Heston to NIFTY is not new. |
| 5 | Singh & Pachori (2013), [A Kaleidoscopic Study of Pricing Performance of Stochastic Volatility Option Pricing Models](https://doi.org/10.1177/0256090920130204), Vikalpa | Compares Hull–White, Heston, Heston–Nandi GARCH and BS over 2008; Heston reported best pricing. | Crisis-only sample; percentage price errors can overweight tiny premiums. |
| 6 | Nandan & Agrawal (2016), [Pricing Efficiency in CNX Nifty Index Options Using the Black–Scholes Model](https://doi.org/10.1177/0973801015625390) | Compares historical variance, IV, VIX and EGARCH estimates; reports pricing discrepancies. | Model error is not an executable mispricing; separate calibration and test targets. |
| 7 | Garg & Vipul (2015), [Volatility Risk Premium in Indian Options Prices](https://doi.org/10.1002/fut.21680), J Futures Markets | Realized-vol forecasts versus model-free IV; finds significant volatility premium, substantially eroded by trading costs. | Essential warning against assuming variance premium is free alpha. |
| 8 | Jain, Varma & Agarwalla (2019), [Indian equity options: Smile, risk premiums, and efficiency](https://doi.org/10.1002/fut.21971), J Futures Markets | Simple smile-adjusted Black model fits well; IV adds volatility forecast information; single-stock premium relatively high. | Competing parsimonious baseline, not proof universal efficiency. |
| 9 | Mihir Dash (2019), [Modeling of Implied Volatility Surfaces of Nifty Index Options](https://doi.org/10.1142/S2424786319500282) | Cross-sectional moneyness/maturity models indicate distinct call and put surface behavior. | Separate call/put fits may be affected by parity/quotes; investigate joint pricing constraints. |
| 10 | Singh & Kumar (2024), [Effectiveness of deterministic option pricing models: new evidence from Nifty and Bank Nifty Index options](https://doi.org/10.1057/s41260-024-00348-1), J Asset Management | 2009–2020 analysis: BS and practitioner BS often competitive with other deterministic models; liquidity matters. | Closing-price limitations and an older sample; no proof complex models are superior. |
| 11 | Chakrabarti & Kotha (2021), [Single Stock Options and Systematic Volatility Risk: Evidence from India](https://ssrn.com/abstract=3905376), working paper | Finds priced systematic volatility risk associated with tail-hedging demand and liquidity. | Adds cross-sectional direction, but single-stock contract/settlement and liquidity complications. |
| 12 | Moumita Patra (2025), [Volatility Modelling for Indian Markets](https://ssrn.com/abstract=5748922), working paper | Forecasts 30-day NIFTY realized variance, compares linear and feed-forward models, with ATM and skew inputs. | Direct precedent for generic IV forecasting/ML; avoid a duplicate project. |
| 13 | Sumin Pillai (2026), [Trading the Volatility Risk Premium on Nifty 50: Strategy Backtest with Realistic Frictions](https://ssrn.com/abstract=6876580), working paper | Tests four volatility-selling strategy types over 119 monthly cycles, including a futures-hedged variant and friction assumptions. | Author cost assumptions and period require verification; not a recommendation to sell options. |
| 14 | Ashish Angarkhe (2026), [The Variance Risk Premium in NIFTY Index Options: Smaller than It Looks, Priced in the Wings, and Paid for Tail Risk](https://ssrn.com/abstract=7733420), working paper | Horizon-matches VIX/realized volatility and studies weekly ATM IV; reports overnight variance and tail wings materially affect premium estimates. | Recent unreviewed working paper; do not rely on numerical claims without replication. |

## B. Mathematical models, surfaces and numerical methods (10 papers)

| # | Citation / source | Core idea and project implication |
|---|---|---|
| 15 | Black & Scholes (1973), [The Pricing of Options and Corporate Liabilities](https://doi.org/10.1086/260062) | No-arbitrage replication yields the benchmark formula. Implement Black-76 forward-based equivalent and verify parity, bounds and Greeks; an option's own inverted IV is not an independent prediction. |
| 16 | Heston (1993), [A Closed-Form Solution for Options with Stochastic Volatility](https://doi.org/10.1093/rfs/6.2.327) | Correlated stochastic spot and mean-reverting variance generate skew; price via characteristic function. Test limiting cases and numerical integration. |
| 17 | Hagan, Kumar, Lesniewski & Woodward (2002), [Managing Smile Risk](https://www.maths.univ-evry.fr/pages_perso/crepey/Equities/SABR.pdf) | SABR stochastic volatility offers a practical implied-volatility approximation and smile dynamics. Optional benchmark; approximation can fail at extremes. |
| 18 | Dumas, Fleming & Whaley (1998; working paper 1996), [Implied Volatility Functions: Empirical Tests](https://www.nber.org/papers/w5500) | Deterministic volatility modelling motivates comparison against simple implied-volatility functions. Empirical valuation and hedging tests matter more than exact contemporaneous fit. |
| 19 | Bakshi, Cao & Chen (1997), [Empirical Performance of Alternative Option Pricing Models](https://ssrn.com/abstract=9296) | Distinguishes consistency of inferred parameters, unseen pricing errors and hedging; reports stochastic volatility plus jumps helpful for pricing while volatility alone best for hedging in their sample. Our primary evaluation blueprint. |
| 20 | Fengler (2009), [Arbitrage-free smoothing of the implied volatility surface](https://doi.org/10.1080/14697680802595585) | Constrained spline smoothing avoids economically invalid surfaces and misleading Greeks. A simple alternate surface/repair baseline. |
| 21 | Gatheral & Jacquier (2014), [Arbitrage-Free SVI Volatility Surfaces](https://ssrn.com/abstract=2033323) | Explicit static-arbitrage-free parameterization for implied total variance. Use constrained SSVI as functional surface benchmark; raw per-expiry SVI alone is not enough. |
| 22 | Cui, del Baño Rollin & Germano (2017), [Full and fast calibration of the Heston stochastic volatility model](https://arxiv.org/abs/1511.08718) | Stable characteristic function, analytic parameter gradients, efficient nonlinear least squares; flat objective valleys motivate parameter stability and sensitivity analysis. |
| 23 | Fang & Oosterlee (2008), [A Novel Pricing Method for European Options Based on Fourier-Cosine Series Expansions](https://doi.org/10.1137/080718061) | Efficient COS pricing across strikes from characteristic functions; optional numerical benchmark versus quadrature and QuantLib. |
| 24 | Cohen, Reisinger & Wang (2020 preprint), [Detecting and repairing arbitrage in traded option prices](https://arxiv.org/abs/2008.09454) | Linear-programming repair with minimal price changes constrained by bid/ask; test how quote quality affects fit and numerical stability. If only daily closes exist, use flags/exclusions or explicitly hypothetical tolerances instead of inventing quotes. |

## C. Hedging, market structure, risk pricing and frontier extensions (7 papers)

| # | Citation / source | Core idea and research use |
|---|---|---|
| 25 | Breeden & Litzenberger (1978), [Prices of State-Contingent Claims Implicit in Option Prices](https://www.gsb.stanford.edu/faculty-research/working-papers/prices-state-contingent-claims-implicit-option-prices) | Call-price curvature identifies discounted risk-neutral density; nonnegative density is a static consistency check, not a physical probability forecast. |
| 26 | Hull & White (2017), [Optimal Delta Hedging for Options](https://ssrn.com/abstract=2658343) | Minimum-variance delta adjusts the ordinary BSM delta for spot/IV co-movements; authors find useful gains over alternative hedges. Train the adjustment from lagged dates and test against ordinary BSM delta. |
| 27 | Bakshi & Kapadia (2003), [Delta-Hedged Gains and the Negative Market Volatility Risk Premium](https://doi.org/10.1093/rfs/hhg002) | Delta-hedged P&L offers a test of priced volatility risk; jumps and model assumptions matter. A negative/positive mean does not imply riskless profit. |
| 28 | Carr & Wu (2009), [Variance Risk Premiums](https://ssrn.com/abstract=1359527) | Option strips approximate risk-neutral expected variance; compare to subsequent realized variance on matched horizons. Use a clear sign convention and test economically distinct exposures. |
| 29 | Bollen & Whaley (2004), [Does Net Buying Pressure Affect the Shape of Implied Volatility Functions?](https://ssrn.com/abstract=319261) | Order-flow demand relates to smile movements; plausible economic mechanism for dislocations. Requires signed order flow, not daily gross volume or OI as a substitute. |
| 30 | Gârleanu, Pedersen & Poteshman (2005 working paper; later journal), [Demand-Based Option Pricing](https://www.nber.org/papers/w11843) | Unhedgeable risk and intermediary constraints make contract demand affect price; motivate cross-strike relative value rather than assuming every residual mean reverts. |
| 31 | Bühler et al. (2019), [Deep Hedging: Hedging Derivatives Under Generic Market Frictions Using Reinforcement Learning](https://ssrn.com/abstract=3355706) | Hedge optimization with transaction costs and risk measure; optional only after clear vanilla benchmarks. Beware simulated-path overfitting and mismatch with real market frictions. |

### Additional reading (beyond the 31)
- [Bayer, Friz & Gatheral, Pricing Under Rough Volatility (2016)](https://ssrn.com/abstract=2554754): rough Bergomi model; difficult Monte Carlo calibration, potentially useful for short maturity skew but premature without verified data.
- [Andreasen & Huge, Volatility Interpolation (2010 working paper)](https://ssrn.com/abstract=1694972): implicit finite differences to interpolate discrete option prices consistently.
- [Cohort et al., Robust calibration and arbitrage-free interpolation of SSVI slices (2018)](https://arxiv.org/abs/1804.04924): maturity slice consistency and interpolation.
- [Bollerslev, Tauchen & Zhou, Expected Stock Returns and Variance Risk Premia (2009)](https://doi.org/10.1093/rfs/hhp008): variance premium and aggregate equity returns; useful caution on physical vs risk-neutral expectations.
- [Bühler et al., Deep Hedging: Learning Risk-Neutral Implied Volatility Dynamics (2021)](https://ssrn.com/abstract=3808555): model simulated spot and option dynamics under trading constraints.
- [Mutum & Das, Lower Boundary Conditions and Pricing Efficiency Testing of Indian Index Options Market (2019)](https://doi.org/10.17010/ijf/2019/v13i3/142266): model-free lower-bound tests; reported violations must be assessed against execution.

## D. GitHub survey: 13 projects (documentation and visible structure reviewed)
These are references, not code to copy. Claims are repo authors' descriptions, not independently run/verified. Prioritize substantive mathematical and test design over flashy interfaces.

| # | Repo | Assessment / what to learn / what ours should add |
|---|---|---|
| 1 | [QuantLib](https://github.com/lballabio/QuantLib) | Established C++ quantitative library; use independent engine and tests as numerical oracle. Not a student-level API wrapper goal. |
| 2 | [fypy](https://github.com/jkirkby3/fypy) | Fourier pricing, stochastic/Lévy models and calibration plumbing; learn modular market conventions. Avoid collecting model implementations without empirical tests. |
| 3 | [StochVolModels](https://github.com/ArturSepp/StochVolModels) | Fourier vs Monte Carlo consistency, integrated chain, calibration objectives, tests and reproducibility. Strong numerical research reference. |
| 4 | [PFHedge](https://github.com/pfnet-research/pfhedge) | PyTorch hedging, transaction costs, expected shortfall and entropic risk; compare with BSM and no-trade bands. Simulation is not real-market validation. |
| 5 | [pysvi](https://github.com/marwinsteiner/pysvi) | Documented SVI/SSVI/eSSVI/SABR models, examples and tests. Study constraints, inversion and prep. An equivalent wrapper alone would not be a research contribution. |
| 6 | [SVI-Volatility-Surface-Calibration](https://github.com/wangys96/SVI-Volatility-Surface-Calibration) | Compact China 50ETF example with calibration and butterfly/calendar checks; relevant emerging-market analogue. Few files, not comprehensive holdout/hedge evaluation. |
| 7 | [Arbitrage-free-interpolation-of-SSVI-slices](https://github.com/Theo-Sullivan/Arbitrage-free-interpolation-of-SSVI-slices) | Forward via robust put-call regression, Brent inversion, eSSVI fit and interpolated Streamlit surface. Contemporary snapshot visualization is not enough. |
| 8 | [exotic-derivatives-pricing-engine](https://github.com/siddhantsingh-1/exotic-derivatives-pricing-engine) | Standout portfolio-project reference: SPX SVI, Dupire local vol, C++/pybind11 simulation and barrier/autocall pricing, validation report claims closed-form/convergence checks. Excellent numerical engineering; not evidence of Indian empirical hedging. |
| 9 | [heston-model-calibration](https://github.com/drmshoaib/heston-model-calibration) | Stable integration, multistart, parameter identifiability, tests and residual heatmaps. Discloses synthetic calibration, no tradable market claims. |
| 10 | [IndexVol](https://github.com/nesarw/IndexVol) | NIFTY/BANKNIFTY settlement ingestion, smile/surface/risk UI and replay. EOD replay is not actual intraday timestamped execution; don't copy dashboard concept. |
| 11 | [nifty-iv-event-vol-tracker](https://github.com/kfinance/nifty-iv-event-vol-tracker) | Event-vol study, RBI/FOMC/Budget, bhavcopy backfill, placebo and liquidity tests. README contains inconsistent calendar/trading-day labels and warns about synthetic files; inspect actual data before reuse. |
| 12 | [stochastic-vol-desk](https://github.com/prem24-29/stochastic-vol-desk) | Existing NIFTY Heston vs rough Bergomi desk, calibration and 3D surfaces. Self-reported low fit RMSE is not independent test or economic value. Directly demonstrates why our proposed project cannot just be a Heston dashboard. |
| 13 | [NSE-FNO-Data-bank](https://github.com/SantoshSrinivas79/NSE-FNO-Data-bank) | Data-ingestion utility validates bhavcopies and tracks old/new formats; verify exchange provenance, permitted use, calendar completeness and hashes. Official NSE should be authoritative. |

## E. Candidate original project directions
Working assessment, not measured scores. All are research tasks, not investment/trading advice.

| Direction | Main question | Data hurdle | Relative fit |
|---|---|---|---|
| A. No-arbitrage NIFTY surface + hedging model risk | Do better cross-sectional fits and model-based Greeks improve held-out prices and after-cost hedge economics? | EOD option and futures panel feasible for descriptive and daily hedge simulation; quotes improve rigor. | Best balance of mathematical depth, empirical work, credible fallback |
| B. RBI/Budget event variance and skew | Are event risk prices different from horizon-matched subsequent realized variance; do residuals survive matched controls and hedging costs? | Timestamped event calendar, correct time zones, comparable non-event expiries; limited independent events. | Strong secondary mechanism, but existing event repo and literature |
| C. Model-free risk-neutral tail densities/variance | Does implied tail risk predict realized outcomes or explain option premia beyond simpler IV factors? | Dense liquid strikes, robust wings, forward/rates; intraday realized variance ideally. | Good math and interpretable economics; forecasts not arbitrage |
| D. Indian options flow and intermediary demand | Do signed flows predict skew/relative-price shifts after costs? | Historical signed trades/quotes and participant data; EOD volume/OI cannot substitute. | Most interesting microstructure, likely hardest data |
| E. Exotic contract pricing under local/stochastic vol | How do calibration differences propagate into barrier prices and hedge risk? | Vanilla option chains and synthetic exotic payoffs; actual exotic quotes may not exist publicly. | Excellent pricing-engine engineering, no claim of market tradability |
| F. Minimum variance / deep hedging with friction | Do empirical or learned hedge rules beat BSM and fixed-frequency rebalancing on unseen dates and cost stresses? | Synchronized option/underlying marks, quote coverage, risk measures; training simulations must resemble real observations. | Strong extension of A; deep learning not necessary initially |

## F. Recommended direction for discussion tomorrow

**Working title:** NIFTY Derivatives Model Risk Lab — Arbitrage-Aware Volatility Surfaces, Out-of-Sample Pricing and Cost-Adjusted Hedging.

Hypotheses to pre-register (not results):
1. Constrained SSVI can reduce held-out strike/maturity pricing errors and static-arbitrage violations compared with flat-vol/parsimonious practitioner Black.
2. Heston can improve unseen pricing or hedge outcomes relative to simple surfaces, but better calibration does not guarantee better delta.
3. A lag-trained minimum-variance delta reduces the dispersion and tail loss of identical hedge exposures after costs compared with practitioner Black delta.
4. Relative-value residuals, if stable across quotes and held-out dates, may be evaluated for convergence net of hedge and transaction costs; no blanket mispricing inference.
5. Separately examine the price of short-dated/event risk, only as a pre-specified subgroup, not a hindsight gate selected for returns.

### The essential mathematical distinction
- Black-76 baseline: option value as discounted risk-neutral expectation under forward F, strike K, maturity T, discount factor D and volatility input sigma. A contract's IV is a root of C_model(sigma) - C_market = 0. Recovering that market price after inversion is tautological, not out-of-sample accuracy.
- Use log-forward moneyness k=log(K/F) and total variance w(k,T)=sigma_IV(k,T)^2*T. SVI/SSVI describes the market-implied surface; Heston describes stochastic spot/variance dynamics. SSVI alone does not uniquely specify future smile dynamics: for hedging define sticky-strike or sticky-moneyness convention, or estimate dynamics without future data.
- With appropriate discount/forward normalization, calls decrease and are convex across strikes, with calendar consistency across maturities. For a fixed expiry, C(K)-P(K)=D(F-K). Curvature yields the risk-neutral density. These constraints are distinct from realized alpha.
- For Heston, under Q: dS=(r-q)S dt + sqrt(v)S dW_S; dv=kappa(theta-v)dt+xi sqrt(v)dW_v; dW_S dW_v=rho dt. Parameter fit, numerical integration, and hedge stability need separate checks. Risk-neutral parameters are not direct forecasts of real-world realized volatility.
- A one-step hedge residual is approximately option price change minus the delta times the underlying price change, with instrument quantities, financing, fees and margin accounted for exactly in ledger. A minimum-variance delta is Cov(Delta option, Delta hedge)/Var(Delta hedge) estimated only from prior data (units consistent); model-specific theoretical sensitivities and empirical hedge are distinct.
- Risk reduction is a legitimate economic deliverable: e.g. prespecified target 10% reduction in paired hedging RMSE or expected shortfall at no increase in total hedge costs, with uncertainty. A profitable relative-value strategy would be an additional, harder endpoint, evaluated on capital and margin after costs. No requirement to manufacture alpha.

### Feasibility-first design
1. Verify a sample of actual NSE reports before implementing. Official sources: [NSE derivatives archives](https://www.nseindia.in/all-reports-derivatives), [contract-wise price-volume](https://www.nseindia.com/report-detail/fo_eq_security), [NSE data sharing research list](https://nsearchives.nseindia.com/web/sites/default/files/inline-files/Data%20list%20under%20NSE%20Data%20Sharing%20Policy%20for%20Research%20and%20Analysis_20250728.pdf), [historical order/trade subscription](https://www.nse.in/static/market-data/eod-historical-data-subscription), [contract specs](https://www.nseindia.in/static/products-services/equity-derivatives-contract-specifications). NSE historical data and formats vary; premium data is needed for some quote/trade histories. Check terms and access through IIT BHU/library/senior; do not bypass restrictions.
2. NIFTY 50 first. Target multiple years spanning liquidity and expiry-regime changes, conditional on the recovered coverage. Get option price/settlement, strike, expiry, option type, OI, volume, matching underlying/futures/discount curves (and quotes/timestamps if available). Validate actual historical contract calendars, lot sizes and cash settlement conventions, not today's constants. Bank Nifty only as distinct external validation conditional on contract differences.
3. Distinguish actual daily last/settlement marks, indicative theoretical settlement and synchronous executable quotes. Remove or flag stale, missing, below-bound, zero-volume, duplicate contracts and uncertain prices. Do not generate fictitious bid/ask or infer intraday fills from daily OHLCV. Record filters and losses. Fit forwards robustly using matched put/call parity and observed futures where maturities align.
4. Build from scratch a small benchmark pricing/IV/Greeks core; compare to QuantLib and analytic limiting cases. Use synthetic known-parameter tests solely for correctness, not market results.
5. Same data, same objective weighting, fixed folds; compare (i) flat per-expiry Forward Black, (ii) simple practitioner smile, (iii) constrained SSVI, (iv) Heston. Optional SABR, local vol, Bates or rough vol only if residuals justify them. Diagnose fit, violations, sensitivity, runtime and calibration failures.
6. Hold out strikes from the same snapshot (interpolation); hold out entire expiries (term structure); hold out future days (frozen state/day-ahead pricing with explicit available information); report separately. Contiguous temporal development/validation/test, separated by expiry or purge/embargo where outcomes overlap. Never fit a held-out contract's own IV and declare pricing accuracy.
7. Fix identical option exposures, futures/hedge instruments and trade dates; compare BSM delta, specified SSVI smile-dynamics delta, Heston delta and train-only minimum-variance delta. Compare daily or banded hedges with real next-available marks. Net P&L in rupees and per gross exposure plus margin/capital, hedge RMSE/MAE, variance, expected shortfall, turnover, hedge costs, worst expiry and uncertainty. Use dated taxes/fees, realistic spread or disclosed sensitivity, futures basis/roll, multiplier and collateral. If bid/ask data unavailable characterize economics as marked simulation with cost scenarios, not executable arbitrage.
8. Only evaluate one pre-specified relative-value hypothesis when pricing/hedging validation supports it. A fitted residual can be compensation for liquidity, jump risk, stale quotes, forward error, demand or model misspecification. Test residual persistence and reversion using held-out data and matched controls, quote-normalized entry hurdle, tail risk and finite capital. If no reliable edge, report risk and pricing value honestly.

### Proposed deliverables (after user's decision, no code started)
- Research question and data feasibility note with explicit sourcing and limits.
- Mathematical derivations and tested Black/SSVI/Heston pricing/calibration library.
- Static-arbitrage/quote quality audit and calibration diagnostics, numerical cross-validation, runtime and stability report.
- Multi-horizon held-out pricing research with uncertainty by independent date/expiry clusters.
- Cost-adjusted hedging evaluation, P&L attribution and stress tests.
- Optional independent economic relative-value study only if feasible, with no claims of real profit from synthetic or daily settlement-only test.
- Clean GitHub project and a readable research paper, not a dashboard-only model zoo.

## G. Reading sequence for Himanshu
1. Start with Black–Scholes and Breeden–Litzenberger for no-arbitrage, Greeks and risk-neutral pricing.
2. Read Jain/Varma/Agarwalla and Singh/Kumar to understand India-specific evidence and prior benchmarks.
3. Read Gatheral/Jacquier and Cohen/Reisinger/Wang: the option surface must be valid, even when market observations are inconsistent.
4. Read Heston and Cui et al. for stochastic volatility dynamics, calibration and parameter identifiability.
5. Read Bakshi/Cao/Chen and Hull/White: pricing fit and hedge effectiveness need separate empirical tests.
6. Read Garg/Vipul, Carr/Wu, Bakshi/Kapadia and the newer India working papers only then to assess the economic mechanism and friction.
7. Study reference repositories' tests and scientific reporting—not their branding—before selecting architecture.

**Tomorrow's decision:** agree whether the main objective is model risk and hedging (recommended), pure volatility risk premium, market microstructure, or exotic pricing. Verify historical Indian options data and cost constraints before choosing a model or starting the project.
