"""Toy quote/queue execution and causal flow forecasts.

These routines require ordered, synchronized observations. They say nothing
about real orders or fills without corresponding data; aggressive volume
must be available by side at the resting quote, not just total bar volume.
"""
from dataclasses import dataclass
from math import isfinite
import numpy as np

@dataclass(frozen=True)
class Quote:
    bid: float
    ask: float
    bid_depth: float = 1.
    ask_depth: float = 1.
    def __post_init__(self):
        if not all(isfinite(x) for x in (self.bid,self.ask,self.bid_depth,self.ask_depth)):
            raise ValueError("Nonfinite quote")
        if not (0 < self.bid <= self.ask and min(self.bid_depth,self.ask_depth)>=0):
            raise ValueError("Invalid bid, ask or displayed depth")
    @property
    def mid(self):
        return (self.bid+self.ask)/2
    @property
    def spread(self):
        return self.ask-self.bid

@dataclass(frozen=True)
class FlowEpisode:
    origin: int
    entry: int
    exit: int
    imbalance: float
    origin_quote: Quote
    entry_quote: Quote
    exit_quote: Quote
    # Executed market sell and buy volume AT THE RESTING ORDER'S PRICE
    # only, respectively. No generic volume/CLOB queue inference.
    sell_volume_at_bid: float
    buy_volume_at_ask: float
    def __post_init__(self):
        if not 0<=self.origin<self.entry<self.exit:
            raise ValueError("Origin must precede entry and exit")
        if not isfinite(self.imbalance) or abs(self.imbalance)>1:
            raise ValueError("Signed imbalance must be in [-1,1]")
        for v in (self.sell_volume_at_bid,self.buy_volume_at_ask):
            if not isfinite(v) or v<0:
                raise ValueError("Invalid executed volume")

def fit_flow(rows, asof, window=252, minimum=60):
    """Predict later entry-to-exit mid-price change. Only completed outcomes."""
    if window<minimum or minimum<2:
        raise ValueError("Invalid training window")
    origins=[r.origin for r in rows]
    if len(set(origins)) != len(origins):
        raise ValueError("Duplicate origin")
    completed=sorted((r for r in rows if r.exit<=asof),key=lambda r:r.origin)[-window:]
    if len(completed)<minimum:
        return (0.,0.,len(completed))
    x=np.array([r.imbalance for r in completed])
    y=np.array([r.exit_quote.mid-r.entry_quote.mid for r in completed])
    if np.var(x)<1e-12:
        return (0.,0.,len(completed))
    # simple frozen form with shrinkage toward zero
    slope=float(np.mean((x-x.mean())*(y-y.mean()))/np.var(x))
    return (float((y.mean()-slope*x.mean())*len(x)/(len(x)+60)), slope*len(x)/(len(x)+60),len(x))

def choose_side(prediction, cost_buffer):
    if not isfinite(prediction) or not isfinite(cost_buffer) or cost_buffer<0:
        raise ValueError("Invalid forecast / cost buffer")
    return int(prediction>cost_buffer)-int(prediction < -cost_buffer)

def taker_episode(r, side, fee=0., qty=1.):
    """Next-quote entry; later marketable exit. Both visible depths required."""
    if side not in (-1,0,1) or not isfinite(qty) or not isfinite(fee) or qty<=0 or fee<0:
        raise ValueError("Invalid trade")
    if side==0:
        return dict(filled=0.,net=0.,mid_move=0.,entry_cost=0.)
    if side==1:
        fill = r.entry_quote.ask_depth >= qty and r.exit_quote.bid_depth >= qty
        buy, sell = r.entry_quote.ask, r.exit_quote.bid
    else:
        fill = r.entry_quote.bid_depth >= qty and r.exit_quote.ask_depth >= qty
        buy, sell = r.exit_quote.ask, r.entry_quote.bid
    # Fail closed; cannot infer price for volume beyond displayed depth.
    if not fill:
        return dict(filled=None,net=None,mid_move=None,entry_cost=None)
    return dict(filled=qty,net=qty*(sell-buy-2*fee),
                mid_move=side*(r.exit_quote.mid-r.entry_quote.mid),
                entry_cost=r.entry_quote.spread/2+fee)

def passive_episode(r, side, fee=0., qty=1., queue_multiplier=1.):
    """One resting order at next-quote bid/ask, FIFO volume with partial fills.

    No cancellations ahead, re-quoting or latency beyond one observation.
    If partly filled, account for actual volume; if exit depth is insufficient,
    return unresolved rather than pretend the trade was exited.
    """
    if (side not in (-1,0,1) or not all(isfinite(x) for x in (fee,qty,queue_multiplier))
        or fee<0 or qty<=0 or queue_multiplier<0):
        raise ValueError("Invalid passive trade or queue")
    if side==0:
        return dict(filled=0.,net=0.,mid_move=0.,entry_cost=0.)
    q=(r.entry_quote.bid_depth if side==1 else r.entry_quote.ask_depth)*queue_multiplier
    volume=r.sell_volume_at_bid if side==1 else r.buy_volume_at_ask
    filled=min(qty,max(0.,volume-q))
    if not filled:
        return dict(filled=0.,net=0.,mid_move=0.,entry_cost=0.)
    if (r.exit_quote.bid_depth if side==1 else r.exit_quote.ask_depth)<filled:
        return dict(filled=filled,net=None,mid_move=None,entry_cost=None)
    net=(r.exit_quote.bid-r.entry_quote.bid if side==1
         else r.entry_quote.ask-r.exit_quote.ask)-2*fee
    return dict(filled=filled,net=filled*net,
                mid_move=side*(r.exit_quote.mid-r.entry_quote.mid),
                entry_cost=-r.entry_quote.spread/2+fee)
