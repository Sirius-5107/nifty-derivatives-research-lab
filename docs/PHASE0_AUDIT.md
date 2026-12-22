# Phase 0 — Daily NIFTY option data feasibility audit

**Status: candidate panel validated on sampled dates; feasibility gate remains conditional.** 22 December 2026. No pricing model was fitted and no hedge or trading result was measured.

**Update:** [Integrated Phase 0 audit](PHASE0_INTEGRATION.md) records the subsequent 14-date recovery and joined rate/futures coverage. The numbers below are retained as the original pre-recovery audit.

## Sources and access

- [NSE reports](https://www.nseindia.com/all-reports-derivatives) and [NSE historical research data list](https://nsearchives.nseindia.com/web/sites/default/files/inline-files/Data%20list%20under%20NSE%20Data%20Sharing%20Policy%20for%20Research%20and%20Analysis_20250728.pdf): primary references. Direct archive attempts returned HTTP 403/503 or timed out, including on the alternate archive hostname. Full direct historical coverage is not verified.
- [Hugging Face rissin/nse-options-intraday](https://huggingface.co/datasets/rissin/nse-options-intraday): downloaded all 12 daily NIFTY annual Parquet files (2014–2025). The data carries `nse_bhavcopy_legacy` and `nse_bhavcopy_udiff` source labels; the dataset license is listed as `other`. The seven sampled reconciliations below support numerical fidelity on those dates, not independent verification of the entire historical panel or permission to redistribute.
- [NSE-FNO-Data-bank](https://github.com/SantoshSrinivas79/NSE-FNO-Data-bank): third-party mirror of NSE daily ZIP files, reports coverage from April 2020. Downloaded seven comparison days and fourteen gap days. It is not NSE itself. The mirror explicitly distinguishes its code license from market-data rights. Raw ZIPs, Parquets and extracted CSVs are local and Git-ignored.
- Yahoo Finance `^NSEI` through yfinance: 2,948 daily spot dates, 2014-01-02 to 2025-12-31, used only as an independent calendar cross-check; not a verified exchange calendar and not used to replace missing derivative prices.
- [NSE research data access](https://www.nse.in/static/research/initiatives-data-for-research) offers a research application route. The current NSE research list identifies historical F&O reports among freely available research data. The [NSE data usage and sharing policy](https://nsearchives.nseindia.com/web/sites/default/files/inline-files/NSE_DataUsageandSharingPolicy.pdf) imposes restrictions on licensed-data handling/redistribution. The exact permitted use of the candidate repackaging and eventual public research outputs still needs clarification; do not publish raw or reconstructed contract-level datasets.

## Annual panel diagnostics

| Year | Option rows | Observed dates | Positive-volume rows | Preliminary eligible rows | Matched C/P strike-date-expiry pairs |
|---|---:|---:|---:|---:|---:|
| 2014 | 474,968 | 243 | 54,666 | 53,586 | 19,307 |
| 2015 | 533,036 | 247 | 53,271 | 51,982 | 19,429 |
| 2016 | 514,250 | 246 | 54,388 | 53,100 | 20,790 |
| 2017 | 527,414 | 248 | 55,774 | 54,484 | 20,925 |
| 2018 | 566,450 | 246 | 62,844 | 61,373 | 22,773 |
| 2019 | 770,090 | 244 | 80,807 | 76,611 | 27,758 |
| 2020 | 704,326 | 237 | 113,373 | 106,622 | 36,537 |
| 2021 | 508,500 | 246 | 156,451 | 148,430 | 55,092 |
| 2022 | 562,041 | 248 | 209,037 | 199,907 | 70,102 |
| 2023 | 339,069 | 245 | 177,522 | 169,731 | 61,125 |
| 2024 | 394,150 | 246 | 214,263 | 204,812 | 75,677 |
| 2025 | 394,283 | 248 | 231,973 | 222,764 | 85,567 |
| **Total** | **6,288,577** | **2,944** | **1,464,369** | **1,403,402** | **515,082** |

The preliminary eligible count requires a valid NIFTY call/put key, positive strike, trade date strictly before expiry, positive volume, positive and internally consistent OHLC, and no duplicate keys. This is a diagnostic screen only, not the finalized research cohort. Excluding expiry day at this stage avoids a zero-time pricing input; expiry payoff handling belongs in the ledger. No model-based screen or profitability threshold was used. All observed dates retain at least one preliminarily eligible row. Across the full candidate panel, 4,824,208 rows have zero volume (76.7%); zero duplicate/invalid key rows and zero negative volumes were found. A stale mark or theoretical settlement is not an executable price. Matching C/P pairs count distinct date-expiry-strike groups with both types after this screen; these are not independent trades or evidence of tradability. 17,100 date-expiry chains have at least five eligible call/put pairs, with at least one such chain on each of the 2,944 observed dates. Five pairs is a feasibility diagnostic, not a final threshold.

## Sample reconciliation

Matched by date, expiry, strike and option type against unmodified ZIPs from the third-party NSE mirror. OHLC, settlement, reported volume and open interest were compared with absolute tolerance 1e-7 and no relative tolerance, including missing-value agreement.

| Date | Format | Matching option keys | Exchange-only / candidate-only | Fields mismatched |
|---|---|---:|---:|---:|
| 2020-04-13 | Legacy | 4,502 | 0 / 0 | 0 |
| 2021-03-01 | Legacy | 2,218 | 0 / 0 | 0 |
| 2023-01-02 | Legacy | 1,714 | 0 / 0 | 0 |
| 2024-07-05 | Legacy | 1,634 | 0 / 0 | 0 |
| 2024-07-08 | UDiFF | 1,634 | 0 / 0 | 0 |
| 2025-01-01 | UDiFF | 1,565 | 0 / 0 | 0 |
| 2025-12-31 | UDiFF | 1,436 | 0 / 0 | 0 |
| **Total** | | **14,703** | **0 / 0** | **0 of 102,921 field comparisons** |

Seven dates are convenience samples, not a randomized certification. No overlap verification is possible before 2020 using this mirror. Each sample contains three NIFTY futures records. Legacy and UDiFF raw columns are handled explicitly in `scripts/phase0_audit.py`; volume/open-interest unit reconciliation across formats and historical lot sizes remain required. UDiFF contains underlying-price and board-lot fields absent from the legacy sample. The standardized HF files omit these and futures. Exercise-style field is missing in some years. Neither candidate format supplies actual bid/ask quotes or synchronized closing trade timestamps.

## Coverage gap investigation

Comparing observed dates with the Yahoo spot reference gives 2,932 common dates, 16 spot-only dates and 12 option-only dates. The latter are not automatically false option dates; some appear to be ordinary or special exchange sessions omitted by Yahoo. The former are candidates for missing derivative observations, not proof that every date must be present.

Recovered 14 of the 16 spot-only dates from the mirror: 13 dates between 2020-10-30 and 2020-11-18 and 2021-11-08. These files contain 29,378 NIFTY option rows and 42 futures rows. They were intentionally not appended to the candidate panel pending proper normalization and source tracking. Mirror URLs for 2021-03-30 and 2025-02-01 returned 404; use official calendar and daily reports to investigate them, including special sessions. Validate the 12 option-only dates against official spot/index/calendar data. The gap demonstrates why a year filename alone cannot prove complete coverage.

## Market-structure change and proposed scope

NSE [introduced weekly NIFTY options effective 11 February 2019](https://nsearchives.nseindia.com/content/circulars/FAOP39894.pdf). Median daily preliminary eligible options rise from 217 in 2014 to 881.5 in 2025. Structure and liquidity changed materially; do not treat all contracts or dates as identically distributed. Compare matched maturity/moneyness bins, give each date appropriate weight, and explicitly report pre/post-2019 and later changes. Lot-size changes documented in [April 2024](https://nsearchives.nseindia.com/content/circulars/FAOP61415.pdf) and [October 2024](https://nsearchives.nseindia.com/content/circulars/FAOP64625.pdf) require contract-specific historical treatment; do not infer lot size from today or annual constants.

Proposed decision pending user approval and data access: use 2014–2025 as the pricing research candidate window, possibly restricting the main benchmark to recent years with older data as development/sensitivity; use a separately reported April 2020–2025 hedge sample if the full daily futures files can be acquired and validated. Use no 2026 data in this candidate scope. Keep final date split and expiry/maturity strata frozen after the data gate; do not tune them on model outcomes. This is Route A (daily marked research), not quote-backed execution. The profitability/relative-value claim remains conditional on authorized quote access, historical cost data and a validated capital/hedge ledger.

## Gate checklist / next tasks

- [x] Inspect legacy and UDiFF fields and download the candidate twelve annual option files.
- [x] Audit observed dates, duplicates, traded rows, eligible option counts and sampled numerical fidelity.
- [x] Identify and recover candidate files for fourteen missing dates (not yet merged).
- [ ] Confirm source terms for student research and public aggregate outputs; seek authorized official archive or institution route if needed. Verify early-year provenance using several original NSE files.
- [ ] Establish authoritative exchange calendar and spot closes; reconcile flagged dates and define exclusions.
- [ ] Acquire continuous futures coverage for proposed hedge window, verify expiry, lot sizes, settlement conventions and volume units. Obtain dated NIFTY contracts and exercise/settlement specifications, plus a discount-rate series or defensible training-only parity forward construction.
- [ ] Audit liquidity and parity with a fixed set of quality flags, report observed vs theoretical marks, strike/maturity buckets, and number of viable chains. Freeze calendar, split, measurement protocol, and data license constraints before comparative fitting.

## Reproduce the audit

`docs/phase0_source_manifest.json` records the exact source URLs, snapshot hashes and roles; `docs/phase0_audit_summary.json` stores only aggregate checks. After authorized local acquisition, run `python scripts/phase0_audit.py` with pandas, numpy and pyarrow installed. The script writes a local JSON report in `outputs/` (ignored). It preserves raw inputs and never overwrites or synthesizes missing prices. Raw data is excluded from the public repository.
