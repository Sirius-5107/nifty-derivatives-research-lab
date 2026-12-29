# Phase 9A — economic feasibility infrastructure (28 December 2026)

## Purpose and scope

The priority is to determine whether a fixed options strategy earns meaningful
cash after costs, not whether an arbitrage-free surface fits prices well.
Implement the zero-spend pathway without treating pending research permission
as granted, publishing restricted data, or opening the reserved 2025 holdout.
Historical evaluation is restricted to 2022–24 exploration once independently
qualified sources are available. No actual trading profitability is established.

## Implemented

- [Exact dated contract and calendar evidence](PHASE9_METADATA.md). Calendar
  reconstruction from public reference notices is provided separately in
  [candidate CSV](phase9_candidate_calendar_2022_24.csv); regenerate with
  `python scripts/phase9_calendar_candidate.py`. The 1,096 dates contain
  candidate open-session counts of 248 (2022), 246 (2023), 249 (2024), including
  revisions and special sessions. This is a proposed 743-session universe, NOT
  a certified complete calendar. The file intentionally fails the verified
  calendar schema and needs independent review. Public exchange circulars
  establish rules, not exact source-contract identity or price-use rights.
- [Historical charge model](PHASE9_COSTS.md). Date-of-execution and side-specific
  brokerage, STT, stamp, exchange, regulatory, IPFT and GST components;
  charges on each leg, including exit and futures rebalance. The brokerage
  schedule and modeled execution friction are assumptions, not broker invoices.
- [Origin-only signals](PHASE9_SIGNALS.md). The first exchange session of each
  week is the origin. Unconditional short wing-capped variance; simple
  mean-reversion forecasts of skew and term structure from 52 prior calendar
  weeks (minimum 26 qualifying prior weekly features). No future observation
  in signal calculation; no rescheduling missing origins. Static positive,
  static negative, and cash serve as fixed controls; each also has a hedge
  comparison where meaningful. Entry at next-session mark, exit at session
  index origin+5, with exact path/contract and cash sufficiency gates.
- Source input and qualification bridge: exact source IDs and original expiry
  labels, date-matched evidence, independent discount factor and boolean
  eligibility. Missing/conflicting marks, identity amendments and ineligible
  records are audited. The historical path requires a full 2022–24 reviewed
  calendar and an independently established source-use record before market
  price IO. No default calendar or fabricated identifier.
- Scenario grid (frozen before historical outcomes):

| Scenario | Explicit charges | Option premium friction | Futures notional friction | Short option / futures margin fraction |
|---|---|---:|---:|---:|
| Gross | No | 0 bp | 0 bp | 20% / 15% |
| Explicit charges | Yes | 0 bp | 0 bp | 20% / 15% |
| Base friction | Yes | 15 bp | 1 bp | 20% / 15% |
| Double friction | Yes | 30 bp | 2 bp | 20% / 15% |
| Triple friction | Yes | 45 bp | 3 bp | 20% / 15% |
| Stress margin | Yes | 15 bp | 1 bp | 35% / 25% |

  Per-episode cash starts at INR 1m, an illustrative fixed capital constraint,
  not recommended investment size. No funding income/debit assumed. Margins
  are conservative scenario parameters in the existing ledger, NOT historical
  SPAN/ELM or proof of brokerage capacity. Bid/ask, depth, actual fills and
  collateral/funding terms remain unavailable.

## Measurement

Retain each attempted origin and rejection, own and strict common support across
arms/scenarios. Report excess cash vs cash control, gross, fees, friction,
turnover, max episode drawdown, worst episode, 95% expected-shortfall estimate,
peak modeled margin, free cash, and signed break-even/remaining friction.
Uniform additional basis points on combined premium/notional turnover are a
diagnostic and are not a bid/ask estimate. Small-sample tails are unstable.
Each weekly episode resets capital independently; no compounded performance,
annualized return, Sharpe, or feasible simultaneous portfolio claim.

## Reproduction

    python scripts/phase9_calendar_candidate.py
    python scripts/phase9_economics.py
    python scripts/run_offline_tests.py

The default run uses an artificial fixture (40 artificial weekdays, no market
prices); its shorter warm-up of two valid observations is deliberately NOT the
historical rule. Reports are local under ignored outputs/phase9.
The actual runner requires all five args, independently reviewed:

    python scripts/phase9_economics.py --verified --calendar QUALIFIED_CALENDAR.csv --master QUALIFIED_CONTRACTS.csv --options AUTHORIZED_OPTIONS.parquet --futures AUTHORIZED_FUTURES.parquet --review REVIEWED_USE_RECORD.json

Source schema: ISO date text, original source_id and listed_expiry, close and
boolean eligible in both tables; options also strike, option_type, discount.
Review record follows reviewed_permission in hedge_data and additionally needs
offline_strategy_mark_research_permitted=true and signal_provenance_reference;
these fields are not authorization on their own. No self-issued approval.

## Next economic decision

1. Confirm use rights and exact dated identifiers/expiries/lots/ticks; reconcile
   the candidate calendar against authoritative sources. Obtain authorized
   futures/options marks and historical discount/eligibility lineage.
2. Run the fixed 2022–24 EOD screen. Compare against cash and static controls,
   quantify sample attrition, concentration, drawdown and capacity, check net
   cash across friction scenarios. Negative gross or implausibly small
   break-even headroom kills a direction. Positive mark results only justify
   further execution investigation; they do not establish a tradeable edge.
3. Get quote or trade-time evidence and margin/funding inputs (where feasible
   free), then run a continuous capital portfolio with netted hedge exposure,
   walk-forward and time-block inference including multiplicity across tested
   strategies. Only for candidates still credible, freeze rules and access
   2025 once appropriately authorized, without retuning.
4. Do not add new strategies merely to search for a winner. Market-level
   order-flow/dispersion and intraday directions remain constrained by their
   own data needs, not cured by this daily ledger.
