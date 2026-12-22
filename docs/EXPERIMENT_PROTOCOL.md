# Pre-analysis design draft

Freeze versioned protocol after Phase 0 data audit and before looking at comparative outcomes. Do not alter frozen baselines or final holdout to rescue results. Proposed primary endpoints below can be revised with an explicit decision log **before** observing results.

## Hypotheses

H1: SSVI reduces held-out price MAE compared with the practitioner Black baseline while avoiding model-generated static arbitrage violations.
H2: Heston adds incremental unseen pricing value versus simple Black/practitioner and SSVI benchmarks, with stable parameters and acceptable failure/runtime. It may fail H2 while still being useful as a dynamic hedge.
H3: A model-aware delta yields lower hedge RMSE or expected shortfall after costs than the ordinary Black hedge on the exact same exposures.
H4 (conditional): independently estimated pricing residuals predict subsequent delta-hedged outcomes net of realistic execution costs beyond matched controls. H4 is not established by H1–H3.

## Experimental design

- Train/validation/test are contiguous time blocks; final test is not used for architecture, thresholds, features, repairs or weights. Target 2025–2026 as final holdout only if coverage supports it and before fitting, otherwise record revised dates. Purge overlapping outcome horizons / expiry groups across split boundaries. Rolling or expanding past-only fitting where necessary; transformations fit inside relevant training split.

- Use deterministic within-day contract folds by strike/maturity; hold out both calls and puts at the same K/T to prevent direct parity leakage. For whole-expiry holdouts, retain no target-expiry option marks in estimation. Use only training marks for a parity-implied forward.

- For temporal tests freeze estimation as of prior observations; if new forward is observed on test day then call prediction conditional repricing, not an overnight trade signal. Do not allow the target option price, future marks, revised data or future calendar observations into signal construction.

- Use identical test rows, model weight definitions, fit budget and primary data flags. Report each model's failure rate, common eligible intersection and all-eligible coverage separately; don't let difficult contracts disappear. Separate development tuning from final evaluation and keep grid small.

- Compare primary MAE in index points and scaled by training-known forward; secondary RMSE, median AE, held-out IV error on valid inversions, bid/ask inclusion and spread-normalized absolute error only where quotes genuinely available. Use robust calibration loss on normalized price errors with pre-specified weighting and caps; vega weighting can destabilize very low-vega points. Report error by moneyness/maturity/liquidity. No percentage-price metric as sole objective for near-zero premiums.

- For Heston record initial variance, kappa, theta, xi, rho, integration tolerances, boundary flags, seeds, objective and runtime. Assess multistart sensitivity, price stability vs parameter stability. For SSVI report sufficient-condition satisfaction and finite-difference price convexity, slope, normalized calendar consistency at fixed forward log-moneyness under stated assumptions, and tail checks. Raw cross-expiry call prices need not follow naive calendar monotonicity with changing forwards/discounts.

- Density: use arbitrage-consistent curve curvature, discount normalization, implied first moment and explicit extrapolation/tail assumptions. Realized variance and implied risk-neutral variance use matched time windows; include overnight moves and correct non-overlapping horizon inference.

## Numerical acceptance checks

Known Black prices and limiting payoffs; C−P = D(F−K); bounds; synthetic IV round-trip within tolerance where identifiable; finite-difference vs analytic Greeks at moderate and stressed inputs; option price monotonicity in strike for calls and convexity; Heston deterministic variance limit, integration grid/tolerance convergence, comparison with independent engine; SSVI constrained parameterization and dense grid with tests at wings. Choose numerical tolerances in Phase 1 using price scale and reference accuracy, not trading outcomes. Synthetic data validates math, never market profitability.

## Hedge experiment

Fixed cohort and horizon from liquid observations; one eligible episode per contract/start rule to avoid millions of overlapping pseudo-independent trials. Report gross hedge error, net P&L attribution, mean signed residual, RMSE, standard deviation, quantiles/expected shortfall, turnover, funding, margin peak, drawdown and sample counts. Hedge every eligible daily decision at next permitted observed price, use consistent units, liquid futures and documented rollover; compare unhedged, Black, practitioner, SSVI and Heston. Benchmark net P&L using identical option positions, marks and accounting. Proposed materiality criterion: 10% relative reduction in hedge RMSE with no higher estimated cost (or pre-specified tail-risk objective with transparent cost tradeoff). Pricing target likewise illustrative 10% relative MAE improvement; report effect intervals rather than demand arbitrary significance. Both thresholds must be finalized before experiments.

## Statistical inference

Calculate paired daily/episode loss differences, not independent contract-level t-tests treating all options as independent. Use time-block or expiry-cluster bootstrap (consider overlapping horizons and two-way dependence); report intervals, effect sizes, sample size/effective sample and sensitivity to block length. Pre-register small hypothesis family, identify exploratory analyses and adjust multiplicity where making simultaneous claims. Stress stratifications fixed before final evaluation. No selection on final-test metrics.

## Conditional trading hypothesis

Economic mechanism: temporary liquidity/demand-driven relative pricing distortions might be distinguishable from risk premium and noise. Define residual R = market mark − fair value estimated excluding target contract. Only with eligible quote observations, compare predicted gains against entry/exit spread and costs. Generate decisions using time-known candidate marks; observe next executable quote, do not fill at stale mark. Restrict risk using documented option exposures, delta hedge and conservative risk/capital constraints; no uncovered short-options alpha claim. Test fixed residual ranking versus matched eligible controls by expiry, moneyness and liquidity, control for broad IV level and exposures; test both sides separately, quantify tails and concentration. Freeze entry/exit and sizing before final sample. Record opportunity and executed counts, days/expiries, P&L per capital unit, annualized returns with stated denominator, Sharpe with drawdown and tail metrics, turnover, cost breakdown, 1.5x/2x cost and liquidity sensitivities. Do not treat a handful of lucky trades or a few rupees on a large capital base as meaningful.

Aspirational decision bar, not an expected outcome: economically meaningful net excess return (e.g. 5% annualized above appropriate cash benchmark), credible risk-adjusted performance (e.g. Sharpe around 1 or better), tolerable tail/drawdown and resilience to costs; finalize risk/capital targets after Phase 0 and before strategy tests. An inconclusive or failed result is recorded. No capital deployed. A model may improve hedge economics without delivering alpha.
