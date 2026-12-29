# Phase 9A: historical transaction-cost schedule

**Scope:** ordinary, pre-expiry NIFTY equity-index futures/options trades during
2022–2024. Amounts are INR. This is a documented historical-fee scenario, not a
broker invoice, executable quote, tax return, source-data authorization, or
liquidation/exercise accounting. No 2025 prices or costs are needed to test the
exploratory study. A separate reviewed extension is required for the sealed
holdout; dates outside the supported interval fail closed.

## Rates and dated evidence

All entries in the following table are in **percent of each trade's applicable
turnover**, except IPFT in INR per crore. Exchange and SEBI/IPFT charges apply
on both sides. STT is sell-side only for these ordinary derivative trades.
Options turnover is traded premium × units; futures turnover is traded futures
price × units. An order to close a short is a buy, not a sale.

| Inclusive start | Options exchange % | Futures exchange % | Options sell STT % | Futures sell STT % | Options IPFT Rs/crore | Futures IPFT Rs/crore |
|---|---:|---:|---:|---:|---:|---:|
| 2022-01-01 | 0.053 | 0.002 | 0.05 | 0.01 | 0.01 | 0.01 |
| 2023-04-01 | 0.05 | 0.0019 | 0.0625 | 0.0125 | 50 | 10 |
| 2024-04-01 | 0.0495 | 0.00188 | 0.0625 | 0.0125 | 50 | 10 |
| 2024-10-01 | 0.03503 | 0.00173 | 0.10 | 0.02 | 50 | 10 |

The pre-October-2024 exchange rates above are the **published retail-broker
recovery-rate scenario** (which agrees with the corresponding NSE marginal
slabs), not a calculation of the exchange's monthly bill to a broker, whose
aggregate turnover, slabs, and flat monthly charges cannot be inferred from
this strategy's trade list. From 2024-10-01 the official circular replaces
volume slabs with uniform charges. IPFT is separate from the quoted exchange
rate; do not add it again if using an invoice that already includes IPFT.

Source register (consulted 2026-12-28):

- Exchange/IPFT changes from April 2023: [NSE/FA/56129 (2023-03-24)](https://nsearchives.nseindia.com/content/circulars/FA56129.pdf);
  [Zerodha dated bulletin (2023-04-03)](https://zerodha.com/marketintel/bulletin/347967/revision-in-transaction-charges-and-stt-from-1st-april-2023)
  confirms old and new client rates and STT. The prior IPFT Rs 0.01 per crore
  and revised Rs 10/Rs 50 are explicitly stated by NSE.
- Exchange rates from April 2024: [NSE/FA/61137 (2024-03-14)](https://nsearchives.nseindia.com/content/circulars/FA61137.pdf)
  and [Zerodha dated bulletin (2024-03-15)](https://zerodha.com/marketintel/bulletin/373933/revision-in-nse-transaction-charges-from-april-1-2024).
- Uniform exchange rates from October 2024: [NSE/FA/64232 (2024-09-27)](https://nsearchives.nseindia.com/content/circulars/FA64232.pdf)
  and [Zerodha dated bulletin (2024-09-28)](https://zerodha.com/marketintel/bulletin/391488/revision-in-transactions-charges-from-1st-october-2024).
  The [Angel One October 2024 pricing update](https://www.angelone.in/news/product-updates/pricing-update-2024)
  independently confirms continued Rs 10/Rs 50 IPFT plus GST.
- STT: [NSE/FATAX/56235 (2023-04-01)](https://archives.nseindia.com/content/circulars/FATAX56235.pdf)
  and [NSE/FATAX/63809 (2024-09-09)](https://nsearchives.nseindia.com/content/circulars/FATAX63809.pdf).
  These specify the historical pre-change and post-change rates. Exercise STT
  and settlement fees are deliberately not supported by this module.
- Stamp duty: [NSE stamp duty schedule (2023-10-03)](https://betanseapi.nseindia.com/static/invest/first-time-investor-stamp-duty-charges-taxes)
  reflects the centrally collected rates effective 2020-07-01: futures 0.002%
  and options 0.003% on purchases only. The [2019 stamp amendment, s. 16 and
  schedule 56A](https://upload.indiacode.nic.in/showfile?actid=AC_CEN_2_2_00036_189902_1523339055436&filename=stamp_act%2C_2019.pdf&type=rule)
  establishes premium as the option stamp-duty base.
- SEBI turnover fee: [SEBI (Stock Brokers) Regulations, consolidated February 2022, Schedule V](https://www.sebi.gov.in/sebi_data/attachdocs/feb-2022/1645790217515.pdf#page=44),
  0.00010% (Rs 10 per crore) of turnover; options use premium for unexercised
  trades. [NSE/FATAX/52993 (2022-07-18)](https://nsearchives.nseindia.com/content/circulars/FATAX52993.pdf)
  and [SEBI circular (2022-07-18)](https://www.sebi.gov.in/legal/circulars/jul-2022/levy-of-goods-and-services-tax-gst-on-the-fees-payable-to-sebi_60880.html)
  establish 18% GST on SEBI fees only from 2022-07-18, not retrospectively.

## Explicit assumptions rather than verified invoices

- The default brokerage scenario is Rs 20 per executed option order and the
  lesser of Rs 20 or 0.03% of turnover per executed futures order. Reference:
  [Zerodha published retail pricing](https://zerodha.com/charges). This is a
  parameterized **broker scenario**, not evidence of an actual account, a
  dated brokerage agreement for every day, or historical order size limits.
- Each nonzero net contract transition (each entry, rehedge, exit, or roll leg)
  is one order by default. For a hypothetical split into `orders > 1` execute
  equally sized whole-lot orders (differing by at most one lot) at a shared mark.
  Brokerage is per order, not per lot. This is not actual fill/order grouping.
- GST is 18% of brokerage, exchange and IPFT charges, plus SEBI charges only
  from 2022-07-18. STT and stamp duty are excluded from this base. Broker
  [charge documentation](https://zerodha.com/charges) and
  [IPFT charge documentation](https://support.zerodha.com/category/account-opening/resident-individual/ri-charges/articles/ipft-charges)
  substantiate the service-tax treatment; use dated IPFT amounts above rather
  than the current page rates.
- Slippage is a separate per-side basis-point sensitivity on mark turnover,
  not observed bid/ask, and does not alter the fee base. A later quote-based
  model should compute fees on the actual fill price and avoid double-counting
  the same price deterioration as both mark adjustment and slippage.
- Charges are unrounded (floating point) at the order level for mathematical
  reconciliation. Actual STT/stamp rounding, invoice-level aggregation and
  minimum/maximum per-account charges may differ. No broker-specific margin
  interest, GST input credit, income tax, trade-failure fee, location-specific
  unusual charges, delivery or option exercise/assignment is modeled here.

## Interface

```python
from datetime import date
from nifty_derivatives.historical_costs import HistoricalCosts, rates_on

costs = HistoricalCosts(option_slippage_bps=10, futures_slippage_bps=2)
day = date(2024, 10, 1)
buy = costs.breakdown(day, "option", 1, 50, 100.)
sell = costs.breakdown(day, "option", -1, 50, 100.)
fee, slip, turnover = costs.quote_trade(day, "option", -1, 50, 100.)
```

The hypothetical Rs 5,000 premium buy costs Rs 25.85217 in explicit charges;
the same premium sale costs Rs 30.70217. Ten bps adds Rs 5 per side. These are
hand-checked arithmetic examples, not observed trades or return estimates.
For futures, a Rs 1,000,000 sale at the same date incurs Rs 200 STT on notional
alone, demonstrating why it matters to distinguish premium from notional and
to include every hedge rebalance. Negative lots identify sales; zero lots
incur zero cost. Invalid date, quantity, order count or price fails closed.

Run `python -m unittest discover -s tests -p test_historical_costs.py -v`
for synthetic fee tests. No market files are read by the module or those tests.
