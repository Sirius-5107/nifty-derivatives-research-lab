# Phase 2 - SVI and constrained SSVI (synthetic gate)

**Question:** Does a structured implied-volatility surface improve held-out option pricing relative to flat ATM volatility and quadratic log-vol, without generating static arbitrage? No historical NIFTY marks were read. NSE application pending. This is a software/mathematics gate, not a claim of pricing superiority or tradeability.

## Explain it in 60 seconds

Phase 1 can price an option if given volatility. But actual option prices imply different volatilities at different strikes and expiries. Think of a map of hills: each strike is one direction, time to expiry the other, and implied vol is the height. SVI draws one cross-section of the hill. SSVI draws connected slices using the same shape parameters. We fit the shape using some options, reconstruct prices on hidden options, then check that the shape never implies negative probability or an inconsistent ordering of normalized call prices. A prettier or tighter fit alone is not a success.

## Definitions and implementation

- `k = ln(K/F)` is log-forward moneyness. Forward and discount are external or inferred from training-only matched calls and puts. `w = T * sigma_IV^2` is *total variance*, not annualized volatility; `sigma_IV = sqrt(w/T)`.
- Raw SVI: `w(k) = a + b * (rho*(k-m) + sqrt((k-m)^2 + s^2))`. `a` shifts variance; `b` controls wing slope scale; `rho` skews the wings; `m` shifts the center; `s` rounds the bend. The height at k=0 also depends on the other parameters. Positive minimum variance and wing slopes less than two are enforced by construction during fitting, but **not sufficient for butterfly freedom**. Independent slices can cross in maturity. Raw SVI is a diagnostic rather than the recommended surface.
- SSVI: `w(k,theta) = theta/2 * (1 + rho*phi(theta)*k + sqrt((phi(theta)*k + rho)^2 + 1-rho^2))`. Here `theta(T)=w(0,T)` is ATM total variance, a nondecreasing sequence across dates to expiry, and `rho` controls skew. Use the single restricted family `phi(theta)=eta/sqrt(theta*(1+theta))`, with `eta` controlling smile strength. One pair of shape parameters shared across all expiries in a snapshot, plus one theta per training expiry. Interpolate theta linearly between knots, never extrapolate maturity. This is not the only possible SSVI parameterization; no per-expiry rho or unrestricted phi.

### Sufficient-condition proof for the chosen family

Reference: Gatheral & Jacquier, [Arbitrage-free SVI volatility surfaces](https://arxiv.org/abs/1204.0646), Theorems 4.1, 4.2 and Corollary 4.1, 2014. Conditions apply to normalized prices at fixed log-forward moneyness under the paper's proportional-carry framework; they do not certify synchronous market quotes, quote execution or a dynamic arbitrage-free model.

1. `theta(T)>0` nondecreasing (via nonnegative increments and monotone linear interpolation). At knots, use monotonicity/continuity rather than a classical time derivative.
2. `d(theta*phi)/d(theta) / phi = 1/(2*(1+theta))` for eta>0. This is between 0 and 1/2, below the theorem's upper ratio `(1+sqrt(1-rho^2))/rho^2` for nonzero rho (unbounded for rho=0). Eta=0 is the flat-smile limit.
3. `theta*phi*(1+abs(rho)) = eta*sqrt(theta/(1+theta))*(1+abs(rho)) < 4` because the strict bound `eta^2*(1+abs(rho)) < 4` implies `eta*(1+abs(rho)) < 2*sqrt(1+abs(rho)) < 4`.
4. `theta*phi^2*(1+abs(rho)) = eta^2*(1+abs(rho))/(1+theta) < 4`.

The constructor rejects nonpositive theta, decreasing theta and invalid shape parameters. The fit parameterizes eta as `2*strength/sqrt(1+abs(rho))`, `0<=strength<=0.999`. These sufficient conditions provide an analytic guarantee for all real log-strikes on the positive training maturity interval under the model assumptions; dense-grid checks test implementation, not prove the theorem. Arbitrary strike extrapolation is mathematically defined but disabled at the prediction interface unless explicitly requested. No claim that extrapolated prices are accurate.

### Shared fitting pipeline

1. Same deterministic strike-group holdout as Phase 1 (both CE and PE at a strike kept together). OTM marks only with identifiable IV; one mark per strike. Exclude and log missing OTM sides, prices outside bounds or unidentifiable IV. Invalid inputs/duplicates rejected. Forward from training-only parity median for within-expiry experiments. Target F/D external for entire-expiry holdout. Never infer target forward from its held-out options.
2. Raw SVI calibrated independently for each expiry; joint SSVI fit uses all training expiries. Minimum five identifiable strikes for raw, three per expiry and at least two expiries for SSVI. Insufficient data yields no-fit status, no fallback or silently filled expiry.
3. Exactly the baseline objective: equal eligible OTM contract weighting, soft-L1 loss of price error normalized by D*F, scale .001. Three fixed starts, bounded scipy least-squares, choose smallest converged objective; retain per-start cost, success count and total optimizer evaluations. Numerical convergence is not accuracy or identification; boundary fits reported. Bounds are intentionally broad numerical guards, not empirical filters; nonnegative theta increments may reach an equal-variance plateau. No new dependencies.
4. Compare all models on the identical intersection of strike supports, record excluded marks and unavailable models. Within-expiry sample tests hidden strikes; entire-expiry holdout leaves one maturity out and interpolates using neighbors. Raw SVI total variance interpolated only as diagnostic, without calendar guarantee. Surface prediction never extrapolates maturity.
5. Price errors in points (MAE, RMSE), IV errors in percentage points for identifiable targets and predictions, observed noisy marks vs latent clean synthetic price. Timing is descriptive local-machine wall time, not a production benchmark. Runtime and raw-fit convergence are material limitations.

## Static shape and density

The implied density is risk-neutral, not a physical forecast. Differentiate Black normalized call prices twice in normalized strike. For `w(k)` define

`g(k)=(1-k*w'/(2*w))^2 - (w'^2/4)*(1/w+1/4) + w''/2`.

The density of `log(S_T/F)` is `g(k)*exp(-d_minus^2/2)/sqrt(2*pi*w)` with `d_minus=-k/sqrt(w)-sqrt(w)/2`. Check g nonnegative, integrate density in log-space to recover mass 1 and integrate `exp(k)*density` to recover mean normalized forward 1. Never clip a negative density or renormalize away a failure. Report finite-range mass and moment at +/-4 and +/-12; heavy tails outside the numerical integration range are a limitation. An independent finite-difference call-price second-derivative test validates the density. Finite price-level checks cover bounds, monotonicity, vertical slope bounds, convexity on common supported strikes; check total variance ordering at fixed k on expiry grid and a dense interpolated SSVI grid. Raw counterexample uses positive variance and slopes 0.7 but negative g: positivity is not enough.

## Reproduce

```powershell
python -m unittest discover -s tests -q
python scripts/phase2_validate.py
```

The script writes `docs/phase2_synthetic_results.json` and `docs/figures/phase2_surface.png`. It generates seven deterministic synthetic worlds entirely in memory, no external data. The test suite also includes analytic/finite-difference derivatives, equivalence of an SSVI slice to raw SVI, high-skew/near-bound wide-grid checks, leakage, exact-fit, invalid quotes, no-fit, no extrapolation and finite-difference density checks. Phase 1 tests remain intact.

## Synthetic experiments

- Flat: simple benchmark should not lose accuracy merely because another model is more complex.
- Exact SSVI: known shape and affine ATM total variance, recovery expected on both held-out strikes and entire expiry. This is an implementation check, not evidence of superiority.
- Mixture: 70% 15%-vol and 30% 40%-vol mean-one lognormal distributions; arbitrage-consistent but not exactly SSVI. Tests model misspecification.
- Noisy mixture: same truth, reproducible Gaussian 3-point errors and +25-point gross outliers every 19th mark, nonnegative synthetic observed price. Compare unseen observed and latent targets.
- Sparse mixture: remove interior training strike groups and thin remaining strikes; no target observations added to fitting.
- Short/wing stress: seven-day earliest maturity, wide log-strikes, higher and asymmetric volatility, including unidentifiable deep-OTM quotes.
- Invalid training quotes: inject two out-of-bounds OTM training marks per maturity. Exclusion explicit in IV diagnostics. Does not corrupt held-out target marks.

## Next steps and risks

NSE data permission remains pending; no empirical use, no historical calibration, no hedging profitability claims. Results from constructed worlds are not evidence of the distribution in India. Restricted constant-rho and phi shape may underfit real smile term structure; no pricing accuracy guarantee from no-arbitrage. OTM selection, equal normalized price loss and hyperparameter bounds need pre-registration on development data before any final holdout. Model-dynamics/sticky-strike and sticky-moneyness Greeks are separate from the static surface, deferred to the hedging phase. Do not introduce flexible SSVI, alternate losses, or more starts until real development evidence justifies complexity. Next: independent Heston pricing and numerical validation, subject to user approval, plus data access; retain both baseline and constrained SSVI. No live trading.

## Results summary (executed 24 December 2026)

Mean absolute error in index points. Every row uses identical held-out keys across all four models; models are priced from training-only parameters. “<0.001” indicates numerical recovery, not literally zero.

| Synthetic market | Common test marks | Flat | Quadratic | Raw SVI | SSVI |
|---|---:|---:|---:|---:|---:|
| flat | 104 | <0.001 | <0.001 | <0.001 | <0.001 |
| exact_ssvi | 104 | 148.813 | 5.343 | <0.001 | <0.001 |
| mixture | 104 | 47.453 | 8.313 | 1.004 | 2.342 |
| noisy_mixture | 104 | 49.490 | 9.982 | 5.083 | 5.323 |
| sparse_mixture | 104 | 41.950 | 12.536 | 4.842 | 3.026 |
| short_wing_stress | 124 | 226.717 | 8.859 | <0.001 | <0.001 |
| invalid_training_quotes | 104 | 148.813 | 5.505 | <0.001 | <0.001 |

Entire-expiry holdout: no options from the withheld expiration used for fitting. F/D supplied independently. Raw maturity interpolation is not constrained.

| Synthetic market | Common test marks | Flat | Quadratic | Raw SVI | SSVI |
|---|---:|---:|---:|---:|---:|
| flat | 80 | <0.001 | <0.001 | <0.001 | <0.001 |
| exact_ssvi | 80 | 120.254 | 9.868 | 8.817 | <0.001 |
| mixture | 80 | 42.053 | 14.617 | 6.408 | 1.862 |
| noisy_mixture | 74 | 43.342 | 14.330 | 5.733 | 4.001 |
| sparse_mixture | 80 | 36.506 | 18.199 | 8.329 | 2.044 |
| short_wing_stress | 86 | 118.526 | 23.689 | 16.448 | <0.001 |
| invalid_training_quotes | 80 | 120.254 | 9.976 | 8.817 | <0.001 |

- 748 common within-expiry held-out marks and 560 common whole-expiry marks across seven synthetic worlds (separate experiments, not independent historical observations). All 28 raw full-snapshot slice fits and seven joint SSVI full-snapshot fits succeeded; all seven whole-expiry experiments have all four models available. All three starts converged for each of the 28 full-snapshot raw fits and seven joint SSVI fits; convergence does not imply unique parameters (particularly flat case). No optimizer failures hidden in aggregate. Separate no-fit unit tests deliberately fail sparse inputs.
- 27 unit tests pass, including the Phase 1 QuantLib oracle test (2,700 comparisons). All 44 synthetic SSVI acceptance checks pass (42 per-scenario plus two exact recovery checks).
- 336,210 calendar comparisons on 31 maturities x 1,601 log-strikes across scenarios, zero violations. 347,417 SSVI butterfly g grid evaluations across those surfaces, all nonnegative. Additional density and discrete price shape audits passed. Maximum finite-range mass error at +/-12 was 1.28e-8, normalized forward moment error 4.78e-14.
- Raw SVI counterexample: 1,554 of 4,001 g values negative, minimum g=-3.3618, despite min variance 0.008 and wing slopes 0.7. The fitted raw slices in these seven fixtures happen to pass the checked shape/calendar grids; no global guarantee.
- Raw SVI has lower within-expiry MAE on clean mixture (1.004 vs 2.342) and noisy mixture (5.083 vs 5.323). The constrained joint fit beats raw SVI on sparse mixture (3.026 vs 4.842), and all three misspecified whole-expiry mixtures (1.862 vs 6.408; 4.001 vs 5.733; 2.044 vs 8.329). These outcomes are fixture-dependent, not sample inference. On the noisy mixture latent target, raw SVI MAE 2.336, SSVI 2.653; observed error is inflated by noise.
- Full-snapshot joint SSVI wall time approximately 0.99-2.27 seconds per four-expiry synthetic chain in this run, including training-IV selection. Raw total time 2.02-4.70 seconds across all four independently fitted slices. Not a production latency target. Keep failures, timing and optimizer costs for later measurement.

![Synthetic SVI and SSVI surfaces](figures/phase2_surface.png)

Exact machine-readable results: [phase2_synthetic_results.json](phase2_synthetic_results.json).
