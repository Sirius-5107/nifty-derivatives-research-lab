# Phase 2 extension lab - exploratory branch (synthetic only)

The user asked to explore beyond the deliberately minimal Phase 2 family. This branch is a model-risk laboratory, **not a promoted replacement** for the baseline and not an empirical NIFTY study. All market scenarios are invented, and measured outcomes are produced only by the runnable scripts. Phase 0 authorization remains pending; no market files are read. Do not tune the final empirical test using these examples.

## Research questions

1. Can the constant-skew, fixed-exponent SSVI fail even when the true market is free of static arbitrage? Can extra parameters recover it? When do they worsen held-out expiry reconstruction?
2. Can an explicitly time-varying skew coexist with mathematical calendar and butterfly constraints?
3. Does a model-free convex call lattice fit structures that smooth smile families cannot represent? What does it sacrifice?
4. Does an alternative solver produce genuinely better fits rather than just more computation? Do derivatives/acceleration libraries help at scale?
5. What information about local volatility is identifiable from a static surface, and where does a piecewise maturity representation fail?

## Competing models

| Model | Parameters, n expiry knots | Role |
|---|---:|---|
| Original restricted SSVI | n+2 | Frozen comparator |
| Power SSVI | n+3 | Free power exponent, common skew |
| Extended SSVI | 3n | Vary both left/right wings across expiries, joint analytic constraints |
| Convex call lattice | n times number of grid knots (constraints reduce effective degrees) | Nonparametric diagnostic, discrete probability distribution |

### Free-exponent SSVI

Generalize Phase 2's phi to `eta / (theta^gamma * (1+theta)^(1-gamma))`, `0 <= gamma <= 1/2`, `eta^2*(1+abs(rho)) < 4`. `psi=theta*phi=eta*(theta/(1+theta))^(1-gamma)`. At gamma=1/2 this is exactly the original model. For positive theta: psi<=eta; `psi^2/theta <= eta^2` since gamma<=1/2; `(d psi/d theta)/phi = (1-gamma)/(1+theta)` is in [0,1]. These imply the original sufficient static conditions. Shape may still underfit if skew changes with maturity.

### Extended SSVI with conservative sufficient conditions

Read [Mingone (2022), global eSSVI](https://arxiv.org/abs/2204.00312) sections 2, 3, 5, [Cohort et al. (2018/2019), interpolation](https://arxiv.org/abs/1804.04924), and [Pasquazzi (2023), correction](https://doi.org/10.4236/tel.2023.135075). Do not use a claimed necessary-and-sufficient pairwise test merely because wing slopes and theta increase. The latter paper identifies an error in an earlier characterization. Here we enforce the **stronger sufficient** phi-nonincreasing condition, not the most general admissible eSSVI set.

Let `L=psi*(1-rho)`, `R=psi*(1+rho)` (twice the asymptotic total variance wing slopes), `psi=(L+R)/2`, `rho=(R-L)/(R+L)`. Store theta, L, R at each expiry, then interpolate each linearly. This interpolates theta, psi and rho*psi, not rho directly. Require:

- theta positive, nondecreasing; L/R positive and nondecreasing; psi/theta nonincreasing; L/R < 4.
- `psi*max(L,R)<4*theta` (strict Gatheral-Jacquier butterfly bound).
- Ratios psi/theta are nonincreasing inside each segment, since both interpolate linearly and the cross-product retains its sign. Wing monotonicity and theta monotonicity also survive interpolation. The product psi times each wing is convex along the segment because both are nondecreasing affine functions, so each endpoint bound implies the intermediate one. Thus the sufficient conditions persist inside the fitted maturity bracket.

Our own bounded constructive parametrization: generate nondecreasing L/R via fractions of remaining capacity 3.99, then choose theta above `max(previous_theta*psi/previous_psi, psi*max(L,R)/4*1.00001)` plus a positive slack. This is conservative, continuous with kinks, and restricts the eSSVI family. No maturity extrapolation; no wing extrapolation in prediction scoring. It isn't a direct reimplementation of all of Mingone's published parametrization or its exhaustive necessary-and-sufficient conditions. Dense grids check the implementation, not the theorem.

### Nonparametric call lattice (HiGHS)

On normalized strike x=K/F, model normalized call c=C/(D*F). On every maturity knot impose c(0)=1, c(x_cap)=0, adjacent slopes in [-1,0], nondecreasing slopes (convexity) and chronological nondecreasing normalized call values at each strike knot. A sparse linear program fits L1 absolute price residuals at training strikes by exact linear interpolation. Convert OTM puts via parity. All constraints stay valid under linear interpolation in normalized strike and normalized call time interpolation. Finite right support cap (at least 3 times forward) and atomic distribution are artificial; discrete probability weights are slope jumps, including the endpoints. This yields interpretable mass and first-moment identities, but rough implied vol, no smooth local volatility, potentially nonunique solutions, and a different objective from soft-L1. It is an experimental challenger/repair diagnostic, not an unconstrained neural or polynomial fit. No economic claim from a mathematical fit.

## Solver playground and optional dependencies

- SciPy bounded least squares with three deterministic starts. Power/eSSVI starts use the restricted fit on exactly the same training data; no held-out labels. Robust normalized OTM price objective, same soft-L1 scale .001. Shapes fit independently to snapshot; no warm-start from a future date.
- Differential evolution (SciPy) finite 35 generations, 5 population multiplier over seed-centered bounds; then local polish with seed plus evolutionary start. DE budget exhaustion labelled, not claimed global convergence. Compare independently recomputed common soft-L1 objective and held-out errors. Extra time and seed costs explicit. No unconditional promotion.
- Optional PyTorch L-BFGS with autodiff, bounded variables via sigmoid, float64, direct OTM Black-CDF calculation for objective and stable Black kernel for final independent repricing; 250-iteration/350-evaluation budget. A finite candidate is not certified optimizer convergence. No dependency for the validated baseline. In extreme tails direct CDF can lose precision; compare final objective using stable kernel.
- HiGHS via scipy linprog for lattice. Numba optional compiled density-grid audit, cold compilation cost and warm timings measured separately on same grid; not production latency. No need to install new system software. `pip install -e .[exploratory]` if optional libraries unavailable; existing Phase 1 oracle environment still needed for corresponding tests and plots.

## Synthetic design

Five expiries 0.04, 0.12, 0.30, 0.55, 0.90 years; fixed external synthetic F/D, 35 strikes and calls/puts per expiry; both sides held together. OTM eligible IV filter identical to Phase 2. Restrict all predictions to common support; compare same unseen strike keys, then hold out entire 0.30-year expiry. On remaining expiries use the same training strike subsets. No hidden option prices used to infer F. Scores observed and latent clean targets, failures retained. Cases:

- Restricted truth: nested recovery and possible overfit / interpolation penalty.
- Power truth: gamma .10 rather than .50, variable smile intensity across theta.
- Rotating skew: explicit eSSVI truth, negative front skew and positive back skew; sufficient conditions enforced by construction.
- Event variance: an ATM total variance jump before the central expiry, not predictable from remaining knots; affine interpolation necessarily smears event time.
- Jump mixture: mean-one independent binary 30% jump at T=.20, subsequent lognormal diffusion. This is a valid but deliberately exaggerated stochastic structure, non-SSVI; tests whether one smooth smile can reflect separated density modes.
- Noisy rotation: deterministic six-point Gaussian quote noise and 40-point gross outliers, zero floor; compare to latent truth.
- Sparse rotation: same noisy case, thin training strike groups drastically; no test leakage.
- Broken calendar: overwrite central maturity's observed total variance with 18% of its coherent latent value, causing inconsistent quotes. Compare residual to observed and latent targets, do not claim that a model can repair market data without uncertainty.

## Risk diagnostics and next research

Dense normalized log-strike/maturity calendar and g checks for smooth surfaces. Lattice atomic mass/forward moment, minimum probability and normalized calendar check. Compute local variance `partial_T w / g` (Dupire) as a **diagnostic** at fixed log-forward moneyness and under proportional deterministic carry; do not claim a tradable hedge or dynamic fit. Interpolated eSSVI is only piecewise differentiable in maturity; reject knot derivatives, out-of-bracket times and near-zero g. Event jumps show why a static surface alone cannot uniquely identify dynamics. Option-implied probabilities are risk-neutral; no physical forecasting claim.

Scope intentionally beyond Phase 2 but isolated. Candidate next work: finish sensitivity study on independent seeds, calibrate Heston on synthetic data, compare with a smooth local-volatility model only if needed for hedging, then actual date-based holdouts and trading-friction ledger after NSE permission. Keep restricted SSVI as frozen control; choose variants only using authorized development data and predeclared hypotheses. No profitability, predictive or empirical claims.

## Reproduce

```powershell
python -m unittest discover -s tests -q
python scripts/phase2_extensions_validate.py
```

Machine-readable output `docs/phase2_extensions_results.json`; report figure `docs/figures/phase2_extensions.png`.

## Executed results (24 December 2026)

All 33 unit tests pass (including original oracle). Eight synthetic worlds, 868 common within-expiry marks and 540 whole-expiry marks per model, separate test exercises. All 32 full and 32 entire-expiry model fits returned candidates; boundary status retained. All 28 explicit acceptance checks passed (3 x 8 per-world plus four nested-truth recovery). No empirical data.

### Unseen strikes

| World | Common marks | Restricted | Power | Extended | Lattice |
|---|---:|---:|---:|---:|---:|
| restricted | 110 | <0.001 | <0.001 | <0.001 | 9.041 |
| power | 110 | 10.381 | <0.001 | <0.001 | 9.268 |
| rotation | 110 | 55.342 | 45.107 | <0.001 | 8.038 |
| event | 110 | 8.673 | <0.001 | <0.001 | 8.138 |
| jump_mixture | 98 | 141.206 | 137.766 | 137.215 | 7.410 |
| noisy_rotation | 110 | 56.142 | 45.206 | 5.194 | 11.010 |
| sparse_rotation | 110 | 56.287 | 45.613 | 5.701 | 27.044 |
| broken_calendar | 110 | 82.894 | 76.035 | 54.850 | 61.389 |

### Entire central expiry withheld

| World | Common marks | Restricted | Power | Extended | Lattice |
|---|---:|---:|---:|---:|---:|
| restricted | 68 | <0.001 | <0.001 | 6.058 | 35.400 |
| power | 68 | 15.090 | <0.001 | 1.210 | 38.088 |
| rotation | 68 | 74.924 | 71.403 | 57.351 | 63.975 |
| event | 68 | 660.801 | 661.008 | 662.356 | 740.059 |
| jump_mixture | 64 | 881.914 | 874.180 | 876.774 | 1013.606 |
| noisy_rotation | 68 | 76.035 | 72.088 | 56.861 | 63.997 |
| sparse_rotation | 68 | 78.194 | 72.683 | 54.304 | 74.301 |
| broken_calendar | 68 | 971.409 | 957.093 | 972.407 | 892.103 |

All values mean absolute error in index points, observed target. For noisy and deliberately broken worlds see JSON for latent clean target errors. Near-zero signifies numerical recovery of a constructed truth, not real valuation accuracy. Main implications:

- On restricted truth, eSSVI fits the seen-expiry slices but loses 6.058 points on an unseen maturity; simpler model recovers the true interpolation. Flexibility has a price.
- On power truth, restricted SSVI loses 10.381 points and power SSVI recovers the truth, confirming failure specifically from the fixed exponent. Rotation requires varying skew: restricted 55.342, power 45.107 and extended <0.001 points; missing maturity still 57.351 points for extended due to an unseen kink.
- On noisy rotation, extended 5.194 observed MAE and 2.127 latent MAE vs restricted 56.142 observed and 55.374 latent. Sparse rotation: extended 5.701 vs restricted 56.287 observed. These are matched synthetic targets, not statistical estimates for NIFTY.
- On jump mixture, restricted 141.206, power 137.766, extended 137.215 vs lattice 7.410 points: ~94.6% reduction vs extended. All fail to reconstruct event maturity (874-1014 points), even with exact training quotes. Event-only world withheld errors ~661-740 points. Model sophistication cannot identify an unseen event schedule from an inadequate term grid.
- On intentionally broken calendar, models cannot fit inconsistent observed quotes exactly; extended 54.850 observed and 185.709 latent MAE in within-expiry test. The model restriction is not a guarantee of quote repair. With broken maturity fully withheld, observed error is ~972 points for eSSVI while latent error is 57.351; distinction matters.
- Across 3 smooth models x 8 dense surfaces: 912,912 adjacent calendar comparisons, zero violations; 936,936 g evaluations, zero negative beyond tolerance. Extended alone 304,304 calendar comparisons. The lattice min probability atom is -8.1e-10 (floating numerical tolerance, not exact positivity); max forward moment error 3.34e-16. Analytic constraints apply under normalized deterministic carry, not trading arbitrage.

### Distribution comparison (jump mixture, T=.30)

| Risk-neutral CDF threshold S_T/F | True | Restricted | Power | Extended | Lattice |
|---|---:|---:|---:|---:|---:|
| 0.8 | 48.12% | 28.93% | 28.95% | 28.68% | 47.70% |
| 1.0 | 50.02% | 49.60% | 49.61% | 49.09% | 50.03% |
| 1.2 | 57.87% | 70.73% | 70.71% | 70.40% | 59.17% |

These are exact synthetic risk-neutral probabilities, not forecasts for India. Smooth smile fits underestimate the synthetic downside CDF at 0.8 by ~19 percentage points, even while satisfying static constraints. Lattice tracks the CDF closer but is atomic and the far tails are not identified by the price observations.

![Density and CDF comparison](figures/phase2_extension_density.png)

### Alternative optimization and acceleration

| World / solver | Normalized robust cost | Test MAE (points) | Status |
|---|---:|---:|---|
| rotation / scipy | 0 | <0.001 | ok |
| rotation / de | 0 | <0.001 | de_budget_ok |
| rotation / torch | 3.80601e-09 | 0.155 | torch_candidate_not_convergence_certified |
| noisy_rotation / scipy | 1.08934e-05 | 5.194 | ok |
| noisy_rotation / de | 1.08934e-05 | 5.194 | de_budget_ok |
| noisy_rotation / torch | 1.08953e-05 | 5.185 | torch_candidate_not_convergence_certified |

DE did not improve on the nested SciPy seed on either tested case; finite-budget DE status is explicit. PyTorch returned a finite candidate, not a convergence-certified result. On noisy rotation its slightly smaller test MAE is not evidence of a better optimizer: its training objective is slightly worse. Numba (recorded run): 500,000 points; cold 0.352s, warm 0.00298s vs NumPy 0.02865s, 9.6x speedup in this narrow kernel, max difference 4.4e-16. Timings vary by machine and run; no whole-pipeline acceleration claim.

![Surface comparison](figures/phase2_extensions.png)

The tested restricted/power/extended family remains a smooth parametrization, not a jump or stochastic model. The branch demonstrates both failure and recovery in specific constructed settings. Keep the original validated main branch unchanged pending user review.
