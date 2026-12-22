# Phase 0 feasibility specification

## Candidate sources and data hierarchy

- Official [NSE historical reports](https://www.nseindia.com/all-reports) and [NSE data sharing](https://www.nseindia.com/market-data/nse-data-sharing) are candidate sources for F&O bhavcopies, settlement reports, contract specifications and quote history. Actual archive availability, permitted research use and publication/redistribution terms must be verified; do not scrape around restrictions.

- NIFTY spot/index closing observations and matched futures settlement or quote observations. Contract master, holidays, historically valid expiries and lot sizes, settlement convention and data-format changes.

- Candidate discount rate/curve from [RBI DBIE](https://data.rbi.org.in/DBIE/) or a suitable authorized source; rate availability and timestamp must be recorded. Use observed forward/parity rather than a guessed dividend yield where feasible.

- Optional licensed timestamped options/futures quotes for economic tests. No purchasing data without a separate user decision.

Candidate period 2014–2025, subject to source rights, calendar reconciliation and final scope. See [Phase 0 audit](PHASE0_AUDIT.md). Do not manufacture missing years. Begin with small sampled files spanning different years, weekly/monthly expiries and stressed/quiet days. Then inventory actual dates. Target at least two years and 24 monthly expiry cycles with enough usable cross-sections to justify an evaluation; a pilot may be smaller. Decide minimum chain size, missingness and sample power after the data audit only, without looking at performance. Choose chronological train/validation/final dates before fitting. If insufficient, narrow claims instead of relaxing standards.

## Canonical schema

Observations: trade_date, observed_at (IST or explicit unknown), data_available_at, source_id, source_file_sha256, instrument_type, underlying, contract_id, expiry_date/time, strike, call_put, OHLC, last/close/settlement mark type, bid, ask, bid_size, ask_size, volume, open_interest, contract_multiplier, quality flags. No fabricated quote fields. Keep missing distinct from zero. Futures and index data use aligned timestamps. Rate data includes effective date, tenor and publication lag. Contract metadata is time-versioned.
Data layers: immutable raw authorized files; reproducible parsed normalized panel; audited eligible sample; versioned experiment manifests and exclusions. Publish schema, retrieval instructions, data availability facts and checksums as permitted, not restricted data or credentials.

## Audit and gate

1. Inspect file coverage, duplicates, date/expiry consistency, definition of CLOSE vs settlement, missing or invalid fields, sparse strikes and unavailable expiry times. Count option observations, distinct dates/expiries, liquidity by volume/OI, candidate holdouts and matching futures.

2. Compute put-call parity residuals with same K/T and synchronized marks where possible. Fit robust regression C−P = D(F−K) on training contracts only; infer F and D separately only when identifiable, otherwise anchor D externally and estimate F. Compare to matching futures; shorter-expiry forwards may need parity or documented interpolation rather than blindly using a longer-dated future.

3. Apply bounds and strike monotonicity/convexity checks. Distinguish market data violations due to asynchrony/staleness from model violations. Keep reason codes and before/after sample counts; do not erase difficult market days.

4. Validate time alignment, original contract lot sizes, expiry regime changes and settlement P&L. EOD timestamps may be unspecified; same-day final closes cannot be assumed known before a last-minute fill.

5. Write actual coverage report, schema, data dictionary, source/rights manifest, sample-power estimate, cost source inventory and explicit route decision.

**Route A — public/authorized EOD only:** cross-sectional and temporal model study, marked daily delta-hedge with one-session execution lag or well-defined mark assumptions, sensitivity to hypothetical costs. No actual bid/ask or market microstructure conclusions.
**Route B — authorized synchronous historical quotes:** add quote-based price errors and tradability analysis with observed spreads, timestamps, sizes and conservative fills. Quotes alone do not guarantee execution.
**Route C — insufficient historical data:** synthetic verification and narrow snapshot proof-of-concept only; no empirical alpha or after-cost performance claim. Seek a legitimate data source or stop.

## Ledger design

Maintain position identifiers, sign, quantities in contracts and underlying units, original multiplier, option premium, futures hedge quantity, entry/exit/rebalance prices and times, futures daily variation margin, cash and funding, fees, transaction costs and settlement. Track option gross and futures gross P&L, cost and financing separately. Round executable hedge contracts, compare fractional hedge as a model-risk diagnostic, record futures rollover and basis risk. Reconcile the entire ledger to the cash/mark changes; compute P&L per option unit and margin/capital-based return only when denominator is historically justified.

Use dated exchange and statutory fee schedules and actual broker assumptions where verifiable (STT, exchange charges, GST on applicable charges, stamp duty, clearing/broker charges and expiry/exercise treatment as relevant). Do not hardcode today's rates for the full history. No execution at mid by default for trade claims. Test conservative spread/slippage and stressed 1.5x/2x cost scenarios. If spreads are unavailable, label every cost assumption hypothetical and do not claim executable P&L.
