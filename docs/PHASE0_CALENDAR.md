# Phase 0 — Session coverage and NIFTY contract conventions

**Scope:** Daily NIFTY index options, 2014–2025. Audit performed 22 December 2026. This is not an official trading calendar certification and does not establish an executable trading strategy.

## 1. Session reconciliation

**Second audit update:** Official annual reports independently identify two further F&O sessions missed by all three spot sources and the option panel: [22 March 2014 (special session)](https://nsearchives.nseindia.com/global/content/about_us/NSEIL_Annual_Report_2014.pdf#page=17) and [28 February 2015 (budget Saturday)](https://nsearchives.nseindia.com/global/content/about_us/NSEIL_Annual_Report_2015.pdf#page=12). Current corroborated union is **2,970 dates**, 2,958 option-backed, 12 unresolved (99.596% of this known universe). Earlier ten-gap comparison below is retained as the intermediate audit. This is still not an official complete calendar.

An exchange session need not fall on a weekday. In particular, budget-day sessions, Diwali Muhurat trading and disaster-recovery live sessions may occur on weekends. A generic business-day calendar or a single vendor's index-price series is therefore insufficient.

| Population | Distinct dates |
|---|---:|
| Original candidate option files | 2,944 |
| Yahoo Finance spot | 2,948 |
| Intersection | 2,932 |
| Yahoo-only | 16 |
| Original options-only | 12 |
| Recovered option ZIPs for Yahoo-only dates | 14 of the 16 Yahoo-only |
| Additional dates absent from both original options and Yahoo, found in secondary spot sources | 8 |
| Currently corroborated session union | 2,968 |
| Dates covered by original options or gap ZIPs | 2,958 |
| Unresolved options dates | 10 |

The raw-plus-recovered files cover **99.663% of this observed 2,968-date universe**. This universe is a lower bound on the true exchange calendar, so the figure is not a lower bound on actual exchange coverage. Quality and active contracts within each day are separate questions.

### Ten remaining gaps

| Session | Type | Evidence |
|---|---|---|
| 2016-10-30 | Sunday Muhurat | [NSE annual report 2016–17, p.47](https://nsearchives.nseindia.com/global/content/about_us/annualreport16-17-1.pdf#page=49) |
| 2019-10-27 | Sunday Muhurat | [NSE/FAOP/42404, copy of exchange circular](https://www.steelcitynettrade.com/Circulars/Muhurat%20Trading%20session%20on%20account%20of%20Diwali%202019_1.pdf) |
| 2020-02-01 | Saturday budget session | [NSE/FAOP/43291](https://nsearchives.nseindia.com/content/circulars/FAOP43291.pdf) |
| 2020-11-14 | Saturday Muhurat | [NSE/FAOP/46231](https://nsearchives.nseindia.com/content/circulars/FAOP46231.pdf) |
| 2021-03-30 | Regular session | [Indian Express contemporary close report](https://indianexpress.com/article/business/market/markets-live-updates-bse-sensex-nse-nifty-50-stocks-shares-global-cues-7251043/) |
| 2023-11-12 | Sunday Muhurat | [NSE/FAOP/59126](https://nsearchives.nseindia.com/content/circulars/FAOP59126.pdf) |
| 2024-01-20 | Saturday session, following Monday holiday | [Broker notice confirming equity and F&O](https://zerodha.com/marketintel/bulletin/369143/equity-and-fo-markets-open-on-january-20-2024) |
| 2024-03-02 | Saturday disaster-recovery session | [NCL/CMPT/60769](https://nsearchives.nseindia.com/content/circulars/CMPT60769.pdf) |
| 2024-05-18 | Saturday disaster-recovery session | [NSE/FAOP/62001](https://nsearchives.nseindia.com/content/circulars/FAOP62001.pdf) |
| 2025-02-01 | Saturday budget session | [NSE/FAOP/65730](https://nsearchives.nseindia.com/content/circulars/FAOP65730.pdf); [index press release](https://niftyindices.com/Press_Release/ind_prs24012025_3.pdf) |

Only 2021-03-30 and 2025-02-01 were originally Yahoo-only; the other eight dates were missed by both candidate series. The pinned third-party NSE mirror inventory has none of the seven unresolved dates inside its April 2020–December 2025 target range. The earlier three are outside its archive coverage. Direct requests to the official derivative archive for all ten dates timed out; earlier official archive tests yielded 403 or timeouts. No substitute option records have been fabricated or imputed.

### Twelve options-only dates

All are corroborated actual NIFTY sessions: eleven are present in a Google Finance CSV snapshot, and all twelve have contemporaneous close-report evidence. The dates are:

`2014-01-01`, `2014-02-17`, `2014-10-23`, `2015-01-01`, `2015-04-15`, `2015-11-11`, `2016-01-01`, `2016-08-12`, `2018-01-01`, `2019-01-01`, `2019-02-13`, `2019-03-29`.

2014-10-23 and 2015-11-11 were special Diwali sessions. See the contemporary [2014 Reuters report](https://www.business-standard.com/article/reuters/sensex-gains-in-special-trading-session-on-diwali-114102300576_1.html) and [2015 report](https://www.financialexpress.com/market/bse-sensex-nse-nifty-currency-markets-closed-today-and-tomorrow-muhurt-trading-in-evening/164303/). Do not delete these observations to force a Yahoo join. Until a validated spot series is acquired, flag the unmatched dates and do not manufacture spot values through forward-filling or interpolation.

### Secondary spot checks (calendar triangulation only)

Two public research CSVs were retrieved locally and hashed. Neither confers exchange-certified provenance or redistribution rights.

| Source | Study dates | Common Yahoo dates | Close agreement within 0.01 index points | SHA-256 |
|---|---:|---:|---:|---|
| [Google Finance via Sheets, Gajapathy-Selvaraj repo](https://github.com/Gajapathy-Selvaraj/Stock_Market_Datasets_NSE), through 2021-01-25 | 1,740 | 1,727 | 1,726 | `dc1e1dfc99bbe20a85d1f00d8ee2493870dab6ff3a8780f27972bfd09c2a10fa` |
| [bhuvancw time-series CSV](https://github.com/bhuvancw/nifty50-time-series-analysis/blob/main/Nifty%2050%20Historical%20Data%20-%20Original.csv), from 2016-01-27 | 2,461 | 2,448 | 2,447 | `100f7ff41d477dbb1e8181af53fa599ee6183ba0159892cdf88236baf4c5d01d` |

The latter CSV's upstream provider is not independently documented. The apparent numerical quality is not a license check. Even prices can differ: the Google Finance mirror close for 2014-10-23 is 8,017.30, while the contemporary Reuters report gives 8,014.55. Thus the secondary files are for discovering dates only, not canonical spot or hedge prices. Raw files stay local, git-ignored. All evidence URLs for the twelve Yahoo omissions and ten option gaps appear in the audit script/results.

## 2. Historical contract specifications

The exchange [original NIFTY option launch release (30 May 2001)](https://nsearchives.nseindia.com/content/press/30052001.pdf) confirms European exercise and cash settlement; [NSE Clearing settlement mechanism](https://www.nseclearing.in/clearing-settlement/equity-derivatives/settlement-mechanism) and [settlement price](https://www.nseclearing.in/clearing-settlement/equity-derivatives/settlement-price) document final exercise settlement using the relevant closing index or authority-designated price. That supports an expiry-payoff valuation model on the index, but does not make every daily settlement mark an executable price, and does not substitute for the official final settlement price on expiry.

- [NSE/F&O/10353, effective 3 March 2008](https://nsearchives.nseindia.com/content/circulars/faop10353.htm): near/mid/far-month contracts plus quarterly and half-yearly options. Monthly expiries were generally the last Thursday, moved to a preceding session on a holiday.
- [NSE/FAOP/39675 (18 December 2018), copy](https://www.rkglobal.net/upload/636808221982158167_NSE%20CIRCULAR%20Introduction%20of%20Weekly%20Options%20Contracts%20on%20NIFTY%2050%20INDEX.pdf) and [NSE/FAOP/39894](https://nsearchives.nseindia.com/content/circulars/FAOP39894.pdf): NIFTY weekly options actually began trading **11 February 2019**, with Thursday expiry except holidays. Do not assume a consistent weekly-option opportunity universe before then.
- [NSE/FAOP/68747, 25 June 2025](https://nsearchives.nseindia.com/content/circulars/FAOP68747.pdf): weekly expiry shifted to Tuesday, monthly/quarterly/half-yearly to last Tuesday, for September 2025 expiries onward. Existing long-dated September-and-later option expiry labels were realigned 31 July 2025 EOD; newly generated contracts with September-and-later expiries use the new cycle. Expiries through August remained unchanged. January–August 2025 and September–December 2025 are not interchangeable contract-calendar regimes.
- Raw data supports this chronology: 12 distinct expiry labels in 2014 versus 47 in 2019. The superseded 2025-09-25 and 2025-12-24 long-dated labels both appear through 2025-07-31 and then disappear: an expected contract amendment, not an early-delisting signal or a missed hedge. Keep actual as-of timestamps and use the dated contract master or explicit amendment mapping if tracking positions across that event. Never retroactively apply Tuesday rules to the old history.

## 3. Historical lot sizes — contract-specific, not a single annual constant

| Announced transition | Effective mechanics | Exchange evidence |
|---|---|---|
| 50 → 25 | 31 October 2014 for the regular cycle; December clarification retained long-dated 50-unit options until becoming far-month contracts | [FAOP27733](https://nsearchives.nseindia.com/content/circulars/FAOP27733.pdf); [NSE annual report 2014–15, long-term clarification](https://nsearchives.nseindia.com/global/content/about_us/NSEIL_Annual_Report_2015.pdf#page=17) |
| 25 → 75 | From 28 August 2015: November 2015 and later monthly expiries; September/October remained 25. Existing long-dated options were 50 → 75 from 28 September 2015 | [FAOP30449](https://nsearchives.nseindia.com/content/circulars/FAOP30449.pdf); [FAOP30450 copy](https://download.latinmanharlal.com/downloads/LM-SPAN-MARGIN/2016/Revision%20In%20Market%20Lot%20of%20F%26O%202015%2016/Revision%20of%20Market%20Lot%20of%20NIFTY%20long%20term%20options%20contracts.pdf) |
| 75 → 50 | From 30 April 2021, July monthly and later; May/June remained 75; weekly August onward; existing long-dated transition 25 June 2021 | [FAOP47854](https://nsearchives.nseindia.com/content/circulars/FAOP47854.pdf) |
| 50 → 25 | All contracts traded from 26 April 2024. April monthly expiry 25 April retained 50 | [FAOP61415](https://nsearchives.nseindia.com/content/circulars/FAOP61415.pdf) |
| 25 → 75 | New contracts introduced from 20 November 2024; first new weekly 2 Jan 2025, first new monthly 27 Feb 2025; Jan monthly retained 25. Existing quarterly/half-yearly changed 26 December 2024 EOD | [FAOP64625](https://nsearchives.nseindia.com/content/circulars/FAOP64625.pdf) |
| 75 → 65 | From 28 October 2025 EOD for new affected contracts; existing weekly/monthly retained 75 through Dec 2025, long-dated revised 30 December EOD | [FAOP70616](https://nsearchives.nseindia.com/content/circulars/FAOP70616.pdf) |

The above schedules establish transition rules, not verified lot assignments for every row. Historical new and old lot sizes can coexist on one trade date; the legacy option files lack actual board-lot values. UDiFF reports include a board lot, but the candidate standardized parquets omitted it. Price points and lots must remain distinct. Require the historical contract master or directly observed dated board lot before genuine integer-lot P&L, turnover/quantity comparisons, or cost/hedge calculations. A spot close cannot proxy the futures execution price.

## 4. Reproduction and remaining calendar work

Run from the repository root:

```powershell
python scripts/phase0_calendar.py --fetch
```

Fetches only the two auxiliary public CSV files when not already present; the original annual option files, Yahoo spot and recovered gap ZIPs must already be in `data/raw/phase0`. The audit calculates the session sets, close agreement and expiry-label chronology from those inputs. It writes aggregate `outputs/phase0_calendar.json`; source CSVs land in ignored `data/raw/calendar`. Compare checksums and review differences if upstream mutable files change. Source files are not suitable for public redistribution without confirming rights.

Official next actions: get the 2014–2025 daily price-index export from [Nifty Indices historical data](https://www.niftyindices.com/reports/historical-data), reconcile it against the dates above and the NSE F&O holiday/special-session circulars, and request official daily F&O bhavcopies and contract files for early years and remaining ten sessions. Programmatic official archive/spot retrieval was unsuccessful in this environment; spot exports through the browser or exchange academic access may be required. [NSE data for research initiative](https://www.nseindia.com/static/research/initiatives-data-for-research) is a route to request data; [NSE Data Sharing and Usage Policy](https://nsearchives.nseindia.com/web/sites/default/files/inline-files/NSE_Data_Sharing%26Usage_Policy.pdf) makes use and redistribution terms important. Public download accessibility or the mirror's software license is not authorization to republish historical exchange data. The pre-2020 option history still lacks independent bhavcopy-level reconciliation.

The correct operational treatment for now is to preserve session flags and gaps, quarantine incomplete inputs for experiments requiring those dates, never impute option or hedge prices, and use a fixed calendar-aware subset with explicit data-coverage reporting. The current result supports engineering feasibility, not a fully verified trading dataset.
