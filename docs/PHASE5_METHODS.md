# Phase 5 — paired hedge evaluation and execution readiness

**Status: implementation and synthetic validation; no historical hedge P&L yet.** Phase 4 pricing is exploratory; the reserved 2025 option panel remains sealed. Source-use terms and contract-level metadata remain unverified. Do not claim daily closes are fills. See [contract metadata](PHASE5_CONTRACT_METADATA.md) and [source-use gate](PHASE0_PERMISSIONS.md).

## Research question and pre-run decisions (25 December 2026)

Does a smile-aware or stochastic-volatility delta improve hedging or net marked outcomes compared with the Black delta using the option's observed prior-session IV? The user selected highest average net marked P&L as an **exploratory** ranking, not a selection criterion for a live strategy; report hedge risk, signed mean, costs, turnover and tail as separate endpoints. Long and short exposures are always separate. The user also selected equal priority for three subsequent hypotheses: volatility risk premium, surface residual relative value, and skew/term structure.

Provisional design fixed before historical hedge results: validation 2022–24, one independently specified first known session of each calendar month, an eligible same-expiry future and the closest listed actual expiry to 30 calendar days within 21–45 days. Select the call/put pair with strike nearest the independent forward on the information session. Ties are deterministic. Open next known session; hold five further sessions and close pre-expiry. No reroll to an easier contract if later marks are missing. A side missing a mark rejects its path; other side can survive and is reported separately. A missing first scheduled date is not replaced. This sparse monthly cohort is an engineering pilot, not the opportunity set of any trading system. A separate frozen non-overlapping higher-frequency protocol would be needed for an economic study.

For equal model comparison, use the same option side, strike, expiry, marks, initial exposure, holding horizon, information timestamps and costing. Refit on each information day's available chain; target option mark is allowed for hedge estimation on that day's close, never a future mark. All deltas execute at next-session close proxy, not immediately. Compare both one and ten option lots, long and short separately. Same-expiry futures only (basis/roll research is separate; ledger supports explicit rolls but not contract-lot amendments). No exercise or margin-accurate returns. Hypothetical friction scenarios: zero, option 5 bp fee + 10 bp slippage on premium, future 0.5 bp fee + 0.5 bp slippage on futures notional, and 3x these assumptions. These are engineering sensitivities, **not** estimates of historical NSE charges, taxes, actual spreads, or fills. No interest credited to an arbitrary large capital base; report discounted-futures-hedge cash outcomes in points per underlying unit, not percent return. Funding and exchange margin are standalone prerequisites for investable returns.

## Model arms

Observed IV Black (primary), flat ATM Black, quadratic stick-to-log-moneyness and sticky-strike, SSVI sticky-log-moneyness, eSSVI sticky-log-moneyness and sticky-strike, Heston and Bates frozen-state. Unhedged control always included. Sticky strike holds the option's IV fixed during underlying bump; sticky log-moneyness moves along fitted smile; frozen-state dynamic delta keeps state/parameters fixed. Derivatives checked against finite differences; unsupported strike/expiry or failed fit returns a no-fit instead of model fallback. Convex lattice is not a differentiable hedge arm. Same-expiry future means no speculative cross-expiry carry transformation in this pilot. A separate minimum-variance delta trained only on historical spot/IV co-movement is a logical future challenger, not yet built.

## What the code does

- `contract_metadata.py`: exact expiry, side, strike, dated source evidence, official-circular consistency, rejected missing/overlapping lot records.
- `hedge_models.py`: causal delta conventions and numerical checks.
- `hedge_study.py`: frozen pair selection; signed per-unit ledger outcomes; common/pairwise cohorts, failure counts, P&L ranking, mean/RMSE/dispersion/tail/cost/turnover. Zero-target RMS includes carry and risk premium, not pure hedge dispersion. Marked P&L is not alpha and high mean alone may reflect directional exposure or short-tail risk.
- `hedge_pipeline.py`: construct episodes from exact independent marks and explicit lots; missing known sessions and multiplier changes fail closed. Evaluate by side, lot size, cost scenario and model. Paired equal-date loss/mean differences use moving blocks of 1/2/4 monthly slots, missing slots retained; intervals are exploratory and unadjusted. No-fit models can shrink common comparisons; show pairwise coverage and full planned calendar attempt log. Worst-5% mean is descriptive, especially on a tiny sample.
- `hedge_data.py`: strict adapter for independently verified, authorized normalized input; no automatic reuse of the incomplete historic candidate schemas. Permission record checked before price-file loading; it records independent review, cannot grant or authenticate permission. The data owner must authorize use. No 2025 dates read by the hedge runner.

## Reproduction

Synthetic only (no market reads):

```powershell
$env:OPENBLAS_NUM_THREADS='1'
$env:OMP_NUM_THREADS='1'
python scripts/phase5_synthetic.py
python -m unittest discover -s tests -q
```

The artificial scenario fixtures use deliberately invented option prices, paths, lots and calendar; not evidence of actual returns. Run outputs are under ignored `outputs/phase5/`.

After independent source-use review and verified calendar/metadata, a local normalized input adapter accepts:

- `calendar.csv`: date (ISO date; complete independently verified study calendar, 2022–24).
- options Parquet: `date`, `actual_expiry` (ISO date strings), `strike`, `option_type`, `close`, `eligible` (boolean as-of mark eligibility), `discount` (lagged discount factor), `actual_expiry_verified` (boolean from independent review).
- futures Parquet: `date`, `actual_expiry` (ISO date strings), `close`, `eligible`, `actual_expiry_verified`. Futures keys derived only after expiry identity verification.
- dated lot metadata CSV schema in [contract metadata](PHASE5_CONTRACT_METADATA.md).
- local source-use review JSON: `source`, `permission_reference`, `reviewed_by`, `review_date`, `calendar_reference`, `contract_reference`, `offline_historical_hedge_research_permitted`. Only create based on actual source confirmation; not a self-authorization mechanism. No raw inputs or review record tracked in Git.

The authorized runner accepts explicit paths; do not run against the unresolved Phase 0 candidate corpus:

```powershell
python scripts/phase5_hedges.py --calendar <verified_calendar.csv> --options <authorized_options.parquet> --futures <authorized_futures.parquet> --lots <verified_lots.csv> --review <reviewed_permission.json>
```

Readiness remains blocked on independently verified option actual expiry/dated lots and source-use approval. Even after an authorized daily marked study, timestamped executable bid/ask, contract fee/tax schedule, position margin and funding are necessary for credible net economic returns. No assertive profit claim, no held-out final year use, no strategy selected because it happens to top the exploratory mean ranking.
