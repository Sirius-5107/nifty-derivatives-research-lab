# Phase 8 — synthetic flow and dispersion falsification

No market-data inputs were read; no real return, feasible executable quote,
or economic edge is established. All amounts below are artificial price or
annual variance units, **not INR, returns on capital, or NIFTY observations**.

## E8: signed order flow and liquidity provision

- Forecast the delayed entry-to-exit mid change from signed imbalance
  observed before entry. Least-squares fit uses only completed historical
  intervals, last 252 episodes, minimum 60; shrink toward zero by n/(n+60).
  Direction zero if forecast magnitude does not exceed observed origin
  spread plus two fees.
- Taker pays worst available bid/ask on entry and exit. Reject unresolved
  depth instead of assuming attainable fills. Passive order enters one
  observation later at the resting side; observed aggressive volume at
  that exact quote must exceed assumed queue ahead for any partial fill.
  Explicit one-unit cap, one order side and liquidation at later bid/ask.
  No cancels ahead, event latency, re-quoting, queue priority, hidden
  depth or exchange-level feed reconstruction.
- Three artificial worlds, 1,200 independent episodes each, initial 400
  training and later 800 rolling evaluation. Fixed narrow or wide spread,
  predictive beta or null beta, strong adverse-selection coupling between
  aggressive flow and subsequent price changes. No future information
  enters fit/selection; execution uses later observations only.

| Artificial world, illustrative fee | Flow signals | Taker net mean/episode | Passive net mean/episode |
|---|---:|---:|---:|
| Predictive, narrow | 583 | +0.032546 | -0.000916 |
| Predictive, wide | 0 | 0 | 0 |
| Null, adverse | 0 | 0 | 0 |

Narrow synthetic world: forecast RMSE 0.07134 vs zero forecast 0.09351;
same signal yields 197 episodes with passive fills rather than 583 marketable
fills. Doubling queue ahead lowers passive mean to -0.003372. This is an
engineered adversarial example: cheaper-at-entry resting execution does
not rescue alpha when execution events themselves are adversely selected.
For a real test, acquire synchronized timestamped signed trades, quotes,
depth, queue evidence, order lifecycle and fee schedule; total unsigned
daily volume and OI are insufficient.

## E9: dispersion

Use index weights known at origin, annualized synchronous arithmetic
return second moments, and independent constituent/index implied variances.
Index variance is w' covariance w. The weighted average implied pairwise
correlation is (index implied variance - sum w_i^2 var_i) divided by
the sum of cross terms w_i*w_j*vol_i*vol_j. Reject PSD-invalid covariance,
impossible implied index variance and missing constituent returns.

Long constituent variance in squared-weight notionals, short index
variance in one unit: idealized annualized variance payoff is implied
covariance minus realized covariance. This is a variance-swap **proxy**;
no basket option positions, gamma/vega hedge, actual price, margin, or
cost schedule is implied by this calculation.

Six synthetic equal-weight constituents, 240 independent 20-session
blocks/world, last 160 evaluation windows. Compare cash, always long,
always short, long-only signal and signed signal. Conditional forecast is
mean realized correlation over the prior 24 completed blocks; fixed
0.10 absolute correlation gap threshold. Artificial friction 0.001
annual variance unit or 0.003 stress. Correlation premium, no premium,
and surprise correlation jump worlds are fixed fixtures.

| Artificial world | Always-long mean after friction | Conditional-long mean |
|---|---:|---:|
| Positive correlation premium | +0.004220 | +0.002843 |
| No premium | -0.000780 | -0.000299 |
| Unexpected crisis correlation | +0.001203 | +0.000996 |

Unexpected crisis: always-long average in the 30 crisis blocks is
-0.011892; stress friction makes full-period always-long mean -0.000797.
The conditional filter fails to improve average payoff relative to the
unconditional control in the premium and stressed-crisis illustrative
friction scenarios. The synthetic result shows how a covariance premium
can compensate severe correlation tail risk, not a proof that such a
premium exists in India.

Real scope requires dated membership/weights, index and constituent
options, corporate actions, synchronized quotes, actual lots/settlement
and feasible basket execution. Not inferred from index-only local files.

## Reproduce

Run `python tests/test_flow_dispersion.py` (8 dedicated checks) and
`python scripts/phase8_flow_dispersion.py` (synthetic, socket-audit guard;
local hostname resolution only, no network calls). Report is ignored
`outputs/phase8/flow_dispersion_synthetic.json`.
