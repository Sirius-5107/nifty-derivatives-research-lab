"""Dated NSE F&O transaction cost *scenario*, covering 2022–2024.

The dated statutory rates and exchange/IPFT schedules are documented in
docs/PHASE9_COSTS.md. Broker pricing, order count and execution slippage are
explicit assumptions, not historical invoices or executable quotes. All fees
are unrounded at trade level and assessed on the supplied mark turnover. Only
ordinary pre-expiry buys/sells are supported (no exercise/assignment).
"""

from dataclasses import dataclass
from datetime import date
from math import isfinite
from numbers import Integral, Real


START = date(2022, 1, 1)
END = date(2024, 12, 31)
SEBI_GST_CHANGE = date(2022, 7, 18)


@dataclass(frozen=True)
class FeeRates:
    """Decimal rates on premium turnover (options) or traded value (futures)."""

    option_exchange: float
    futures_exchange: float
    option_stt: float
    futures_stt: float
    option_ipft: float
    futures_ipft: float
    option_stamp: float = 0.00003
    futures_stamp: float = 0.00002
    sebi: float = 0.000001
    gst: float = 0.18


# Exchange recovery rates prior to 2024-10-01 use the published retail-broker
# schedule (also consistent with the corresponding NSE marginal slabs), not a
# reconstruction of the exchange's broker-wide monthly turnover bill.
_PERIODS = (
    (START, FeeRates(0.00053, 0.000020, 0.0005, 0.0001, 0.000000001, 0.000000001)),
    (date(2023, 4, 1), FeeRates(0.00050, 0.000019, 0.000625, 0.000125, 0.000005, 0.000001)),
    (date(2024, 4, 1), FeeRates(0.000495, 0.0000188, 0.000625, 0.000125, 0.000005, 0.000001)),
    (date(2024, 10, 1), FeeRates(0.0003503, 0.0000173, 0.001, 0.0002, 0.000005, 0.000001)),
)


def rates_on(day):
    """Return the fee schedule for a date in the exploratory study only."""
    if type(day) is not date or not START <= day <= END:
        raise ValueError("Historical costs support 2022–2024 calendar dates only")
    return next(rates for start, rates in reversed(_PERIODS) if start <= day)


def _finite_nonnegative(x):
    return isinstance(x, Real) and not isinstance(x, bool) and isfinite(x) and x >= 0


def _integer(x):
    return isinstance(x, Integral) and not isinstance(x, bool)


@dataclass(frozen=True)
class CostBreakdown:
    day: date
    instrument: str
    side: str
    turnover: float
    brokerage: float
    stt: float
    stamp_duty: float
    exchange: float
    sebi: float
    ipft: float
    gst: float
    slippage: float

    @property
    def fee(self):
        """Total explicit charges, excluding the separate fill-friction proxy."""
        return self.brokerage + self.stt + self.stamp_duty + self.exchange + self.sebi + self.ipft + self.gst

    @property
    def total(self):
        return self.fee + self.slippage


@dataclass(frozen=True)
class HistoricalCosts:
    """Research fee scenario with signed trades and one order per default quote.

    Positive `lots` buys and negative `lots` sells, regardless of position
    direction. When `orders > 1`, divide absolute lots as evenly as possible
    across orders at the common mark; this is an explicitly assumed allocation.
    Do not apply these rates to exercise, assignment, or market settlement.
    """

    option_slippage_bps: float = 0.0
    futures_slippage_bps: float = 0.0
    option_brokerage_per_order: float = 20.0
    futures_brokerage_rate: float = 0.0003
    futures_brokerage_cap: float = 20.0

    def __post_init__(self):
        if not all(_finite_nonnegative(v) for v in self.__dict__.values()):
            raise ValueError("Explicit cost assumptions must be finite and nonnegative")

    def breakdown(self, day, instrument, lots, lot_size, mark, *, orders=1):
        rates = rates_on(day)
        if instrument not in ("option", "futures"):
            raise ValueError("Only option/futures trades supported")
        if not _integer(lots) or not _integer(lot_size) or lot_size <= 0:
            raise ValueError("Signed whole lots and positive integer lot size required")
        if not _finite_nonnegative(mark) or mark <= 0:
            raise ValueError("Trade mark must be finite and positive")
        if not _integer(orders) or orders <= 0 or (lots and orders > abs(lots)):
            raise ValueError("Orders must allocate at least one whole lot per order")
        side = "buy" if lots > 0 else "sell" if lots < 0 else "none"
        units = int(abs(lots)) * int(lot_size)
        turnover = units * float(mark)
        if not isfinite(turnover):
            raise ValueError("Non-finite turnover")

        if not lots:
            brokerage = 0.0
        elif instrument == "option":
            brokerage = self.option_brokerage_per_order * orders
        else:
            count, remainder = divmod(abs(int(lots)), int(orders))
            per_lot = int(lot_size) * float(mark) * self.futures_brokerage_rate
            brokerage = ((orders - remainder) * min(count * per_lot, self.futures_brokerage_cap)
                         + remainder * min((count + 1) * per_lot, self.futures_brokerage_cap))

        stt = turnover * getattr(rates, f"{instrument}_stt") if lots < 0 else 0.0
        stamp = turnover * getattr(rates, f"{instrument}_stamp") if lots > 0 else 0.0
        exchange = turnover * getattr(rates, f"{instrument}_exchange")
        sebi = turnover * rates.sebi
        ipft = turnover * getattr(rates, f"{instrument}_ipft")
        gst_base = brokerage + exchange + ipft + (sebi if day >= SEBI_GST_CHANGE else 0.0)
        gst = rates.gst * gst_base
        slippage = turnover * getattr(self, f"{instrument}_slippage_bps") / 10_000
        result = CostBreakdown(day, instrument, side, turnover, brokerage, stt, stamp,
                               exchange, sebi, ipft, gst, slippage)
        if not isfinite(result.total):
            raise ValueError("Non-finite total cost")
        return result

    def quote_trade(self, day, instrument, lots, lot_size, mark, *, orders=1):
        b = self.breakdown(day, instrument, lots, lot_size, mark, orders=orders)
        return b.fee, b.slippage, b.turnover

    quote = quote_trade
