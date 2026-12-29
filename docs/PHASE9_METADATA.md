# Phase 9A — contract identity and session-calendar evidence adapter

## Status

Implemented a metadata-only bridge from independently reviewed dated sources to
the Phase 5 lot resolver and the Phase 7/8 strategy calendar. No candidate
price files or 2025 option outcomes were read. No historical contract rows were
fabricated. The missing option contract master remains a data-acquisition
limitation, not an excuse to backfill with today's contract specifications.

## Dated official sources (public documents)

- [NSE/FAOP/47854](https://nsearchives.nseindia.com/content/circulars/FAOP47854.pdf)
  covers the 2021 lot-size change (75 to 50). This supports the pre-April
  2024 band used by the existing lot resolver.
- [NSE/FAOP/61415](https://nsearchives.nseindia.com/content/circulars/FAOP61415.pdf)
  changes NIFTY lot size from 50 to 25 effective the 26 April 2024 trade
  date. Existing contracts that survive this change need dated metadata;
  the strategy ledger must reject a holding path crossing a lot amendment.
- [NSE/FAOP/64625](https://nsearchives.nseindia.com/content/circulars/FAOP64625.pdf)
  and its [corrigendum, NSE/FAOP/64672](https://nsearchives.nseindia.com/content/circulars/FAOP64672.pdf)
  govern the mixed old/new 25/75 lots from 20 November 2024, with different
  effects on weekly/monthly/quarterly/half-yearly contracts. Do not use a
  single multiplier for all contracts in November-December 2024. The
  corrigendum specifically corrects the March 2025 far-month transition to
  December 2024, and notes the 26 December 2024 EOD long-dated change.
- [NSE/F&O/10353](https://nsearchives.nseindia.com/content/circulars/faop10353.htm)
  and [NSE/FAOP/39894](https://nsearchives.nseindia.com/content/circulars/FAOP39894.pdf)
  document the historical maturity cycles and weekly option launch.
  Thursday convention is not an actual expiry confirmation.
- [NSE/FAOP/67135](https://nsearchives.nseindia.com/content/circulars/FAOP67135.pdf)
  is useful ex-post tick-size corroboration: it describes the then-existing
  0.05 index futures tick before the April 2025 transition. It is not a
  contemporaneous contract-master row and its later variable ticks must not
  be applied retrospectively. Require a source-dated tick field per contract.
- F&O trading-holiday (not settlement-holiday) circulars:
  [2022 FAOP50561](https://nsearchives.nseindia.com/content/circulars/FAOP50561.pdf),
  [2023 FAOP54759](https://nsearchives.nseindia.com/content/circulars/FAOP54759.pdf),
  [2024 FAOP59723](https://nsearchives.nseindia.com/content/circulars/FAOP59723.pdf).
  These are annual baseline notices; later amendments and sessions override
  the baseline.
- Muhurat sessions: [24 October 2022 FAOP54024](https://nsearchives.nseindia.com/content/circulars/FAOP54024.pdf),
  [12 November 2023 FAOP59126](https://nsearchives.nseindia.com/content/circulars/FAOP59126.pdf),
  [1 November 2024 FAOP64630](https://nsearchives.nseindia.com/content/circulars/FAOP64630.pdf).
  The code also guards the independently corroborated 20 January, 2 March and
  18 May 2024 sessions documented in [PHASE0_CALENDAR.md](PHASE0_CALENDAR.md),
  including the [2 March clearing circular](https://nsearchives.nseindia.com/content/circulars/CMPT60769.pdf)
  and [18 May FAOP62001](https://nsearchives.nseindia.com/content/circulars/FAOP62001.pdf).
  These six known sessions are sanity checks, not an exhaustive calendar.

Public circulars establish rules. They do not certify candidate data, grant
research-use permissions, or prove a specific source contract's identifier,
listing date, tick, or lot in every trading session.

## Exact contract evidence schema

CSV header (all fields required, blank strike/side for futures):

    source_id,instrument,listed_expiry,actual_expiry,strike,option_type,effective_from,effective_through,lot_size,tick_size,source_kind,source_as_of,source_ref

Synthetic illustration only:

    demo-opt-1,OPTIDX,2024-04-11,2024-04-10,22000,CE,2024-04-01,2024-04-10,50,0.05,dated_contract_master,2024-04-01,synthetic-fixture

- scope: NIFTY OPTIDX/FUTIDX only. Original source ID is preserved and must
  match the source-listed expiry, strike and side on the decision date.
- 'listed_expiry' is the identifier/expiry label from the input source;
  'actual_expiry' comes from independently reviewed dated evidence. The
  canonical contract key uses actual expiry. Never derive expiry solely by
  shifting every Thursday to the last observed session.
- evidence validity is inclusive, bounded by actual expiry, and dated at or
  before validity begins. Source ID alone is not assumed unique over all
  history, but it cannot identify multiple contracts simultaneously.
- source kinds: 'dated_contract_master' and 'dated_bhavcopy_board_lot'.
  For the latter only one date can be established; if source lacks tick or
  identity evidence, leave the record unresolved until separately verified
  (source_ref may cite multiple dated files supporting the row).
- tick is a positive decimal (not rounded floating point); exact supplied
  historical tick is retained, not inferred. Lot is a positive integer and
  satisfies dated circular consistency tests.
- overlapping listed IDs, exchange source IDs, or canonical actual keys
  fail closed. Amendments require disjoint, separately qualified intervals.
- source_ref is an externally reviewed document identifier/row/checksum;
  the schema checks presence, chronology and consistency, not authenticity.
- trade-session dates are constrained to 2022-24 (a contract whose
  actual expiry falls in 2025 can legitimately be listed during 2024).
  There is no access to 2025 option trading rows.

Example:

    from nifty_derivatives.verified_metadata import VerifiedContractMaster
    master = VerifiedContractMaster.from_csv("qualified_contracts.csv")
    evidence = master.resolve("OPTIDX", listed_expiry, 22000, "CE", decision_day, source_id)
    lot_resolver = master.lot_resolver

Use ContractObservation entries with .audit to obtain all statuses: matched,
missing, contradictory, original/actual identities, verified tick/lot and
source reference. A claim conflicting with evidence is not silently overwritten.
Missing rows stay in the audit denominator and must not enter a P&L path.
A canonical key that changes during expiry amendment fails path continuity;
the existing resolver also rejects lot amendments. No synthetic migration.

## Calendar evidence schema

CSV header:

    date,is_open,source_ref

Every calendar date in the covered inclusive range (including closed dates)
must be explicitly supported. The authority file must be independently
prepared from reviewed annual notices and later amendments. A missing date
is not a closed date. A weekend live session can be open. A duplicate or gap
in the daily authority file fails closed; independently corroborated special
sessions cannot be marked closed. This adapter does not establish that a
partial covered range is the entire study period.

    from nifty_derivatives.verified_metadata import VerifiedCalendar
    calendar = VerifiedCalendar.from_csv("qualified_calendar.csv")
    audit = calendar.reconcile(observed_option_dates, observed_future_dates)
    planned_sessions = calendar.sessions

All expected open sessions are retained, including missing_options,
missing_futures, or missing_both. Observations on a closed authority date
or outside its covered range are explicit discrepancies, never new sessions.
Observed date inputs are metadata only; no imputation, no weekday calendar
substitution, and no P&L.

## Validation

    python -m unittest discover -s tests -p test_verified_metadata.py -v

Nine synthetic tests cover exact identifiers and expiry mapping, date and
circular checks, conflicting observations, amended expiry path rejection,
malformed CSVs, special sessions, full calendar-day evidence and missing
sessions. The test fixture contains no market data.

A future authorized historical run needs actual source records, an independently
reviewed source-use record, full calendar coverage, quote/slippage and cost
assumptions, and qualified price observations. This adapter alone is not a
historical backtest.
