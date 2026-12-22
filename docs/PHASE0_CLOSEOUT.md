# Phase 0 – closeout and empirical-use gate

**22 December 2026 | Technical feasibility audit complete against the candidate inventory; empirical-use gate remains OPEN (blocked).** No pricing model, hedge strategy, or profitability test has been fitted or run. This closeout supersedes the intermediate acquisition counts in the earlier reports. It records achievements and blockers, not a claim of official exchange coverage or permission.

## Verified inventory and integrity

- 34/34 original files verified by SHA-256, no missing or altered inputs.
- Options: 6,317,955 rows, 2,958 observed sessions, 1,410,374 provisional mark-quality eligible observations. Recovered 14 missing-date archives; known dates absent from the candidate option panel: 12 of 2,970 currently corroborated sessions. This is 99.596% of the observed union, not proven official calendar completeness.
- Futures: 1,416/1,416 archives in the pinned unofficial mirror, 2020-04-13 through 2025-12-31; 4,248 distinct date-expiry records, three per date, no duplicates, positive volume and OI. 4,179 non-expiry marks; 69 expiry-day close/settlement differences.
- Rates: 694 independently verified auction-yield observations across 15 RBI handbook tables; 91/182/364-day proxies. Historical release timestamp unavailable; conservative 8-calendar-day lag and 28-day expiry of observations.
- All 1,107 modern-format futures rows pass the reported turnover/contract-lot sanity check; observed actual expiry matches listed expiry. 3,141 legacy rows lack directly reported lot size. Under documented exchange circular schedules and rounded reported turnover bounds, all 3,141 corroborate the circular-implied lot uniquely within the tested 25/50/75 candidates. This is an audit of plausibility, not authoritative contract metadata, and no missing lot is filled. Options lot metadata is still unavailable for most original candidate rows.
- Eight synthetic unit tests pass. No market-data licenses or commercial access were purchased.

## Candidate sample power (coverage, not outcomes)

| Cohort | Dates | Chains | Observations |
|---|---:|---:|---:|
| All eligible options | 2,958 | 31,376 | 1,410,374 |
| Rate proxy available | 2,957 | 23,059 | 1,373,088 |
| Rate proxy and at least 5 matched C/P pairs | 2,957 | 16,550 | 1,326,306 |
| April 2020–Dec 2025, any live futures match | 1,416 | 18,571 | 1,031,735 |
| Any live future plus rate proxy | 1,415 | 14,340 | 1,009,938 |
| Exact-expiry live future | 1,416 | 4,179 | 508,580 |

A stronger continuity diagnostic requires the option, rate proxy and same-expiry live futures close on every consecutive **known** calendar session. The resulting 508,069 observations comprise 46,650 uninterrupted runs across 73 distinct reported expiry labels. For one, five, ten and twenty-session horizons there are respectively 461,419, 367,159, 290,895 and 179,029 potential overlapping start observations. These are upper-level feasibility counts, not independent trades or executable entries. A horizon of h sessions requires h+1 marks, and gaps break runs. An exact expiry match does not prove time synchronization or valid lot sizes. Other maturities could require a separate basis-risk model. The continuity counts are not a frozen cohort or evidence of a trading edge.

## Data dictionary / unit boundaries

| Input | Key and units | Unknowns / guards |
|---|---|---|
| Options normalized yearly Parquet | date, reported expiry, strike (index points), CE/PE; OHLC/settlement in index points; raw source volume/OI; source path/hash | Daily date only; last execution and availability timestamp fields deliberately missing; no bid/ask or sizes. Contract lot and amendment identifiers not generally available. No assumption that volume/OI units are harmonized over formats. |
| Futures normalized Parquet | date, expiry; OHLC/settlement in index points; actual expiry, instrument ID and board lot in UDiFF; legacy turnover in reported INR lakh vs UDiFF reported INR | Preserve raw volume/OI; no synthetic continuous roll. Non-expiry eligibility excludes zero-day payoff. Legacy lot diagnostic does not populate lot_size. |
| Rates daily CSV | date, tenor days, auction and conservative availability dates; reported percent yield, continuously compounded annual decimal ACT/365 | Bounded interpolation, no missing/stale bracket extrapolation; not executable funding. |
| Calendar | observed option dates + corroborated missing dates, no weekday-only assumption | Not exchange-certified; do not impute prices. Superseded 2025 expiry labels require explicit contract amendment mapping. |

Reproduction requires local candidate files under the documented ignored paths. Run the original acquisition/audit scripts only for authorized sources, then:

```powershell
python scripts/phase0_integrity.py
python scripts/phase0_calendar.py
python scripts/phase0_futures.py --audit-only
python scripts/phase0_join_coverage.py
python scripts/phase0_continuity.py
python scripts/phase0_mark_consistency.py
python -m unittest discover -s tests -v
```

The consistency script checks adjacent price monotonicity, convexity using irregular strike spacing, parity-forward dispersion using an externally anchored discount factor, and bounds relative to exact-expiry futures closes. Its descriptive thresholds are not qualification rules; no violation is filtered. Local aggregate diagnostics, including quantitative price-derived consistency metrics, are kept in ignored outputs pending explicit approval for research publication. The every-pair median parity estimate uses all pairs only to diagnose marks; never use it to predict any of those same held-out options. EOD violations may reflect stale/asynchronous marks, tick rounding, illiquidity or noisy inputs; they are not executable arbitrage.

## Gate decision

| Item | State |
|---|---|
| Candidate inventory parsing, checksums, coverage, rate and calendar audit | Complete within documented source limits |
| Missing 12 option sessions and known special sessions absent from futures mirror | Identified, not repaired; no imputation |
| Official pre-2020 options cross-validation and complete dated contract spec/lot/expiry settlement | Unresolved |
| Rights for empirical comparisons, hedging simulations and publication of aggregate metrics | Awaiting written source clarification; [permissions audit and request draft](PHASE0_PERMISSIONS.md) |
| Synchronous quotes, bid/ask, historical execution cost and margin inputs | Not available; no executable strategy claim |
| Chronological splits and quality thresholds | Deliberately not frozen before a user decision and data-use resolution |

**Disposition:** the acquisition and feasibility investigation is complete for available sources; Phase 0 is **not passed** for empirical use. Do not fit to the candidate market files or run market-data P&L while the permissions and units gates are open. Official academic access request (drafted, not submitted) or licensed replacement data is the route to reopen the gate. The mathematical engine can be independently built and tested using clearly labelled synthetic inputs if the user separately elects to proceed, without claiming empirical results.

No next-stage models were implemented during this audit. Public release contains original code, source links and high-level feasibility information, not raw/reconstructed rows or detailed price-derived outputs.
