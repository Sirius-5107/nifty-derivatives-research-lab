# Phase 0 — integrated daily data audit

**22 December 2026 | Candidate data only; gate not yet closed.** No model has been fitted, and no hedging or trading return has been measured. This report updates [the initial audit](PHASE0_AUDIT.md); preserve its original counts as the before-recovery comparison.

**Update:** [Phase 0 closeout](PHASE0_CLOSEOUT.md) supersedes intermediate futures, calendar and joined counts.

## What we did, and why

Four parallel workstreams: recover and normalize the historical option panel; acquire dated futures contracts for hedging; construct a bounded INR discount-rate proxy; reconcile exceptional trading sessions and contract conventions. This is a feasibility test, not a search for the best model or a profitable sample.

| Options diagnostics | Initial | After missing-date recovery |
|---|---:|---:|
| Raw observations | 6,288,577 | 6,317,955 |
| Distinct dates | 2,944 | 2,958 |
| Preliminary eligible observations | 1,403,402 | 1,410,374 |
| Matched call/put strike groups | 515,082 | 517,622 |
| Date-expiry chains with at least five matched strikes | 17,100 | 17,175 |

Fourteen recovered daily archive ZIPs add 29,378 rows; no existing trade date is overwritten. Source filename, SHA-256 and source labels travel with each row. Duplicate or invalid keys fail normalization. Initial seven-date cross-check matched 14,703 option records. The calendar audit identifies at least 2,968 corroborated F&O dates; ten lack option records. Thus 2,958/2,968 = 99.66% of the currently corroborated universe, not proven exchange-wide completeness. Historical timestamps and executable quotes are unknown. A date is not a timestamp. The eligibility screen is **provisional**, based on positive volume, valid OHLC and positive time-to-expiry, not a performance filter.

## Treasury-bill rates

The DBIE-derived 91-, 182-, and 364-day primary-auction cutoff yields were compared to 15 official RBI Handbook tables: all 694 parsed auction observations matched exactly. These are retrospective source vintages; actual historical publication timestamps were not recovered.

| Tenor | Valid auction observations (2014–25) | Nonstale calendar days (of 4,383) |
|---|---:|---:|
| 91 days | 618/622 | 4,382 |
| 182 days | 522/524 | 4,375 |
| 364 days | 523/523 | 4,375 |

Use auction date + 8 calendar days as a conservative availability proxy (not a guarantee), and disallow rates older than 28 days. Convert annual simple percent yield y to continuous decimal via log(1 + (y/100) T)/T, T = tenor/365. Flat 91-day zero rate at shorter maturities; linearly interpolate log discounts between observed tenors; no extrapolation beyond 364 days nor missing brackets. This is neither a fully bootstrapped government yield curve nor executable funding. The maturity boundary is an explicit feasibility limitation, not a filter chosen for favorable performance.

Sources: [RBI Handbook example](https://www.rbi.org.in/scripts/PublicationsView.aspx?id=24043), [DBIE mirror](https://measure.thisindianlife.today/data/rates-tbill-91/), [MoSPI catalog, p. 102](https://www.mospi.gov.in/sites/default/files/publication_reports/Compendium_of_Datasets_and_Registries_in_India_2024_0.pdf#page=102). All 15 table IDs and source URLs are in the acquisition script and manifest.

## Futures and economic feasibility

The pinned third-party archive mirror contains 1,416 days (2020-04-13 through 2025-12-31; approximately 1,057 MiB of ZIP transfers); it is not an official calendar. Preserve each separately listed future rather than make a synthetic continuous price. The script checks ZIP blob identity against the inventory, date, expiry, duplicates, volume, internally consistent OHLC and non-expiry marks. It caches normalized daily chunks; interrupted runs can resume. Legacy archives lack a verified lot size; UDiFF includes contract-specific lot size, which can differ across simultaneously listed expiries. Preserve raw volume/open interest units. A daily closing mark is not necessarily the clearing settlement price, especially at expiry. See [NSE Clearing settlement price](https://www.nseclearing.in/clearing-settlement/equity-derivatives/settlement-price).

**Acquisition result:** 2024 and 2025 complete *against the pinned mirror inventory* (246/246 and 248/248 dates, no download failures). With earlier samples, 515 dates, 1,545 contracts, exactly three per date, no duplicated keys and positive volume/OI throughout. 1,521 non-expiry rows pass the preliminary screen; 24 expiry-day marks differ from settlement, zero non-expiry differences. All 1,107 modern-format rows pass the turnover/lot units check, with actual expiry equal to reported expiry in this sample; 438 legacy rows lack lot sizes. The remaining 901 mirror archives have not been acquired. The inventory also lacks at least seven known F&O sessions during its date range, so completion of its inventory will still not establish official calendar completeness.

| Joined diagnostic cohort | Dates | Date-expiry chains | Option rows |
|---|---:|---:|---:|
| Eligible option panel | 2,958 | 31,376 | 1,410,374 |
| Available rate proxy | 2,957 | 23,059 | 1,373,088 |
| At least five paired strikes and rate proxy | 2,957 | 16,550 | 1,326,306 |
| Candidate window Apr 2020–Dec 2025 | 1,416 | 18,571 | 1,031,735 |
| Any live futures match (currently acquired) | 515 | 6,282 | 438,944 |
| Exact-expiry futures match (currently acquired) | 515 | 1,521 | 214,968 |
| Any live future and rate proxy | 514 | 4,878 | 430,071 |

These are option rows and chains, **not trades or independent samples**. The rate proxy covers 97.36% of eligible option rows, but only 73.49% of chains (many long maturities have few strikes). Complete remaining years before selecting evaluation dates. See [aggregate diagnostics](phase0_integration_summary.json).

The join audit counts candidate date-expiry chains with a rate bracket, spot reference, any same-date live future and an exact-expiry future. An exact-expiry future supports a forward comparison; a different-expiry future is only a potential hedge with basis risk, not a directly interchangeable forward. The count uses reported expiry keys and is provisional pending amendment history. Same-date joins do not prove prices were observed simultaneously or could have been executed.

## Reproduction

From the repository root, with the initial raw files from the source manifest in their specified local paths and Python 3.13 (pandas, numpy, requests, pyarrow, lxml):

```powershell
python scripts/phase0_audit.py
python scripts/phase0_options.py
python scripts/phase0_rates.py
python scripts/phase0_calendar.py --fetch
python scripts/phase0_futures.py --plan-only
python scripts/phase0_futures.py --year 2025 --year 2024 --workers 4
# Resume remaining inventory when permitted:
python scripts/phase0_futures.py --workers 4
python scripts/phase0_join_coverage.py
```

Outputs: local processed Parquet/CSV under data/processed; local file-level and provenance manifests under data/raw and data/processed; aggregate diagnostics under outputs. The public repository contains code and aggregate reports, not source market records. Research use and redistribution rights remain unresolved; obtain an authorized source or permission before treating these candidates as production or publishable market-data-derived estimates.

## Decision gate and next steps

1. Complete the archive inventory, check the ten missing sessions and validate expiry amendments and historical lot sizes with official records; don't forward-fill missing option prices or blindly apply current expiry rules.
2. Obtain data-use clarification, especially the Hugging Face repackaging, and validate pre-April-2020 archives against an authorized source. The 2014–25 panel is a candidate pricing study only; the matched-futures sample is shorter.
3. Freeze chronological splits and maturity/quality thresholds without examining model performance. Separate longer-window pricing research from shorter-window hedging research. Use explicit session-lag execution assumptions for daily EOD marks; without timestamped bid/ask data, all economic results remain hypothetical.
4. Only then implement/test Black-76, implied volatility and Greeks, parity-inferred forwards with external rate proxy, bounds and convexity diagnostics. Avoid fitting a model to the same prices used to claim predictive accuracy.

Source access, exact observation times, lot-size history, expiry settlement and realistic friction inputs remain unresolved. No claims about profitability, trade counts or model-ranking results are justified.
