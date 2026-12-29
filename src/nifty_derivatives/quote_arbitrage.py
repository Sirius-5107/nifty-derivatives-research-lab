"""Quote-first static option-portfolio bounds.

Pure arithmetic; not a simulator, order router or source adapter. Worst-side
prices, contemporaneous quotes, same expiry and documented quantities required.
Payoff bounds assume European cash settlement, S_T >= 0, no intermediate cash
flows, and independently supplied conservative settlement cost per lot.
"""
from dataclasses import dataclass
from datetime import datetime
from math import isfinite, inf
from itertools import combinations
from collections import Counter


@dataclass(frozen=True)
class Quote:
    contract_id: str
    underlying: str
    expiry: datetime
    observed_at: datetime
    strike: float
    kind: str
    bid: float
    ask: float
    bid_lots: int
    ask_lots: int
    lot_size: int

    def __post_init__(self):
        if not self.contract_id or not self.underlying:
            raise ValueError("Explicit contract and underlying IDs required")
        if self.observed_at.tzinfo is None or self.expiry.tzinfo is None:
            raise ValueError("Timezone-aware timestamps required")
        if self.expiry <= self.observed_at:
            raise ValueError("Quote at/after expiry")
        if self.kind not in ("CE", "PE") or not all(isfinite(x) for x in
                (self.strike,self.bid,self.ask)) or self.strike <= 0 or not 0 <= self.bid <= self.ask:
            raise ValueError("Invalid quote")
        if not all(type(x) is int for x in (self.bid_lots,self.ask_lots,self.lot_size)):
            raise ValueError("Integer lot/depth required")
        if min(self.bid_lots,self.ask_lots)<0 or self.lot_size<=0:
            raise ValueError("Invalid lot/depth")


@dataclass(frozen=True)
class PackageBound:
    legs: tuple
    capacity_lots: int
    minimum_payoff: float
    maximum_payoff: float
    minimum_present_value_net: float
    upfront_debit: float
    fees: float
    settlement_cost_pv: float

    @property
    def candidate(self):
        return self.capacity_lots > 0 and self.minimum_present_value_net > 1e-9


def static_bound(legs, *, as_of, discount_low, discount_high,
                 max_age_seconds, execution_fee_per_leg_lot,
                 max_settlement_cost_per_leg_lot):
    """Worst-side present-value floor for a one-package trade.

    Use lower/upper discount factors to conservatively discount positive/
    negative terminal net cash respectively. Fees are currency per lot; not
    exchange estimates. Depth is observable capacity only, not guaranteed fill.
    """
    legs=tuple(legs)
    if not legs or as_of.tzinfo is None:
        raise ValueError("Dated quote package required")
    values=(discount_low,discount_high,max_age_seconds,execution_fee_per_leg_lot,
            max_settlement_cost_per_leg_lot)
    if not all(isfinite(x) for x in values) or not 0<discount_low<=discount_high or min(values[2:])<0:
        raise ValueError("Explicit conservative cost/funding/age assumptions required")
    if len({q.contract_id for q,n in legs})!=len(legs):
        raise ValueError("Net duplicate contract IDs before assessing package")
    if any(type(n) is not int or n==0 for q,n in legs):
        raise ValueError("Nonzero integer lots required")
    if len({(q.underlying,q.expiry,q.lot_size) for q,n in legs})!=1:
        raise ValueError("Require common underlying, actual expiry, multiplier")
    for q,n in legs:
        if not 0 <= (as_of-q.observed_at).total_seconds() <= max_age_seconds or as_of>=q.expiry:
            raise ValueError("Quote stale, future-dated, or expired")
    capacity=min((q.ask_lots if n>0 else q.bid_lots)//abs(n) for q,n in legs)
    debit=sum(n*q.lot_size*(q.ask if n>0 else q.bid) for q,n in legs)
    fees=sum(abs(n)*execution_fee_per_leg_lot for q,n in legs)
    settlement=sum(abs(n)*max_settlement_cost_per_leg_lot for q,n in legs)
    def payoff(s):
        return sum(n*q.lot_size*(max(s-q.strike,0) if q.kind=="CE" else max(q.strike-s,0))
                   for q,n in legs)
    points=[payoff(k) for k in sorted({0.}|{q.strike for q,n in legs})]
    slope=sum(n*q.lot_size for q,n in legs if q.kind=="CE")
    minimum=-inf if slope<0 else min(points)
    maximum=inf if slope>0 else max(points)
    terminal_floor=minimum-settlement
    bound=terminal_floor*(discount_low if terminal_floor>=0 else discount_high)-debit-fees
    return PackageBound(tuple((q.contract_id,n) for q,n in legs),capacity,minimum,maximum,
                        bound,debit,fees,settlement*discount_high)


def enumerate_candidates(quotes, **assumptions):
    """Adjacent-strike monotonic/bounded spreads, symmetric butterflies, boxes.

    Every candidate priced both directions by exact payoff bound. No forward
    quote assumed and no inferred synthetic cash financing trade in isolation.
    Enumeration is intentionally local, not an exhaustive LP.
    """
    quotes=tuple(quotes)
    if not quotes:return ()
    if len({(q.underlying,q.expiry,q.lot_size) for q in quotes})!=1:
        raise ValueError("Pass one same-expiry quote slice")
    table={(q.strike,q.kind):q for q in quotes}
    if len(table)!=len(quotes):raise ValueError("Duplicate strike/kind")
    strikes=sorted({q.strike for q in quotes})
    packages=[]
    def add(name,legs):
        try:bound=static_bound(legs,**assumptions)
        except ValueError as e:
            if "Quote stale" not in str(e):raise
            packages.append((name,None,str(e)))
            return
        packages.append((name,bound,None))
    for kind in ("CE","PE"):
        ks=[k for k in strikes if (k,kind) in table]
        for a,b in zip(ks,ks[1:]):
            for sign in (1,-1):
                add("vertical",((table[a,kind],sign),(table[b,kind],-sign)))
        for a,b,c in zip(ks,ks[1:],ks[2:]):
            if abs((b-a)-(c-b))>1e-10*max(1,c):continue
            for sign in (1,-1):
                add("butterfly",((table[a,kind],sign),(table[b,kind],-2*sign),(table[c,kind],sign)))
    ks=[k for k in strikes if (k,"CE") in table and (k,"PE") in table]
    for a,b in zip(ks,ks[1:]):
        for sign in (1,-1):
            add("box",((table[a,"CE"],sign),(table[b,"CE"],-sign),
                       (table[b,"PE"],sign),(table[a,"PE"],-sign)))
    return tuple(packages)
