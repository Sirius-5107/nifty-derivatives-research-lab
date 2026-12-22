# How this works, from first principles

## 1. What are we pricing?

Imagine paying for an insurance policy that pays if the stock market falls. A put option is like downside insurance; a call offers upside participation. They are not literally insurance contracts, but the uncertainty/payment analogy is helpful.

Suppose NIFTY is at 24,000 and a call with strike 24,000 costs 220 index points. If NIFTY closes at 24,500 at expiry, the call pays 500 points and its buyer makes 280 points before costs. If it finishes at 23,900, it expires worthless and the buyer loses 220 points. Multiply by the historically applicable lot size for the actual contract cash amount; do not assume today's multiplier throughout the dataset. These are hypothetical numbers, not market prices. A European option is exercised at expiry.

Why does it cost 220 rather than 150 or 400? Time remaining, the forward level, interest rates, expected uncertainty and the market's compensation for bearing risk all matter. A pricing model imposes a structure on that uncertainty.

## 2. The three models

**Black-76:** A fast, transparent pricing benchmark using an observable or inferred forward F, strike K, maturity T, discount factor D and volatility sigma. The call value is D times [F N(d1) − K N(d2)], with d1 = [ln(F/K) + sigma²T/2]/(sigma sqrt(T)) and d2 = d1 − sigma sqrt(T). The benchmark assumes a lognormal forward distribution under the relevant pricing measure. The core benchmark will estimate volatility from other contracts, never the test contract's own price.

**Implied volatility (IV):** If a model says an option price is 220 when sigma is 18%, then 18% is that price's implied volatility. Inverting each market price and plugging it back into Black gives back the market price. That's an identity, not a statistically impressive model.

**Volatility surface:** In reality, different strikes and expiries imply different volatilities. Arrange the contracts on a grid of log-forward moneyness k = ln(K/F) and T, then estimate a smooth surface of total implied variance w = sigma²T. SSVI (surface SVI) is a parsimonious parameterization with constraints designed to avoid static arbitrage. For example, with the same expiry, an otherwise identical call at a higher strike must not cost more than a lower-strike call, and call prices must be convex in strike. An arbitrary smooth curve may fail these conditions. A constrained surface can infer a sensible value for a contract we withheld from fitting. This is interpolation, not automatically a next-day forecast.

**Heston:** Black treats volatility as constant over the modeled horizon. Heston instead gives variance its own random, mean-reverting process, with correlation between spot and variance shocks. It can generate a smile/skew, price European options through its characteristic function and yield dynamic hedges. Its risk-neutral parameters (initial variance, mean reversion, long-run variance, vol-of-vol and correlation) are estimated from options, not asserted to be physical dynamics. Its greater flexibility may still give worse validation or unstable parameters.

SSVI is mainly a consistent representation of today's prices; Heston posits dynamics under a pricing measure. They are different tools, and neither deserves to win just because it is more sophisticated.

## 3. Greeks and why a dealer cares

Delta is approximate price sensitivity to a small move in the underlying or forward. Gamma measures how delta changes; vega measures sensitivity to volatility. Theta captures time decay. These are model sensitivities, not guarantees. If a hypothetical option position has forward delta +0.52 per index unit, a dealer could hedge with a short equivalent futures exposure, subject to lot sizes, futures maturity, basis and margin. If the option rises because NIFTY rises, the future tends to lose value. The remaining P&L reflects gamma, volatility changes, jumps, basis, discrete rebalancing, costs and model error.

We compare hedges for the **same option positions and dates**, using the same initial market premiums and executable/timestamp-appropriate futures prices if available. Only the hedge rule changes. Better hedging means a narrower distribution of residual P&L or lower tail losses, not necessarily a higher mean. A useful result could be a simpler model hedging better than Heston.

## 4. Pricing probabilities are not forecasts

The shape of call prices across strikes implies a risk-neutral distribution under appropriate regularity, discounting and no-arbitrage assumptions: discounted density is call-price curvature. It prices states of the world, incorporating risk compensation; it is not automatically the real-world frequency of those states. Evaluate density positivity, normalization, implied forward moment and sensitivity to tail extrapolation. Compare risk-neutral variance with subsequent realized variance only on the same horizons and with the appropriate annualization and sampling.

## 5. Where money might come from

(1) Better marks and Greeks lower model risk and possibly hedging costs for an options trader. This is a valuable economic outcome without an alpha claim.
(2) A volatile-market or liquidity-driven price distortion might make an option cheap or expensive relative to similar options. We would estimate the fair-value residual excluding that option's own observed price, test if it predicts subsequent delta-hedged gains and see whether a feasible strategy survives costs and tail risk.
(3) Compensation for selling volatility or tail insurance is risk premium, not free money. A negative residual or a high IV alone is not a trade signal. Without sufficiently precise bid/ask observations, a backtest using closes is a marked simulation, not proof of an executable edge.

## Interview defense

- Why not just compare in-sample RMSE? More parameters and using the target's own IV can make fit excellent without predicting anything.

- Why not start with neural networks? A transparent numerical benchmark, data quality, leakage prevention and economic objective must exist before added complexity is justified.

- Why India? A focused market with documented prior research and distinct contract/liquidity conventions. We are testing a market-specific hypothesis, not claiming nobody has priced Indian options.

- What if there is no alpha? A defensible, reproducible model-risk and hedging study is still useful; the trading arm must be reported as unsupported.

- How is this different from our stat-arb study? First establish viable opportunity count and record quality, then economic plausibility, only then add sophisticated models. No rescue-by-hyperparameter-search.
