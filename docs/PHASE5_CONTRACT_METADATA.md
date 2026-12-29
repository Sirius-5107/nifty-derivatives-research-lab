# Phase 5 contractual units and date gates

**Scope:** NIFTY 50 European index options and their hedge futures, with exploratory dates in 2022-2024. This note verifies official circular wording as of 25 December 2026. It does not certify the completeness, executable prices, authorization or lot assignments of a historical chain. Source terms and any approved research scope remain an independent gate: [Phase 0 permissions](PHASE0_PERMISSIONS.md).

## Official historical evidence

| Dated NSE circular | Relevant mechanics for NIFTY |
|---|---|
| [NSE/FAOP/47854, 31 March 2021](https://nsearchives.nseindia.com/content/circulars/FAOP47854.pdf) | 75 to 50 units. Effective 30 April 2021: July monthly and later received the smaller lot; May and June stayed at 75. August weekly onward adopted 50; existing long-term options changed on 25 June 2021. Together with the next circular, this supports the 50-unit regime for 2022 through 25 April 2024. |
| [NSE/FAOP/61415, 2 April 2024](https://nsearchives.nseindia.com/content/circulars/FAOP61415.pdf) | 50 to 25 units on trade date 26 April 2024 (for existing and new weekly/monthly/quarterly/half-yearly contracts). April 25 monthly expiration kept the old lot. May 2 weekly and May 30 monthly were the first new-size expiries. A pre-transition May contract can have a different lot after this trade-date boundary. |
| [NSE/FAOP/64625, 18 October 2024](https://nsearchives.nseindia.com/content/circulars/FAOP64625.pdf) | 25 to 75 units for new contracts introduced from 20 November 2024. Existing weeklies/monthlies retain old sizes to expiry; the annexure specifies 19 December 2024 and 30 January 2025 as the last old-size weekly/monthly expiries, and 2 January 2025 and 27 February 2025 as the first new-size examples. Existing quarterly/half-yearly NIFTY contracts change at the close on 26 December 2024; their subsequent trading sessions use the revised size. Do not use one global multiplier for November/December 2024. |

The circular schedules are consistency checks, **not a verified daily contract master**. The initial resolver enforces firm date bands for 2022-24 and a conservative set of possible lots for the mixed introduction period. It deliberately does not infer a contract's original listing date or expiry cycle from its expiry label. For actual assignment, validate the dated contract file or a board lot corresponding to the exact contract key and session. Never derive lot size from the underlying level, turnover, volume arithmetic or a current symbol file. The circulars themselves direct market participants to the dated or updated contract files.

## Expiries, identity and session chronology

- NSE's [7 January 2019 weekly-option circular](https://nsearchives.nseindia.com/content/circulars/FAOP39894.pdf) confirms the NIFTY weekly launch on 11 February 2019. [NSE/F&O/10353](https://nsearchives.nseindia.com/content/circulars/faop10353.htm) documents the extended maturity cycle. For the study period the normal cycle was Thursday-based, but actual expiries must account for holidays or amendments; derive the session calendar independently. The future month and option expiry are not interchangeable.
- At expiry, use the official settlement mechanism or implement an explicit pre-expiry closure. See [NSE Clearing settlement price](https://www.nseclearing.in/clearing-settlement/equity-derivatives/settlement-price). Neither a daily close nor a settlement price is a bid/ask execution quote.
- [NSE/FAOP/68747, 25 June 2025](https://nsearchives.nseindia.com/content/circulars/FAOP68747.pdf) addresses the future September 2025 Tuesday transition and end-July expiry-label amendments. It is outside our validation period and must not be applied retrospectively. No 2025 option result is opened by this task.
- Existing normalized option schema includes trade date, strike, expiry and side, but not a verified actual-expiry/instrument identifier or board-lot field. Future schema has fields for actual expiry and lot size under UDiFF, but not every legacy row contains them. Metadata inspection is not row-level verification. A dated board-lot field must not be assumed to exist on every contract path. The user's local data panel remains private.

## Resolver interface

`src/nifty_derivatives/contract_metadata.py` requires an actual expiry validated independently from the dated contract specifications (not an unquestioned raw feed expiry) and a precise NIFTY contract key:

- `ContractKey("FUTIDX", actual_expiry)`
- `ContractKey("OPTIDX", actual_expiry, strike, "CE")` (or `PE`)
- `LotInterval(key, effective_from, effective_through, lot_size, source_kind, source_as_of, source_ref)`
- `LotResolver(intervals)` or `LotResolver.from_csv(path)`; `resolve(key, day)` returns full evidence, `lot_size(key, day)` returns the documented integer, and `validate_path(key, known_sessions)` requires a constant documented multiplier for the holding path. Metadata amendments are deliberately rejected until the ledger supports position migration.

CSV (metadata only; store authorized records under ignored local data paths):

```csv
instrument,expiry,strike,option_type,effective_from,effective_through,lot_size,source_kind,source_as_of,source_ref
```

The supported `source_kind` values are `dated_contract_master` and `dated_bhavcopy_board_lot`. `source_as_of` is the source evidence date (not archive download date). A board-lot observation proves only its own trading date; it cannot be forward-filled. A contract-master interval must be affirmatively documented, not inferred by treating a single snapshot as valid until expiry. Use `source_ref` to identify the original dated document, instrument/row lookup and immutable local checksum as applicable. Confirm independent provenance, permission, identity and publication timing manually. The code validates the format and internal consistency, not the claimed source's authenticity or license.

Dates are ISO dates; intervals are inclusive. Futures use blank strike and option type. Invalid or missing keys, overlapping intervals (even agreeing quantities), unsupported source labels, late evidence, nonpositive or fractional lot sizes, and firm circular contradictions fail closed. The source table does not prove a contract was listed outside its dated range. The same expiry on a different strike or side does not match. The resolver neither reads prices nor infers lots, and never guesses from the calendar-date band.

## Required before a market hedge experiment

1. Source-use rights explicitly covering offline historical hedge research.
2. An independently validated calendar, actual expiries, and dated instrument identifiers, preserving missing sessions. Match exact option and futures keys to documented lot intervals as above; reject uncovered paths instead of silently shrinking the denominator.
3. Verify transition events and avoid holding across them unless a separate position-amendment ledger has been implemented and tested. Never retroactively treat all 2024 contracts as either 25 or 75 units.
4. Preserve causal decision and mark timing, use actual eligible futures marks instead of spot substitutions, and mark costs/funding assumptions as scenarios unless accompanied by timestamped quotes. Confirm margin and historical fee/tax schedules independently.
5. Pre-freeze the cohort, risk endpoints and cost sensitivity before an authorized run; report coverage and every reason a path is rejected. No claim that a daily mark-ledger simulation is executable P&L.

The metadata tests use invented contract-master rows and circular boundary dates; no historical price rows or historical hedge P&L are generated by them. `python -m unittest discover -s tests -p test_contract_metadata.py -v` runs the focused checks.
