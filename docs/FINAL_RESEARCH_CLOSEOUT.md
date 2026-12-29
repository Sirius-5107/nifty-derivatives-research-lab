# Final research closeout

## Decision
The active strategy-discovery study is closed with a negative economic result. The project created mathematical pricing, volatility surface, dynamic pricing, predictive-information, hedge-accounting and historical execution research infrastructure; it did not establish a robust executable options strategy. This is a limitation of the tested hypotheses and evidence, not a claim that any market is perfectly efficient.

## Research progression
- Phases 0–3: feasibility, baseline pricing/IV/Greeks, constrained volatility surfaces, dynamic models and controlled numerical experiments.
- Phases 4–6: historical adapters, held-out repricing, causal forecast and fair hedge-comparison infrastructure; private exploratory feature outcomes.
- Phases 7–9: multi-leg strategy and hedge accounting, risk and costs, candidate signals, provenance/metadata and execution checks. Separate synthetic accounting diagnostics from historical evidence.
- Phase 10: broad NIFTY historical minute-mark exploratory study. No candidate satisfied all simultaneous statistical controls. Stress-positive arms were bullish, not established options-specific alpha; overnight gross premium did not survive base costs.
- Phase 11: frozen cross-market replication on SPY and QQQ with matched direct underlying and approximate delta-scaled comparisons. User-local run finished and output verified. No candidate passed all adjusted comparisons. Stress-positive arms were directional, the small short-put residuals were not statistically persuasive, and the overnight short straddle lost money after base costs. No new optimization.

## What we learned
Pricing quality, predictive information and after-cost economic value are separate questions. Gross premium does not guarantee profit; directional returns are not evidence of options mispricing. Statistical selection among correlated variants requires care. Repeated searching for a surviving backtest is not a substitute for a credible economic mechanism and adequate information/data. Stop rather than optimize around the failures.

## Qualifications
2019–20 is an exploratory evaluation window; cross-market replication over the same dates is not independent time validation. Historical minute marks are not guaranteed fills; no verified spread/depth, comprehensive exact contract/fee/settlement evidence, full account-level margin or complete newest regression validation. ETF options differ from European index options and static fractional hedging is approximate. Data and market-derived numeric results remain local in ignored outputs/phase10 and outputs/phase11. The NIFTY 2025 holdout is untouched. No trading or investor return claim, no new experiments or strategy stacking planned.

Reproduction: [Phase 10 methodology](PHASE10_METHODS.md), [Phase 11 protocol](PHASE11_CROSS_MARKET_PROTOCOL.md). See historical phases for earlier limitations and artifacts.

## Evidence matrix

| Research question | Evidence produced | Determination |
|---|---|---|
| Can baseline and advanced pricing models be implemented and validated in controlled examples? | Synthetic numerical comparisons, volatility constraint tests and oracle checks | Yes, within the tested numerical cases |
| Does increasing model complexity automatically improve hedges? | Synthetic matched-model and alternative-delta studies | No; model accuracy and hedge performance are distinct |
| Can model residuals or IV features reliably predict net option returns? | Causal held-out features and delayed residual screens | No convincing incremental economic evidence |
| Does the gross premium survive transaction frictions? | Historical minute-mark packages and cost scenarios | No robust after-cost edge established |
| Do apparent positive candidates generalize geographically? | Fixed SPY/QQQ replication with matched underlying and adjusted inference | Partial directional replication, not validated options-specific alpha |

The public release includes the full methods and reproducible runners. Exact private market-derived numeric outputs remain excluded. See [research freeze](RESEARCH_FREEZE.md) for the release boundaries and reproduction commands.
