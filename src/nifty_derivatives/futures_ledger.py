"""Auditable daily futures/option mark-accounting ledger.

Cash-settled futures, signed option lots, and one-session decision lag.
The mark proxy is explicit: the engine never interprets a daily close as an
executable quote. No market-data loader or live execution is provided here.
"""
from dataclasses import dataclass
from datetime import date
from math import floor, copysign
from typing import Mapping
import numpy as np


def _integer(x):
    return isinstance(x, (int, np.integer)) and not isinstance(x, (bool, np.bool_))


def _positive_integer(x):
    return _integer(x) and x > 0


@dataclass(frozen=True)
class FutureMark:
    price: float
    lot_size: int
    expiry: date

    def __post_init__(self):
        if not np.isfinite(self.price) or self.price <= 0:
            raise ValueError("Future mark must be positive and finite")
        if not _positive_integer(self.lot_size):
            raise ValueError("Future lot must be a documented positive integer")
        if type(self.expiry) is not date:
            raise ValueError("Future expiry must be a date")


@dataclass(frozen=True)
class SessionMark:
    """One observed session in an externally supplied consecutive index."""
    day: date
    session: int
    option_price: float
    futures: Mapping[str, FutureMark]
    # Actual option margin never inferred from option premium. Supply a
    # scenario estimate per SHORT option lot only when margin is modeled.
    short_option_margin_per_lot: float | None = None

    def __post_init__(self):
        if type(self.day) is not date or not _integer(self.session):
            raise ValueError("A dated integer session index is required")
        if not np.isfinite(self.option_price) or self.option_price < 0:
            raise ValueError("Missing or invalid option mark")
        if self.short_option_margin_per_lot is not None and (
            not np.isfinite(self.short_option_margin_per_lot) or
            self.short_option_margin_per_lot < 0
        ):
            raise ValueError("Invalid short-option margin assumption")
        for key, value in self.futures.items():
            if not isinstance(key, str) or not key or not isinstance(value, FutureMark):
                raise ValueError("Future marks need explicit contract IDs")
            if self.day > value.expiry:
                raise ValueError("Future mark after contract expiry")


@dataclass(frozen=True)
class HedgeDecision:
    """At as_of, choose contract and option delta per unit; trade one session later."""
    as_of: date
    contract: str | None
    delta: float

    def __post_init__(self):
        if type(self.as_of) is not date or not np.isfinite(self.delta):
            raise ValueError("Dated finite delta required")
        if self.contract is None and self.delta != 0:
            raise ValueError("Unhedged decision requires zero delta")
        if self.contract is not None and (not isinstance(self.contract, str) or not self.contract):
            raise ValueError("Invalid contract ID")


@dataclass(frozen=True)
class LedgerCosts:
    option_fee_bps: float = 0.
    option_slippage_bps: float = 0.
    option_fee_per_lot: float = 0.
    futures_fee_bps: float = 0.
    futures_slippage_bps: float = 0.
    futures_fee_per_lot: float = 0.

    def __post_init__(self):
        if not all(np.isfinite(v) and v >= 0 for v in self.__dict__.values()):
            raise ValueError("Costs must be explicit finite nonnegative inputs")

    def quote(self, instrument, lots, lot_size, mark):
        turnover = abs(lots) * lot_size * mark
        fee = turnover * getattr(self, instrument + "_fee_bps") / 1e4
        fee += abs(lots) * getattr(self, instrument + "_fee_per_lot")
        slip = turnover * getattr(self, instrument + "_slippage_bps") / 1e4
        return fee, slip, turnover

    def quote_trade(self, day, instrument, lots, lot_size, mark):
        # Uniform dated interface; this legacy scenario is date-invariant.
        return self.quote(instrument, lots, lot_size, mark)


@dataclass(frozen=True)
class Funding:
    """Scenario funding assumptions. Rates annual decimals, ACT/365.

    Margin reserve is not a cash expense. Free cash = cash less
    estimated margin. Interest accrues on prior-session free cash, charged
    or credited to total cash. Margin reserve earns no interest here.
    """
    credit_rate: float = 0.
    debit_rate: float = 0.
    future_margin_fraction: float = 0.
    model_short_option_margin: bool = False
    enforce_free_cash: bool = False

    def __post_init__(self):
        if not all(np.isfinite(v) and v >= 0 for v in
                   (self.credit_rate, self.debit_rate, self.future_margin_fraction)):
            raise ValueError("Funding assumptions must be nonnegative finite")
        if self.future_margin_fraction > 1:
            raise ValueError("Margin fraction must be in [0,1]")


@dataclass(frozen=True)
class Trade:
    day: date
    instrument: str
    contract: str | None
    lots: int
    mark: float
    lot_size: int
    purpose: str
    fee: float
    slippage: float
    turnover: float


@dataclass(frozen=True)
class LedgerDay:
    day: date
    option_lots: int
    future_contract: str | None
    future_lots: int
    future_mtm: float
    premium_cashflow: float
    interest: float
    daily_fees: float
    daily_slippage: float
    margin: float
    cash: float
    equity: float
    free_cash: float


@dataclass(frozen=True)
class FuturesHedgeResult:
    timeline: tuple[LedgerDay, ...]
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
    reconciliation_error: float
    mark_proxy: str


def round_lots(units, lot_size):
    """Nearest whole lot; half ties away from zero, no fractional lots."""
    if not np.isfinite(units) or not _positive_integer(lot_size):
        raise ValueError("Invalid hedge units or lot size")
    return int(copysign(floor(abs(units) / lot_size + .5), units))


def _mark(session, contract):
    if contract not in session.futures:
        raise ValueError(f"Missing explicit future mark: {contract}, {session.day}")
    return session.futures[contract]


def _same_contract(a, b):
    if a.lot_size != b.lot_size or a.expiry != b.expiry:
        raise ValueError("Contract lot or expiry amendment not reconciled")


def futures_hedge_episode(
    sessions, decisions, option_lots, option_lot_size, option_expiry,
    *, mark_proxy, costs=LedgerCosts(), funding=Funding(), initial_cash=0.
):
    """Book one constant signed option exposure with one-session lag.

    sessions[0] is the information date (no trading). Open the option at
    sessions[1]; close it on sessions[-1], or use a supplied explicit
    settlement payoff at expiry. No claim of fill/synchronization.
    decisions[i] must be dated sessions[i] (i=0,...,n-3), target
    option delta per underlying unit plus futures contract ID. Execute at
    mark of sessions[i+1]; the terminal date liquidates, never rebalances.
    Every held future has an explicit daily mark, including exit of an old
    contract and entry of a new one on any roll date. Expiration/lot changes
    are checked; known-session gaps fail rather than filled.

    All cash, fees, variation margin and P&L are in currency for the given
    option/future multipliers. No full margin engine, exercise taxes, or
    return claim; funding and costs are scenario inputs, not historical fees.
    """
    s = tuple(sessions); ds = tuple(decisions)
    if len(s) < 3 or len(ds) != len(s)-2:
        raise ValueError("Need decision, entry and exit sessions; one decision per nonterminal execution")
    if not _integer(option_lots) or not option_lots or not _positive_integer(option_lot_size):
        raise ValueError("Signed nonzero option lots and documented positive lot size required")
    if type(option_expiry) is not date or s[-1].day > option_expiry:
        raise ValueError("Cannot close after option expiry")
    if not isinstance(mark_proxy, str) or not mark_proxy.strip():
        raise ValueError("Explicit mark proxy description required")
    if not np.isfinite(initial_cash) or initial_cash < 0:
        raise ValueError("Invalid initial cash")
    if funding.enforce_free_cash and option_lots < 0 and not funding.model_short_option_margin:
        raise ValueError("Free-cash enforcement for shorts needs explicit option margin modeling")
    if any(b.session != a.session + 1 or b.day <= a.day for a,b in zip(s,s[1:])):
        raise ValueError("Missing or unordered known sessions")
    for i,d in enumerate(ds):
        if d.as_of != s[i].day:
            raise ValueError("Decision date not equal to prior known session")
        if d.contract is not None:
            quote = _mark(s[i],d.contract)
            if quote.expiry <= s[i+1].day:
                raise ValueError("Cannot open future on/after its expiry")
    cash = float(initial_cash)
    current_lots = 0
    held_id, held_lots = None, 0
    trades, history = [], []
    fund_pnl = vm_pnl = 0.
    prev_margin = 0.
    option_units = option_lots * option_lot_size

    def make_trade(day, instrument, contract, lots, lot_size, mark, purpose):
        if not lots:
            return
        fee, slip, turnover = costs.quote(instrument, lots, lot_size, mark)
        trades.append(Trade(day,instrument,contract,lots,mark,lot_size,
                            purpose,float(fee),float(slip),float(turnover)))

    # Only session index 1 onward is the accounting episode. Funding starts
    # when exposure opens (no pre-entry idle interest).
    for i in range(1,len(s)):
        a = s[i-1]; b = s[i]; terminal = i == len(s)-1
        interest = vm = premium = 0.
        before = len(trades)
        if i > 1:
            free = cash - prev_margin
            rate = funding.credit_rate if free >= 0 else funding.debit_rate
            interest = free * np.expm1(rate * ((b.day-a.day).days/365.))
            cash += interest; fund_pnl += interest
        if held_id is not None and held_lots:
            p = _mark(a,held_id); q = _mark(b,held_id)
            _same_contract(p,q)
            vm = held_lots * p.lot_size * (q.price-p.price)
            cash += vm; vm_pnl += vm
        if i == 1:
            current_lots = option_lots
            premium = -option_units * b.option_price
            make_trade(b.day,"option",None,option_lots,option_lot_size,b.option_price,"open")
        elif terminal:
            current_lots = 0
            premium = option_units * b.option_price
            make_trade(b.day,"option",None,-option_lots,option_lot_size,b.option_price,"close")
        cash += premium

        target_id, target_lots = None, 0
        if not terminal:
            decision = ds[i-1]
            if decision.contract is not None:
                q = _mark(b,decision.contract); p = _mark(a,decision.contract)
                _same_contract(p,q)
                target_lots = round_lots(-option_units*decision.delta,q.lot_size)
                if target_lots:target_id = decision.contract

        if held_id != target_id:
            if held_id is not None:
                q = _mark(b,held_id)
                make_trade(b.day,"futures",held_id,-held_lots,q.lot_size,q.price,
                           "roll_exit" if target_id else "close")
            if target_id is not None:
                q = _mark(b,target_id)
                make_trade(b.day,"futures",target_id,target_lots,q.lot_size,q.price,
                           "roll_entry" if held_id else "open")
        elif target_id is not None:
            q = _mark(b,target_id)
            make_trade(b.day,"futures",target_id,target_lots-held_lots,q.lot_size,q.price,"rebalance")
        held_id, held_lots = target_id,target_lots
        daily = trades[before:]
        fees = sum(t.fee for t in daily); slip = sum(t.slippage for t in daily)
        cash -= fees+slip

        margin = 0.
        if held_id is not None:
            q = _mark(b,held_id)
            margin += abs(held_lots)*q.lot_size*q.price*funding.future_margin_fraction
        if current_lots < 0 and funding.model_short_option_margin:
            if b.short_option_margin_per_lot is None:
                raise ValueError("Missing explicit short-option margin assumption")
            margin += abs(current_lots)*b.short_option_margin_per_lot
        free = cash-margin
        equity = cash+current_lots*option_lot_size*b.option_price
        if funding.enforce_free_cash and free < -1e-8:
            raise ValueError("Insufficient modeled free cash; no implicit capital injection")
        if not np.isfinite([vm,premium,interest,cash,equity,margin,free]).all():
            raise ValueError("Nonfinite ledger")
        history.append(LedgerDay(b.day,current_lots,held_id,held_lots,float(vm),
                                float(premium),float(interest),float(fees),float(slip),
                                float(margin),float(cash),float(equity),float(free)))
        prev_margin = margin

    option_pnl = option_units*(s[-1].option_price-s[1].option_price)
    fees = sum(t.fee for t in trades); slip = sum(t.slippage for t in trades)
    ot = sum(t.turnover for t in trades if t.instrument=="option")
    ft = sum(t.turnover for t in trades if t.instrument=="futures")
    gross = option_pnl+vm_pnl
    expected = gross+fund_pnl-fees-slip
    net = cash-initial_cash
    err = net-expected
    scale = max(1.,initial_cash,ot+ft,abs(expected))
    if not np.isfinite([net,expected,err]).all() or abs(err)>1e-10*scale:
        raise ValueError("Cash ledger does not reconcile")
    return FuturesHedgeResult(tuple(history),tuple(trades),float(option_pnl),float(vm_pnl),
                              float(fund_pnl),float(gross),float(net),float(fees),float(slip),
                              float(ot+ft),float(ot),float(ft),float(max(h.margin for h in history)),
                              float(err),mark_proxy)
