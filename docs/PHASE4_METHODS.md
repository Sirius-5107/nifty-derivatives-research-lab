# Phase 4 - empirical evaluation and futures hedge accounting

**Research in progress.** This branch contains reusable analysis code and numerical tests. Candidate historical data, fitted parameters, individual predictions, error summaries and market-derived reports are deliberately excluded from version control. Use the runners only with data for which the intended processing is authorized. See [Phase 0 permissions](PHASE0_PERMISSIONS.md). Daily data do not establish executable quotes.

## Research design

- Development years: 2014-2021; validation: 2022-2024; 2025 is a reserved final holdout. The exploratory runners reject a 2025 option-year request. Independent calendar and rate/futures source files may include that year, but are filtered before model fitting and scoring.
- Primary exploratory schedule: first observed session of February, May, August and November in each year. Separate follow-up schedule: first observed session of the remaining eight months in 2022-2024. The follow-up was chosen after the initial exploratory pass and is labelled separately; neither schedule is a final-test result.
- Within each snapshot the chain selection uses pre-existing mark-quality eligibility, bounded rate coverage and >=5 paired strikes / >=12 unique strikes before selecting one expiry nearest the midpoint of each of 7-14, 15-30, 31-60, 61-90 and 91-180 days. These are engineering choices, pending empirical protocol review. Excluding poor-quality target marks conditions the scoring sample on observed eligibility. It is not a real-time selection signal.
- Discount factors use the lagged local auction-yield proxy and log-discount interpolation. An independent same-expiry live futures close anchors the forward when available; otherwise use the median parity forward calculated from **training** call/put pairs, with at least three pairs and <=30 bps parity-forward median absolute deviation. Neither is proof of synchronized marks.
- Use grouped strike-rank folds: a strike's call and put are held out together. Restrict absolute log-forward moneyness to .25 and cap training strikes to 41 evenly spaced ranks per expiry; no extrapolation for constrained static models. The dynamic models may predict outside static support; report coverage and aligned comparisons, including failures.
- Whole-expiry holdout picks an interior expiry with independent forward closest to 55 days. Every target-expiry option mark is withheld. Conditional next-session repricing uses only the prior known session for fitting, but external current-day futures and rates for the target price. It is not a true overnight prediction or a next-day trade decision.
- The known-session union includes option, futures, spot calendar and documented audit gaps. A prior known session missing in either options or futures prevents a temporal comparison; a session absent from every input remains unknown.

## Model evaluation

`empirical.py` adapts Phase 1-3 models to actual daily chain schemas. Models: flat ATM Black, quadratic log-IV, SSVI, eSSVI, convex lattice, Heston and Bates. Independent no-fits are explicitly retained. `phase4_pricing.py` writes checkpointed aligned prediction rows, fit diagnostics, run summaries and mode/date status to ignored local output paths. A common set across all seven models can exclude difficult targets; pairwise comparison and individual prediction coverage are also essential. The denominator is the surviving selected target cohort, not all raw listed options.

`research_stats.py` compares paired absolute errors against ATM and quadratic on pairwise and all-model common support; both row-weighted and equally date-weighted errors are reported. It calculates contiguous moving-block bootstrap percentile intervals on calendar slots, including unavailable slots. Sparse dates and few effective blocks are flagged. Intervals are exploratory and unadjusted for the many comparisons, and should not be interpreted as confirmatory significance. The separate `phase4_stress.py` report stratifies common errors by maturity, absolute log-forward moneyness, option side, OTM status, forward source and development-period EWMA variance tertiles. It uses descriptive metrics, never chooses regime trading filters.

## Causal variance forecasts

`variance.py` estimates next-session physical variance using rolling 20/60-session realized variance, EWMA (.94), Gaussian GARCH(1,1), and log-variance AR(1) models with Kalman quasi-likelihood or particle filtering. GARCH and log-SV parameters are fitted on the development block only. The Kalman filter uses a Gaussian approximation to log squared returns; the particle filter updates 2,048 possible states using the Gaussian return observation likelihood, with systematic resampling below half effective sample size. Use only observed returns when constructing estimates, restart on gaps, and never fill missing returns or prices. Physical variance is a proxy and is not interchangeable with risk-neutral instantaneous Heston variance.

The primary forecast is next squared return, with one-step QLIKE and MAE/RMSE. Secondary 5/20-session mean future squared returns are overlapping. Rolling and EWMA hold their current conditional variance constant over the horizon; GARCH and log-SV propagate their conditional means. These are not forecasts of option prices. Annual variance metrics use 252 sessions per year; option maturities use ACT/365F. Error inference uses time-block comparisons against EWMA, with missing sessions preserved. The full known calendar is provisional.

## Futures cash ledger

`futures_ledger.py` implements signed option positions, an explicit next-session decision lag, integer futures lots, dated contract IDs, explicit same-day roll exit/entry marks, daily cash-settled variation margin, option premium and close/payoff cash flows, hypothetical fees/slippage, optional funding and margin reserves, and cash reconciliation. Missing marks, gaps, nonpositive or missing lot sizes and unsupported contract alterations fail explicitly. A non-empty description of the mark proxy is required. A hand-calculated artificial ledger is supplied in the tests. No executable bid/ask, exchange margin model, actual tax schedule, historical option-lot amendment map or empirical hedge performance is established by this module. Historical hedge P&L is not part of the released analysis.

## Reproduce (authorized local inputs only)

```powershell
python -m pip install -e ".[market]"
python -m unittest discover -s tests -q
$env:OPENBLAS_NUM_THREADS='1'
$env:OMP_NUM_THREADS='1'
python scripts/phase4_pricing.py --mode strike --first 2014 --last 2024
python scripts/phase4_pricing.py --mode expiry --first 2020 --last 2024
python scripts/phase4_pricing.py --mode temporal --first 2020 --last 2024
# Secondary exploratory sample, separate output names (run each mode)
python scripts/phase4_pricing.py --mode strike --first 2022 --last 2024 --schedule additional
python scripts/phase4_pricing.py --mode expiry --first 2022 --last 2024 --schedule additional
python scripts/phase4_pricing.py --mode temporal --first 2022 --last 2024 --schedule additional
python scripts/phase4_variance.py
python scripts/phase4_inference.py
python scripts/phase4_stress.py
```

See Phase 0 for expected local processed option/futures/rate paths and the spot calendar/audit artifacts. All derived outputs go to `outputs/phase4/` (Git-ignored). Do not upload files or results without resolving the source terms. Confirm permissions, freeze a final protocol, obtain reliable dated contract units and execution assumptions, and then compare implementable hedges before testing economic residuals.
