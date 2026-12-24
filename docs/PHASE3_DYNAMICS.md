# Phase 3 - Dynamic pricing, simulation and synthetic hedging

**Status:** implementation and synthetic validation only. Built on the isolated Phase 2 extension branch; primary main branch remains frozen. All tests use in-memory synthetic data. NSE academic access/empirical-use gate still open, no market calibration, executable fills, real trading or economic performance claims.

## ELI5

A volatility surface describes the prices of options today. It does not specify how tomorrow's index price and tomorrow's volatility change together. Heston assumes two linked random processes, one for price and one for variance. Bates adds randomly timed jumps. Dupire local volatility instead assumes volatility is a deterministic function of the price level and time, chosen to reproduce today's smile. These different models can reproduce very similar prices but give different hedges and risk once the market moves. A hedge is an attempt to offset option losses with an opposite underlying position, not a profit promise.

## 1. Heston and Bates mathematics

Under risk-neutral proportional deterministic carry (forward-normalized price X):

- Heston: `dX/X = sqrt(v) dW_S`, `dv = kappa*(theta-v)dt + xi*sqrt(v)dW_v`, `corr(dW_S,dW_v)=rho`. `v0` today's variance, `theta` long-run variance, `kappa` reversion speed, `xi` volatility of variance, `rho` coupling of return/variance shocks. Volatilities are annual decimal units; variances are squared decimals.
- Bates: add independent compound-Poisson jumps `exp(Y)-1`, `Y ~ N(mu, sigma_J^2)` (mu is log jump mean, not simple return), intensity lambda per year. Subtract `lambda*(exp(mu+sigma_J^2/2)-1)` from risk-neutral relative price drift. Without compensation, the initial forward would not remain the correct expectation.
- Feller ratio `2*kappa*theta/xi^2`. If >=1, continuous CIR variance started positive stays positive under the usual CIR conditions. Below 1 zero can be attainable; this does NOT invalidate the pricing model. Record the ratio, do not impose Feller in calibration. Euler simulation uses full truncation; a negative raw discretization state is not a negative financial variance.

References: Heston (1993) [closed-form solution](https://doi.org/10.1093/rfs/6.2.327); Bates (1996) [jumps and stochastic volatility](https://doi.org/10.1093/rfs/9.1.69); [Lewis approach discussion](https://doi.org/10.1515/math-2017-0058), [Columbia notes on local/stochastic/jump models](https://www.columbia.edu/~mh2078/ContinuousFE/LocalStochasticJumps.pdf), [Dupire/Gatheral local variance](https://www.bayes.citystgeorges.ac.uk/__data/assets/pdf_file/0010/640477/SIFIN_Option_Pricing.pdf). QuantLib 1.44.1 independent reference.

### Fourier engine (`dynamics.py`)

Calculate characteristic function of log(S_T/F) using the stable little-trap form (complex square root, rationalized b-d, `expm1`/`log1p` to avoid cancellation); Bates multiplies characteristic function by independent compensated jump CF. The exact zero vol-of-vol branch uses deterministic integrated variance. For complex z: `b=kappa-rho*xi*i*z`, `d=sqrt(b^2+xi^2*(z^2+i*z))`, `g=(b-d)/(b+d)`. With `E=1-exp(-d*T)`, the log CF is `A+B*v0`, `A=kappa*theta/xi^2*((b-d)T-2*log(1+g*E/(1-g)))`, `B=(b-d)/xi^2*E/(1-g+g*E)`. For Bates add `lambda*T*(exp(i*z*mu-sigma_J^2*z^2/2)-1-i*z*(exp(mu+sigma_J^2/2)-1))` to A. CF normalization at z=0,-i explicit. No physical-return drift estimation.

For x=K/F, k=ln(x), Lewis control variate prices = Black value at expected integrated diffusive variance plus `D*sqrt(F*K)/pi` times the real integral of `exp(-i*u*k)*(CF_Black(u-i/2)-CF_model(u-i/2))/(u^2+1/4)`. Same correction for calls/puts. Gauss-Legendre panels from 0 to finite cutoff, narrow near 0, width 32 afterward, 24 nodes per panel. Price compares successively larger cutoffs up to 8192, checks bounds; only roundoff-range clipping allowed, no material violation hidden. Finite integration difference is a numerical diagnostic, not a rigorous global error bound. Adaptive near-zero conditional delta checks per path at increasing cutoff (max 8192); rejected states are not replaced with Black, zero or clipped delta. Delta is forward derivative at fixed variance/parameters, not a complete minimum-variance hedge.

### Calibration

Group call/put at identical strike in same fold, choose eligible OTM training marks and normalized residual `(theory-market)/(D*F)`. Fixed external synthetic forward and discount; no test-derived forward. Joint fit across distinct maturities (minimum two, >=3 identifiable training strikes per maturity; enough total observations for parameter count). Bounded nonlinear least squares, soft-L1 scale .001, three deterministic initializations, optional preceding eligible snapshot warm start **as an additional start**. Select minimum converged loss; recheck independent larger cutoff, reject no-fit, preserve per-start costs/status and normalized integration difference. Bound v0/theta .001-1, kappa .05-12, xi .01-2.5, rho -.95 to .95; Bates lambda 0-5, mu -.7 to .35, jump vol .01-.65. These constraints are numerical/design choices, not fitted empirical beliefs, and prevent exact xi=0 flat recovery in fit. Jacobian singular-value condition number is a local numerical identifiability diagnostic; optimizer convergence does not certify unique physical parameters. Sensitivity: scale .0002 alternative on the noisy sparse Bates fixture, not selected post hoc. Chronological synthetic v0 change .04 to .07 with old snapshot fit as optional seed.

## 2. Local volatility (`local_vol.py`)

Dupire local variance `sigma_loc^2(k,t)=w_t(k,t)/g(k,t)` in the proportional deterministic carry framework, with g the butterfly density factor from Phase 2. For a diffusion with zero carry/rate, w_t at fixed log-forward moneyness, smooth strike and piecewise maturity interpolation. Analytic t derivative, right derivative at interior knot, left at final knot; explicit short-end extension: all theta, psi and rho*psi scale linearly from earliest fitted maturity to origin. This is a modeling assumption not identified by data; avoids singular small-time extrapolation of original SSVI power law. No extension after last expiry, no negative density or negative local variance clipping.

Forward Dupire PDE solves normalized call c by `c_T=.5*sigma_loc^2*(c_kk-c_k)` with initial intrinsic payoff. Backward conditional PDE solves value for future payoff using the same diffusion operator in log spot, from expiry to hedge date. Finite uniform log domain, central stencil, midpoint variance, Crank-Nicolson with first two fully implicit steps, boundary intrinsic approximations, grid includes all known maturity and hedge knots. Independent refinement and comparison to analytic Black or surface prices; conditional delta = log-spot derivative / spot. Domain failure explicit. Only zero rate/carry synthetic PDE, no claim of stability for arbitrary fitted surfaces, no smooth local vol for atomic lattice.

## 3. Synthetic experiments and common hedge ledger

Five expiries 14,45,90,180,365 days; 31 log-moneyness strikes from -.30 to .30, calls and puts at each strike, same grouped strike holdout as earlier phases. NIFTY-sized synthetic F 24800..25600; fixed discount exp(-.06*T). Independent QuantLib generates Heston/Bates marks; flat, binary-event and local-surface truths independently constructed with Black formula. Noise scenario four-point Gaussian and +30-point gross outliers, nonnegative synthetic marks, thinned training strike groups; latent clean target tracked. Whole-expiry test omits day 90 from *all* training, target F/D external, uses interpolation for static models and joint dynamic models for pricing. Match test keys across models with available fits, record exclusions and no-fit counts. Do not interpret exact truth recovery as market evidence.

Worlds: flat (Black .2); regular Heston (.04,2.5,.04,.30,-.65); Feller failure (.045,1.4,.04,.65,-.7); Bates Heston (.04,2.5,.04,.35,-.6), intensity .75, log jump mean -.10, log volatility .12; noisy sparse Bates; fixed binary event day65 with mean-one independent .82/1.18 multiplier and .16 diffusion vol; local surface SSVI with theta=.05*T, rho=-.4, eta=.35. All parameters fixed before results. Compare existing ATM, quadratic, SSVI, eSSVI, lattice, Heston, Bates. On missing expiry, correct prices depend on event information unseen in remaining maturity knots; jump intensity alone is not an event calendar.

Monte Carlo `simulation.py`: Heston/Bates full-truncation CIR Euler with log-price correlated Brownian shocks; exact step aggregate independent compound-Poisson jumps conditional on counts; local-vol log Euler pre-step state and midpoint time. Rates/carry zero. Independent 40,000 paths, 64 and 256 steps; check standard errors, analytic price z-scores, martingale, negative raw variance-update fractions, mean jump count. Monte Carlo confidence intervals quantify sampling uncertainty, not discretization error; refinement not necessarily monotonic by sampling error. Also test deterministic variance and independent Merton mixture limits.

Hedge study: identical paths, same short one call premium from known synthetic truth, spot/strike 100, T=90/365, 1,800 paths, 192 steps, rehedge every eight integration steps (24 hedge intervals). No future marks. Unhedged; Black target's initial IV held fixed; Heston/Bates frozen v0; model delta with true path variance (explicit **oracle latent-state** control, not an observable NIFTY strategy); Dupire from initial training-only fitted SSVI; local truth PDE oracle in local-vol world. Conditional deltas use current spots/time and fixed initial fit; variance state only known to oracle. No live re-calibration or future data. Hedge premium used for Black IV benchmark because initial option premium is observed for hedge task; not used in held-out pricing task. Self-financing short-call, cash account at zero carry, costs 0 or 2 hypothetical bps of traded spot notional incl opening and liquidation, turnover/mean P&L, RMSE, 5% quantile, expected shortfall. No margin, funding, lot sizes, option spreads, tax or futures basis; **not an economic backtest**. No path removal or silent fallback when hedge fails. Pricing model error and hedge risk are distinct.

## 4. Results (24 December 2026)

**Synthetic gate passed; empirical-use gate still blocked.** 64 unit tests and all six synthetic acceptance checks passed. The independent QuantLib oracle completed 400/400 comparisons across eight regimes (both option sides, 14–730 days, strike/forward 0.7–1.35). Maximum absolute Fourier price discrepancy was 4.6553e-8 index points; normalized maximum 1.38674e-12. These are numerical accuracy checks, not tests of the Heston/Bates assumptions in NIFTY.

### Held-out pricing

Observed mean absolute error (index points). Lower is better. Same test keys across all seven models: 682 within-expiry and 434 whole-expiry, 1,116 per model. All seven models returned fits on every fixture. Within-expiry common coverage 682/700, whole-expiry 434/434; exclusions are recorded, not silently imputed. True prices of noisy marks are available only in simulation.

**Within-expiry**

| Synthetic world | ATM | Quadratic | SSVI | eSSVI | Lattice | Heston | Bates |
|---|---:|---:|---:|---:|---:|---:|---:|
| flat | <0.001 | <0.001 | <0.001 | <0.001 | 10.597 | 0.001 | 0.001 |
| heston | 42.269 | 0.895 | 4.247 | 0.392 | 10.392 | <0.001 | <0.001 |
| feller failure | 91.099 | 6.920 | 13.717 | 2.193 | 10.262 | <0.001 | <0.001 |
| bates | 63.212 | 3.356 | 5.634 | 2.459 | 10.130 | 5.494 | <0.001 |
| noisy sparse bates | 65.340 | 4.674 | 6.931 | 4.352 | 18.367 | 6.515 | 3.425 |
| event jump | 77.448 | 5.474 | 57.272 | 55.592 | 10.740 | 157.938 | 157.938 |
| local surface | 31.155 | 1.090 | <0.001 | <0.001 | 10.221 | 2.007 | 0.903 |

**Whole-expiry**

| Synthetic world | ATM | Quadratic | SSVI | eSSVI | Lattice | Heston | Bates |
|---|---:|---:|---:|---:|---:|---:|---:|
| flat | <0.001 | <0.001 | <0.001 | <0.001 | 22.856 | 0.002 | 0.002 |
| heston | 29.392 | 2.702 | 5.683 | 2.576 | 21.442 | <0.001 | <0.001 |
| feller failure | 67.625 | 12.473 | 19.256 | 10.568 | 21.846 | <0.001 | <0.001 |
| bates | 56.478 | 5.821 | 6.257 | 4.515 | 26.528 | 4.347 | <0.001 |
| noisy sparse bates | 57.306 | 6.691 | 8.866 | 6.239 | 28.401 | 7.830 | 5.219 |
| event jump | 375.373 | 406.782 | 412.425 | 411.692 | 441.572 | 531.006 | 530.130 |
| local surface | 26.206 | 1.818 | <0.001 | 1.509 | 25.989 | 0.459 | 1.477 |

Clean Heston/Bates recovery establishes implementation correctness under a matching truth. In noisy sparse Bates, the jump model within-expiry observed MAE is 3.425 points (latent 1.729), versus Heston 6.515 (latent 6.085) and eSSVI 4.352 (latent 3.319). The local-surface world favors the generating SSVI family. Heston and Bates fail badly on a known-time binary jump: constant intensity cannot locate a deterministic event. Quadratic and the lattice do much better within expiry but ALL models struggle when the event expiry is entirely withheld. More parameters do not guarantee better interpolation, much less predictive value. Flat-market fit is not exact for dynamics because of the positive lower bound on xi.

28 dynamic full/whole-expiry fits returned candidates; 81/84 starts converged, three nonconverged starts retained. Maximum normalized integration recheck difference 4.801e-17. Across the 14 full-snapshot fitted dynamic curves, 10,136 finite-grid calendar comparisons showed zero violations; none of the sampled normalized strike bound, monotonicity, spread or convexity checks failed. This finite-grid evidence is not proof for arbitrary extrapolation. Bates Jacobian conditioning is poor even with excellent price fit (e.g. 8.72e6 on Heston truth, 5.33e12 on Feller-failure truth); event fit can be rank deficient. A unique economic parameter interpretation is not warranted.

The alternative robust loss .0002 yields noisy Bates observed/latent MAE 3.461/1.766 on 100 dynamic-only heldout keys; DO NOT compare directly against 98-key common baseline. Warm-start as an additional candidate recovered the same synthetic v0=.07 but took ~0.42s vs ~0.35s cold; no speed improvement demonstrated. Timings are indicative on this machine.

### PDE, Monte Carlo and failure stress

| PDE world | coarse 201 x 80 MAE | fine 801 x 320 MAE | backward ATM absolute error |
|---|---:|---:|---:|
| flat | 0.004513 | 0.000285 | 0.001029 |
| skewed | 0.004823 | 0.000303 | 0.000952 |

At spot 100. Independent 40,000-path Monte Carlo per world/grid: all fine-grid prices within 1.54 sampling SE of the analytic value; finer time steps need not monotonically reduce measured error. Feller-failure negative raw Euler updates 5.59% (64 steps) and 3.50% (256 steps), no negative financial variance used. Bates mean fine jump count 0.187475 vs expected 0.1875. Severe variance-zero Heston conditional delta at 7 days rejects 5/9 states because cutoff convergence fails even at 8192; 30 days resolves up to 4096. This is an explicit numerical limitation, not missing data filled with a substitute model.

### Hedge experiment (2 hypothetical bps)

Terminal hedging P&L RMSE per single short call, spot 100; lower is better. Identically simulated market paths and initial premium within each world. No live futures, taxes, margin or funding.

| Hedge | Heston world | Bates world | Local-vol world |
|---|---:|---:|---:|
| unhedged | 5.536 | 5.948 | 6.364 |
| black initial iv | 0.924 | 2.494 | 0.825 |
| heston frozen variance | 1.000 | 2.658 | 0.885 |
| heston oracle variance | 0.993 | 2.714 | n/a |
| bates frozen variance | 1.000 | 2.671 | 0.892 |
| bates oracle variance | 0.993 | 2.712 | n/a |
| dupire fitted ssvi | 0.908 | 2.416 | 0.801 |
| dupire oracle surface | n/a | n/a | 0.801 |

Ordinary Heston and Bates deltas lose to initial-IV Black even on their own truth worlds. Local vol performs better in this experiment but not dramatically; it supplies dynamics implied by a surface rather than the true future stochastic variance. All models in the stated hedge universe completed; maximum self-financing ledger discrepancy 7.04e-14. Costs reduce P&L and this is not an alpha backtest.

### Exploratory follow-up: variance-adjusted diffusion hedge

We asked why an exact pricing model could lose to Black on hedge risk. From the continuous Heston diffusion, project the option shock onto the spot shock: the instantaneous diffusion minimum-variance hedge is V_S + rho*xi/S * V_v (zero carry), where V_v is sensitivity to variance rather than volatility. Ordinary delta holds variance fixed and misses this correlated source of risk. Analytic Fourier variance sensitivity was added and independently finite-difference tested. No jump correction is claimed; this is not the Bates optimum. Discrete trading and costs also make the instantaneous projection non-optimal in general.

| World / seed | Black initial IV | Ordinary Heston delta (oracle) | Projection (oracle) | Projection (frozen variance) |
|---|---:|---:|---:|---:|
| heston / 617 | 0.924 | 0.993 | 0.866 | 0.915 |
| heston / 1701 | 0.980 | 1.022 | 0.913 | 0.980 |
| bates / 1701 | 2.352 | 2.598 | 2.267 | 2.209 |

Seed 617 is the discovery sample; independent seed 1701 repeats the fixed hedge design. On the latter Heston sample, paired squared-error reduction vs Black for the oracle projection is 0.12654 (SE 0.02905; z=4.36). The frozen-variance version is effectively tied with Black in that sample. This is conditional synthetic evidence, not general statistical proof or feasible empirical evidence. Latent variance is unobservable; no estimation pipeline has been validated. Bates sample is exploratory misspecification stress only.

Full per-model/per-world diagnostics, per-start objectives, coverage, hedge tails/cost/turnover and parameters: [exact synthetic results](phase3_synthetic_results.json). [Projection follow-up](phase3_hedge_projection.json). [Figure](figures/phase3_dynamics.png) (log-axis MAE display floor 1e-5; boxplot outliers omitted visually, not excluded from ledger statistics).


## Reproduction

```powershell
python -m unittest discover -s tests -q
python scripts/phase3_validate.py
python scripts/phase3_hedge_followup.py
```

QuantLib and matplotlib needed for full independent validation (existing oracle optional dependency or local `.phase1_deps`). No new production dependencies. Exact report `docs/phase3_synthetic_results.json` and graph `docs/figures/phase3_dynamics.png`.

## Limitations before next phase

Prototype calibration is snapshot-specific, with heuristic bounds and starts, no empirical priors. Feller violation is not grounds to discard Heston, but low-variance short-time conditional Fourier delta can fail cutoff refinement (documented stress). Static arbitrage tests, simulated model matching and model-derived local volatility do not certify executable finance. True variance unobserved in NIFTY; state inference and lagged calibration must be predeclared for empirical hedging. Known-event timing requires independent data. Keep baseline plus variants, do not tune on test output. Next authorize data, freeze chronological protocol, compare all eligible models on common contracts/dates, then build futures hedge ledger with historical execution and conservative costs. If permissions are blocked, only synthetic work is authorized; do not repurpose audited market datasets.
