"""Multi-contract portfolio accounting, not an exchange execution simulator.

Each decision is a complete signed integer-lot target book at session t,
executed at t+1's explicitly named mark proxy. All legs share one cash account.
Expiry settlement and contract amendments are unsupported: liquidate strictly
before expiry. Calendar completeness is conditional on the external index.
"""
from dataclasses import dataclass
from datetime import date
from math import isfinite, isclose
from typing import Mapping
from types import MappingProxyType

from .futures_ledger import LedgerCosts, Funding, Trade, _integer, _positive_integer
from .historical_costs import HistoricalCosts


@dataclass(frozen=True)
class ContractMark:
    instrument: str
    price: float
    lot_size: int
    expiry: date
    short_option_margin_per_lot: float | None = None

    def __post_init__(self):
        if self.instrument not in ("option", "futures"):
            raise ValueError("Instrument must be option or futures")
        if not isfinite(self.price) or self.price < 0 or (self.instrument == "futures" and self.price == 0):
            raise ValueError("Invalid contract price")
        if not _positive_integer(self.lot_size) or type(self.expiry) is not date:
            raise ValueError("Documented positive integer lot and dated expiry required")
        margin = self.short_option_margin_per_lot
        if margin is not None and (self.instrument != "option" or not isfinite(margin) or margin < 0):
            raise ValueError("Invalid short-option scenario margin")

    @property
    def identity(self):
        return self.instrument, self.lot_size, self.expiry


@dataclass(frozen=True)
class PortfolioSession:
    day: date
    session: int
    marks: Mapping[str, ContractMark]

    def __post_init__(self):
        if type(self.day) is not date or not _integer(self.session):
            raise ValueError("Dated integer session required")
        for key, mark in self.marks.items():
            if not isinstance(key, str) or not key or not isinstance(mark, ContractMark):
                raise ValueError("Explicit contract ID and mark required")
            if self.day > mark.expiry:
                raise ValueError("Post-expiry mark")
        object.__setattr__(self, "marks", MappingProxyType(dict(self.marks)))


def net_targets(*books: Mapping[str, int]) -> dict[str, int]:
    """Net signed integer target lots before costing externally executed trades."""
    net = {}
    for book in books:
        for key, lots in book.items():
            if not isinstance(key, str) or not key or not _integer(lots):
                raise ValueError("Target books require explicit IDs and signed integer lots")
            net[key] = net.get(key, 0) + int(lots)
    return {k: v for k, v in net.items() if v}


@dataclass(frozen=True)
class PortfolioDecision:
    as_of: date
    targets: Mapping[str, int]

    def __post_init__(self):
        if type(self.as_of) is not date:
            raise ValueError("Dated decision required")
        object.__setattr__(self, "targets", MappingProxyType(net_targets(self.targets)))


@dataclass(frozen=True)
class PortfolioDay:
    day: date
    positions: Mapping[str, int]
    option_mtm: float
    future_mtm: float
    premium_cashflow: float
    option_market_value: float
    interest: float
    fees: float
    slippage: float
    margin: float
    cash: float
    equity: float
    free_cash: float
    reconciliation_error: float


@dataclass(frozen=True)
class PortfolioResult:
    mark_proxy: str
    timeline: tuple[PortfolioDay, ...]
    trades: tuple[Trade, ...]
    option_pnl: float
    future_pnl: float
    funding_pnl: float
    gross_pnl: float
    net_pnl: float
    fees: float
    slippage: float
    turnover: float
    option_turnover: float
    futures_turnover: float
    peak_margin: float
    min_free_cash: float
    initial_cash: float
    terminal_cash: float
    reconciliation_error: float


def portfolio_episode(sessions, decisions, *, mark_proxy: str,
                      costs: LedgerCosts | HistoricalCosts = LedgerCosts(), funding: Funding = Funding(),
                      initial_cash: float = 0.) -> PortfolioResult:
    """Account for full target books with lagged decisions and forced terminal exit.

    The first session has no exposure, each interior session executes the
    previous session's target, and the final session flattens the book. Option
    premiums move cash; variation margin moves futures cash only; marking the
    option inventory brings cash to equity. Margin is an additive reserve,
    with no cross-leg offsets. Costs/funding/margin are *scenario* inputs.
    Net P&L is absolute currency units, not a return on hypothetical margin.
    """
    if not isinstance(mark_proxy, str) or not mark_proxy.strip():
        raise ValueError("Explicit mark proxy label required")
    if not isfinite(initial_cash) or initial_cash < 0:
        raise ValueError("Initial cash must be nonnegative finite")
    sessions, decisions = tuple(sessions), tuple(decisions)
    if len(sessions) < 3 or len(decisions) != len(sessions) - 2:
        raise ValueError("Require first observation, at least one execution, terminal liquidation; one target per interior execution")
    if not isinstance(costs, (LedgerCosts, HistoricalCosts)) or not isinstance(funding, Funding):
        raise ValueError("Explicit LedgerCosts/HistoricalCosts and Funding objects required")
    known = {}
    for i, session in enumerate(sessions):
        if not isinstance(session, PortfolioSession):
            raise ValueError("PortfolioSession required")
        if i and (session.day <= sessions[i - 1].day or session.session != sessions[i - 1].session + 1):
            raise ValueError("Calendar gap or out-of-order session")
        for key, mark in session.marks.items():
            if key in known and known[key] != mark.identity:
                raise ValueError("Contract identity/lot amendment unsupported: " + key)
            known[key] = mark.identity
    for i, decision in enumerate(decisions):
        if not isinstance(decision, PortfolioDecision) or decision.as_of != sessions[i].day:
            raise ValueError("Decision must be dated immediately preceding execution")
        for key in decision.targets:
            if key not in sessions[i].marks:
                raise ValueError("Target contract not observed on decision day: " + key)

    cash = float(initial_cash)
    free_cash = cash
    positions = {}
    timeline, trades = [], []
    option_pnl = future_pnl = fund_pnl = total_fees = total_slippage = 0.
    for i, session in enumerate(sessions):
        prev = sessions[i - 1] if i else None
        target = {} if i == 0 or i == len(sessions) - 1 else dict(decisions[i - 1].targets)
        required = set(positions) | set(target)
        for key in sorted(required):
            if key not in session.marks:
                raise ValueError("Missing required held/traded contract mark: " + key)
            if session.day >= session.marks[key].expiry:
                raise ValueError("Expiry settlement unsupported; exit before expiry: " + key)
        interest = 0.
        if prev is not None:
            annual_rate = funding.credit_rate if free_cash >= 0 else funding.debit_rate
            interest = free_cash * annual_rate * (session.day - prev.day).days / 365.
        option_mtm = future_mtm = premium = fees = slip = 0.
        for key, lots in positions.items():
            mark, last = session.marks[key], prev.marks[key]
            pnl = lots * mark.lot_size * (mark.price - last.price)
            if mark.instrument == "option":
                option_mtm += pnl
            else:
                future_mtm += pnl
        for key in sorted(required):
            change = target.get(key, 0) - positions.get(key, 0)
            if not change:
                continue
            mark = session.marks[key]
            if mark.instrument == "option":
                premium -= change * mark.lot_size * mark.price
            fee, slippage, turnover = costs.quote_trade(session.day, mark.instrument, change, mark.lot_size, mark.price)
            fees += fee
            slip += slippage
            trades.append(Trade(session.day, mark.instrument, key, change, mark.price,
                                mark.lot_size, "terminal" if i == len(sessions) - 1 else "rebalance",
                                fee, slippage, turnover))
        cash += interest + future_mtm + premium - fees - slip
        market_value = sum(lots * session.marks[key].lot_size * session.marks[key].price
                           for key, lots in target.items() if session.marks[key].instrument == "option")
        margin = 0.
        for key, lots in target.items():
            mark = session.marks[key]
            if mark.instrument == "futures":
                margin += abs(lots) * mark.lot_size * mark.price * funding.future_margin_fraction
            elif lots < 0 and funding.model_short_option_margin:
                if mark.short_option_margin_per_lot is None:
                    raise ValueError("Missing short-option scenario margin: " + key)
                margin += abs(lots) * mark.short_option_margin_per_lot
        free_cash = cash - margin
        if funding.enforce_free_cash and any(lots < 0 and session.marks[key].instrument == "option"
                                            for key, lots in target.items()) and not funding.model_short_option_margin:
            raise ValueError("Free-cash enforcement needs short-option margin scenario")
        if funding.enforce_free_cash and any(session.marks[key].instrument == "futures" for key in target) and funding.future_margin_fraction <= 0:
            raise ValueError("Free-cash enforcement needs positive futures margin scenario")
        if funding.enforce_free_cash and free_cash < -1e-7:
            raise ValueError("Insufficient modeled free cash")
        equity = cash + market_value
        option_pnl += option_mtm
        future_pnl += future_mtm
        fund_pnl += interest
        total_fees += fees
        total_slippage += slip
        expected_equity = initial_cash + option_pnl + future_pnl + fund_pnl - total_fees - total_slippage
        if not isfinite(equity) or not isclose(equity, expected_equity, rel_tol=1e-10, abs_tol=1e-7):
            raise ArithmeticError("Portfolio cash/equity reconciliation failed")
        timeline.append(PortfolioDay(session.day, MappingProxyType(dict(target)), option_mtm, future_mtm,
                                     premium, market_value, interest, fees, slip, margin, cash,
                                     equity, free_cash, equity - expected_equity))
        positions = target
    gross = option_pnl + future_pnl
    net = gross + fund_pnl - total_fees - total_slippage
    option_turnover = sum(t.turnover for t in trades if t.instrument == "option")
    futures_turnover = sum(t.turnover for t in trades if t.instrument == "futures")
    return PortfolioResult(mark_proxy, tuple(timeline), tuple(trades), option_pnl, future_pnl,
                           fund_pnl, gross, net, total_fees, total_slippage,
                           option_turnover + futures_turnover, option_turnover, futures_turnover,
                           max(row.margin for row in timeline), min(row.free_cash for row in timeline),
                           initial_cash, cash, cash - initial_cash - net)
