# Phase 5+ — From model-risk research to falsifiable economics

**Proposed design, not a trading recommendation or empirical result.** Public methodology only. No market-derived results, fitted parameters or licensed data included. Source-use terms and execution adequacy must be resolved before historical hedge/P&L simulation. See [permissions](PHASE0_PERMISSIONS.md), [Phase 4 methodology](PHASE4_METHODS.md) and [experiment protocol](EXPERIMENT_PROTOCOL.md). Preserve the sealed final option cohort.

## 1. Where the project stands

An option-pricing engine maps assumptions about uncertainty into a value, not an expected profit. A residual may be measurement error, interpolation error, risk premium, demand pressure, liquidity concession or a temporary distortion. Risk-neutral and physical variance expectations differ. Three separate questions:

1. **Valuation:** Can a model price unseen strikes, expiries or later snapshots? Arbitrage consistency of a fitted surface is not proof of executable arbitrage in the actual market.
2. **Risk management:** Does a model-based hedge reduce error, tail loss or total cost on identical exposures? Reductions versus a baseline hedge are economically valuable, but are not trading profits.
3. **Expected excess return:** Is there a time-known signal predicting an implementable economic payoff after costs and compensation for risk? Not established.

Subjective working recruiter rubric (not a validated scorecard): numerical implementation and tests ~80/100; empirical research design ~75/100; differentiated student resume story ~80/100; genuinely new academic result ~40/100; demonstrated profitable edge ~0/100 (not demonstrated). Core models are established literature. Differentiated contribution is the common held-out protocol, failure/coverage analysis, leakage controls, paired inference and hedge accounting; no claim of inventing a new model, a first Indian-market study, or a profitable strategy. Ratings are judgments, not hiring guarantees.

### Literature sanity check

- [Jain, Varma & Agarwalla (2019), Indian equity options: Smile, risk premiums, and efficiency](https://doi.org/10.1002/fut.21971): reports a parsimonious smile-adjusted Black model is competitive in India. A larger model zoo is not a new thesis.
- [Garg & Vipul (2015), Volatility Risk Premium in Indian Options Prices](https://doi.org/10.1002/fut.21680): Indian-market volatility premia and their sensitivity to costs are established research topics. A generic short-straddle backtest is a weak contribution.
- [Hull & White (2017), Optimal delta hedging for options](https://doi.org/10.1016/j.jbankfin.2017.05.006): conventional delta need not minimize hedge variance when IV and underlying changes covary. A recent India-specific comparison of lagged-data hedges, simple smiles and dynamic-model Greeks under identical dated contract units and costs is a credible *candidate* contribution, not a global first.
- [Bakshi & Kapadia (2003), Delta-Hedged Gains and the Negative Market Volatility Risk Premium](https://doi.org/10.1093/rfs/hhg002); [Carr & Wu (2009), Variance Risk Premiums](https://doi.org/10.1093/rfs/hhn038): foundations for linking hedged gains and risk-premium measures; neither equates premium to arbitrage.
- [Bollen & Whaley (2004), net buying pressure and the IV function](https://doi.org/10.1111/j.1540-6261.2004.00647.x); [Garleanu, Pedersen & Poteshman (2009), Demand-Based Option Pricing](https://www.nber.org/papers/w11843): demand pressure and incompletely hedgeable risk can influence relative option value. EOD volume/OI cannot identify signed order flow or dealer positions.
- [Londono & Samadi (2023 working-paper version), The Price of Macroeconomic Uncertainty](https://www.federalreserve.gov/econres/ifdp/the-price-of-macroeconomic-uncertainty-evidence-from-daily-options.htm): prices event-spanning forward variance from closely spaced expirations. India has different expiration frequency and event timing; coarse intervals cannot isolate individual news effects without identification.
- [NSE India VIX methodology](https://www.nseindia.com/static/products-services/indices-indiavix-index): implied volatility over 30 calendar days uses order-book quotes. Close-only proxies are not identical to India VIX.
- [Goyal & Saretto (2009), Cross-section of option returns and volatility](https://www.sciencedirect.com/science/article/pii/S0304405X09001251): realized/implied volatility across stocks is already studied; one index's strike cross-section is a different design.
- [Vipul (2008), Cross-market efficiency in the Indian derivatives market](https://ideas.repec.org/a/wly/jfutmk/v28y2008i9p889-910.html): time-stamped parity tests predate this project. EOD deviations cannot support executable cross-market arbitrage.

These are screened journal/author/institution abstracts and accessible descriptions, not replications. See the [research brain](../knowledge/BRAIN.md) and [literature survey](../knowledge/LITERATURE_SURVEY.md). Recent working papers are not conclusive evidence or proof of novelty. Avoid claiming that Indian options pricing models do not exist or that this research is a first.

## 2. Shared execution and risk architecture

Use a single accounting/risk engine rather than separate optimistic backtests. Track exact dated series ID (instrument, expiry, strike, side), multiplier/amendments, known sessions, availability and mark type. Distinguish index points from INR cash. Track decision time, later execution, dated units, exit/settlement. No forward-filled missing trade prices, target-day prices used for prior-day decisions, implicit rolls or retrospective selection for clean exits. No-fill opportunities stay in denominator; an unavailable future mark is flagged/censored, not silently discarded.

For one long option with U units, hedge quantity h_t in underlying-index-equivalent units and next interval:

    gross P&L = U * (V_next - V_today) + h_t * (F_next - F_today)

With h_t approximately -U * delta_t, first-order underlying exposure is reduced, not eliminated. Gamma, vega, basis, jump risk and carry remain. Under idealized continuous-diffusion assumptions, funding-corrected gamma P&L is approximately 0.5 * Gamma * S^2 * (realized_variance - priced_variance) * dt, plus IV changes and other effects. The raw realized-implied variance gap does not establish net option gains. Sum leg P&L, deduct costs and appropriate funding; cash ledger must reconcile. Do not double-count premiums or futures notional; variation margin is a cash flow, not initial notional purchase.

- **Execution hierarchy:** contemporaneous bid/ask/depth with latency is strongest; close/settlement marks plus hypothetical adverse-cost bands support marked sensitivity only where permitted. No historical fill quality inferred from daily high/low or volume. Enter at the next eligible observed mark strictly after signal formation. Explicitly model spread-side, impact, inability to execute legs and legging latency. Daily hedging omits intraday gamma opportunity and adverse selection.
- **Costs:** dated STT, exchange/clearing/regulatory fees, brokerage, GST where applicable, stamp duty, exercise/settlement taxes, margin/collateral, funding, spread and impact. [NSE Clearing STT computation](https://www.nseclearing.in/clearing-settlement/equity-derivatives/securities-transaction-tax) distinguishes option sale premium, futures trade value and exercise intrinsic value; source dated official rate circulars, never apply today's rate backward. Proposed 1x/1.5x/2x cost sensitivities do not assert actual spreads. Size and capacity must be constrained.
- **Risk:** maximum gross notional, delta/vega/gamma, margin and credit constraints, position caps, overnight gaps, drawdown, expected shortfall, stress on spot/IV/skew/term/jumps. Prefer risk-limited option packages, disclose any imperfect wing or futures risk; delta hedge does not eliminate jumps. Record peak margin and portfolio equity. Returns use explicit committed capital, not net premium of a near-zero-cost spread or unlimited leverage. Hedge-error normalization is not ROI.
- **Inference:** development-only fit, exploratory validation, sealed final temporal block, purge horizons crossing boundaries/embargo overlapping outcomes. Identical or matched cohorts; report common and all-eligible coverage, no-fit/no-fill/censor counts, mean and median gain, uncertainty, tails, concentration, turnover, costs. Aggregate by portfolio date and expiry, use contiguous time-block uncertainty; simultaneous contracts and overlapping horizons are not independent trials. A small predeclared hypothesis family; account for multiplicity or label exploration. Compare cash and exposure-matched controls. Track failed experiments; distinguish risk premium from incremental alpha.

## 3. Strategy and research paths

### H3 — Model-aware hedge improvement (Phase 5 priority; not alpha)

- **Mechanism:** ordinary Black delta freezes IV, but equity volatility and spot co-move. Surface-aware or empirical minimum-variance corrections may reduce residual dispersion without predicting direction. Better prices need not imply better gradients.
- **Implementation:** same long option exposure/date under unhedged, observed-IV sticky-strike Black (not a held-out pricing claim), quadratic smile, constrained surface, frozen-state Heston/Bates, and later lag-trained minimum-variance correction. For a one-unit exposure estimate h* = -Cov(dV,dF)/Var(dF) on training data, or correct delta by vega times lag-only conditional dIV/dF. Shrink sparse estimates. Freeze near-ATM/liquid cohort, dated futures, next-session delay, fixed horizon and units. Compare net hedge RMSE, bias, dispersion, tails, delta mismatch, costs and coverage; keep a no-trade band as separate later experiment.
- **User-selected exploratory ranking:** rank comparable hedge methods by average signed net P&L in the same episodes, alongside net hedge RMSE, tail loss, turnover, costs and paired uncertainty. This ranking is exploratory, not proof of alpha; a riskier hedge can show a larger sample mean by leaving directional exposure. A single lucky episode or a change of cohort must not determine the winner. The primary hedging interpretation remains risk reduction on identical positions.
- **Kill gate:** illustrative >=10% relative reduction in after-cost hedge RMSE without material tail/turnover degradation; paired uncertainty and resilience to lag, rounding and cost stress. Otherwise retain simple hedge and report no evidence of incremental value. Requires authorized daily options/futures plus verified contract metadata; quote-backed execution needs quotes.

### E1 — Variance risk premium / gamma carry (first economic baseline)

- **Mechanism:** market-priced variance may exceed realized variance because investors pay for insurance. Compensation for tail risk, not necessarily abnormal return.
- **Implementation:** horizon-matched synchronized model-free variance strip if support permits; ATM implied proxy separately labeled. Fixed-date near-ATM straddle with wings for risk-limited option exposure and explicit futures hedge; test long and short separately, feasible integer sizing and delayed entry/exit. Before exercise-fee logic verified, close before expiry. Compare always-on rule with cash/no-trade. Track realized versus priced variance apart from actual net package outcomes.
- **Kill gate:** premium exists statistically but no material net gain, unacceptable tail loss, tiny/unstable opportunity set or concentrated benign years. Stop calling it an edge. Needs coherent quotes for variance strips and execution; authorized EOD marked sensitivity only. No naked short default.

### E2 — Conditional volatility premium (strongest incremental signal candidate)

- **Hypothesis:** lag-only physical variance forecast distinguishes when market variance is unusually rich/cheap beyond unconditional carry. Forecast QLIKE alone is insufficient.
- **Implementation:** gap = Q-implied variance - P-forecast variance, same actual horizon/annualization. One primary horizon (e.g. 20 sessions mapped to actual expiry or interpolated total variance), simple forecast baseline and one fixed challenger. Training-frozen scaling/risk buffer. Reuse exact E1 package/hedge and vary only direction or no-position according to predeclared score. Compare to always-on carry, identical risk and eligible dates, simple EWMA/IV forecast controls. Long-cheap and short-rich outcomes separately.
- **Kill gate:** no out-of-sample forecast advantage, no net edge versus passive carry, gaps don't predict net payoff after delay/cost/tails, or tiny effective sample. No ex-post regime filter to save a failed strategy. E1 execution prerequisites plus causal forecasts; strongest daily-data candidate, not demonstrated executable.

### E3 — Cross-strike relative-value residuals (most distinctive surface use)

- **Hypothesis:** a contract rich/cheap relative to a held-out constrained surface converges versus neighboring strikes after common market and vol moves. Potential demand/liquidity mechanism, not proven by residual alone.
- **Implementation:** residual r = mark - held-out price; exclude call/put together at target strike. Price residual and robust vega-normalized residual only above a vega floor; compare independent model classes. Entry threshold must exceed estimated package costs plus risk buffer; supported liquid/coherent marks only. Same-expiry long cheaper/short richer via defined-risk vertical/butterfly, constrained delta/vega/gamma and futures hedge. Fixed five-session illustrative hold; matched neutral-residual and within-date/expiry shuffled-ranking controls, quadratic residual baseline. Attribution separates broad level/skew/spot and residual changes. No selecting pairs by subsequent clean marks.
- **Kill gate:** no convergence after independent model, coherent quote, held-strike or lag; gross decay is spread bounce; gain disappears after trading friction or matching risk; apparent results driven by tiny-vega or no-fill trades. Needs multi-leg ledger, synchronized quotes; daily descriptive persistence before execution tests.

### E4 — Term-structure / calendar relative value

- **Hypothesis:** forward-implied variance between expiries contains temporary distortions relative to a smooth mean-reverting structure and known event risk. W(T)=sigma(T)^2*T; proxy forward variance = [W(T2)-W(T1)]/(T2-T1). Negative variance in a fit is a warning, not automatic arbitrage.
- **Implementation:** compare fixed moneyness/expiry forwards and hold out target expiry. Construct near/far straddle/calendar package with predeclared vega ratio and delta hedge, risk budget and close all legs before near expiry initially. Calendar risk can be complex/unbounded after leg expiry; account jointly for gamma, vanna, jump and carry. Compare matched no-signal calendar and static roll controls; net spread P&L plus hedge costs, not raw IV slope.
- **Kill gate:** normal event premium/carry explains slope; no net increment over benchmark, no adequate support or independent expiries. Needs coherent multi-expiry quotes and dated actual expiry mapping.

### E5 — Skew and downside tail relative value

- **Hypothesis:** downside insurance demand sometimes shifts standardized skew/curvature relative to physical downside forecasts and neighbors. Do not interpret risk-neutral density as physical probability.
- **Implementation:** fixed supported moneyness/delta and maturity, e.g. 25-delta put-minus-call IV and curvature. Explicit tail support/extrapolation sensitivity. Risk-limited put vertical or wing-capped reversal with approximately matched vega/delta and futures hedge; crash exposures remain even at zero delta. Compare passive skew, broad vol carry and matched risk capital; attribute delta/gamma, level, skew, jumps and roll.
- **Kill gate:** pure tail compensation with inadequate risk-adjusted economics, sensitivity to wing extrapolation or massive spreads, sparse independent crashes. Needs dense OTM simultaneous quotes; daily wings especially fragile.

### E6 — Scheduled event variance (research first)

- **Hypothesis:** event-window variance implied before a published RBI policy decision/Budget differs from subsequently realized variance beyond matched ordinary dates. Weekly expiries cannot isolate a specific announcement if other shocks occur in the interval.
- **Implementation:** use official event calendar and time known as of decision; bracket with expiries when permitted, extract incremental total variance. Match non-event dates on days-to-expiry, weekday, IV level and training-only conditioning; placebo dates; cluster by event. Defined-risk straddle/calendar candidate entered before event, exited at predeclared time after, with stress for gaps, latency and wide spreads. Do not equate predictable IV crush with ability to profit.
- **Kill gate:** no independent incremental signal, unstable between event types or too few observations, gap/spread costs erase gains. Precise intraday quotes/returns required for immediate release attribution; EOD interval risk only descriptive.

### E7 — Executable parity and static inequalities (quote-first, not EOD alpha)

- **Hypothesis:** bid/ask inequalities occasionally imply a simultaneous conversion/reversal, vertical or butterfly package whose minimum payoff exceeds financing and all execution costs.
- **Implementation:** use same expiry/dates and exact units; test worst-side bid/ask inequality with available depth, cashflow/payoff bound across settlement states, financing/short constraints and exercise charges. Require credible multi-leg execution or explicitly model leg risk/latency. A mid or closing-price violation / negative fitted density is a data/model flag, not executable profit.
- **Kill gate:** no inequality after synchronization and spreads/fees, untradeable package size or tiny capacity. Needs synchronized quote/depth data; daily closes cannot establish arbitrage.

### E8 — Order-flow and liquidity provision (major scope expansion)

- **Hypothesis:** signed order imbalance and dealer inventory proxies predict short-lived skew/residual shifts or compensate liquidity provision. Unsigned volume/OI is not flow direction or dealer positioning.
- **Implementation:** timestamped signed trades, quote/depth and participant/position information where available; forecast fair-mid move with point-in-time features and ablations. For passive market making, model queue priority, fill/cancel latency, inventory/Greek limits, adverse selection and liquidation—not a fill whenever price touches a quote. Taker residual trading is a separate design.
- **Kill gate:** decay faster than latency, poor incremental prediction, queue assumptions determine results, adverse selection/costs overwhelm gain. Not supported by EOD inputs.

### E9 — Dispersion / constituent correlation relative value (outside scope)

- **Hypothesis:** index implied variance differs from constituent-implied variance and priced covariance; index var = sum(w_i^2 var_i) + 2 sum_{i<j}(w_i w_j cov_ij). Index is not a proxy for constituent options data.
- **Implementation:** point-in-time constituent weights/membership, single-stock contracts, corporate actions, settlement, paired quotes and portfolio margin. Capped vega/gamma-matched constituent basket versus index options, hedge direction, test implied versus realized correlation, compare to passive broad variance exposure; stress correlations and reconstitution, leg costs.
- **Kill gate:** tail/correlation risk compensation, costs/coverage/margin fail, no robust incremental gain. Separate authorized universe required after NIFTY feasibility.

### E10 — Implied-density physical risk/direction forecast (secondary)

- **Hypothesis:** selected risk-neutral features add out-of-sample prediction of physical downside/direction after risk-premium calibration; density itself is not a physical forecast.
- **Implementation:** calibrated distribution features fit on past only; proper forecast scoring versus lagged/base rates. If robust, separately test one risk-bounded exposure with next-session execution, matched beta/passive index/cash benchmark. No directional trading merely because risk-neutral crash probability is large.
- **Kill gate:** no incremental proper-score value or economic gain after beta/risk/cost, insufficient tail episodes, unstable mapping. Broader forecasting research rather than option-model alpha.

## 4. Priority and stopping rules

**25 December 2026 decision:** user selected equal priority for the three economic research families: variance risk premium (E1/E2), independent residual relative value (E3), and skew/term structure (E4/E5). Evaluate them as distinct hypotheses with separate controls and failure accounting, not one combined strategy. Implementation dependencies still require H3 infrastructure first and E1 as the E2 benchmark; no economic family is selected simply because it finished sooner or had more options. No profit-driven choice of model or threshold after observing reserved test outcomes.

| Order | Direction | Why | Prerequisite |
|---|---|---|---|
| 0 | H3 hedge efficiency | Rigorous portfolio deliverable even if no alpha | Causal deltas, dated lots/expiry, same-exposure ledger, rights |
| 1A (equal) | E1 unconditional premium + E2 conditional gap | Simple economic benchmark and measurable incremental mechanism | Horizon-matched variance, multi-leg capital/risk ledger and execution quality |
| 1B (equal) | E3 residuals | Best direct connection to existing held-out surface work | Synchronized multi-leg prices, matched controls and risk constraints |
| 1C (equal) | E4 calendar + E5 skew | Term- and tail-specific economic mechanisms | Coherent multi-expiry prices, wing support and known events |
| 2 | E6 events | Specific mechanism; useful descriptive event research | Official known event timestamps, sufficiently many events |
| 3 | E7 parity + E8 liquidity provision | Mechanism strong but daily marks cannot establish execution | Timestamped order book, depth, realistic latency and fills |
| 4 | E9 dispersion + E10 physical forecast | Optional independent scope expansion | Constituent market data or calibrated physical distributions |

Do not implement ten strategies simultaneously. Build shared primitives first; keep the three equally prioritized economic families as separate predeclared tests. Candidate contribution: whether arbitrage-aware surface plus lag-trained minimum-variance delta improves after-friction hedge economics in India, then whether conditional variance, independently estimated residual, or skew/term-structure signal adds incremental value beyond a matched simple exposure. H3 and E1-E5 are distinct tests, not knobs to optimize on one backtest.

Suggested pre-data economic decision bars for discussion: positive net excess return on explicit capital versus cash/risk-matched controls, materiality target (e.g. 5% per year above cash and Sharpe around 1 if realistic), paired uncertainty, no severe tail failure, no concentration in a few episodes, enough independent dates and opportunities, credible capacity and survival at 1.5x/2x costs. Set maximum drawdown, expected shortfall and capital limits before evaluating P&L. Targets are aspirational, not expectations or guarantees. Sparse/ambiguous evidence is inconclusive; archive failed signals rather than layering on filters.

## 5. Deliverables

- Phase 5: sourced metadata resolver, causal delta conventions, same-episode hedge runner with fail-closed permissions/fill/unit/gap checks, mathematical/manual/synthetic accounting oracles, protocol and attrition reports. Actual historical hedge output blocked until qualified inputs; retain private until publication authorization.
- Economic Phase 6: multi-leg cash/risk ledger with documented capital/margin/cost model; timestamped signals, horizon-matched variance proxy, opportunity audit, validation reports, simple risk-premium controls and sensitivities; predeclare final test before unsealing.
- Economic Phase 7 conditional: residual persistence and matched cross-strike/calendar tests, independent target holdouts, risk/exposure ablations; if no qualified signals, deliver falsification study, not live execution claims.
- Final portfolio artifact: reproducible numerical and empirical protocol, failure modes and limitations, honest resume claims; public original code/methodology and only authorized derived aggregates. A high-quality negative result can be a stronger interview demonstration than unsupported positive P&L.
