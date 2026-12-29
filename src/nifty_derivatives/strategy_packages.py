"""Frozen origin selection and next-session multi-leg marked economics.

Selection never sees the later path. These are fixed illustrative one-lot
packages, not vega-neutral or exchange-executable fills.
"""
from dataclasses import dataclass
from math import log, isfinite
from .black import forward_greeks
from .implied import implied_volatility
from .portfolio_ledger import ContractMark, PortfolioSession, PortfolioDecision, portfolio_episode
from .futures_ledger import LedgerCosts, Funding

@dataclass(frozen=True)
class Leg:
    expiry: object
    strike: float
    side: str
    lots: int
    @property
    def key(self):
        return f"OPT:{self.expiry}:{self.strike:.12g}:{self.side}"

def _chain(s, lo, hi, target):
    eligible = [c for c in s.chains if lo <= (c.expiry-s.day).days <= hi
                and c.expiry in s.expiry_future and c.independent_forward is not None]
    if not eligible:
        raise ValueError("No supported expiry in fixed window")
    return min(eligible, key=lambda c: (abs((c.expiry-s.day).days-target), c.expiry))

def _strikes(c, sides):
    sets = [{m.strike for m in c.marks if m.kind == side} for side in sides]
    return sorted(set.intersection(*sets))

def _k(c, sides, moneyness, predicate=lambda x:True):
    f = c.independent_forward
    ks = [k for k in _strikes(c,sides) if predicate(k)]
    if not ks:
        raise ValueError("No supported strike")
    k = min(ks,key=lambda k:(abs(log(k/f)-moneyness),k))
    if abs(log(k/f)-moneyness) > .025:
        raise ValueError("Strike too far from fixed target moneyness")
    return k

def select_package(s, family, direction=1, residual=None):
    """Positive direction = long skew, long far-minus-near, short variance,
    or short rich center. direction=0 preserves a cash/no-trade slot."""
    if direction not in (-1,0,1):
        raise ValueError("Invalid direction")
    if direction == 0:
        return ()
    def leg(c,k,side,n):
        s.option(c.expiry,k,side)
        if (c.expiry,k,side) not in s.option_lots:
            raise ValueError("Missing origin lot")
        return Leg(c.expiry,k,side,n*direction)
    if family == "residual":
        if residual is None:
            raise ValueError("Exact origin residual contract required")
        expiry,k,side = residual
        c,_ = s.option(expiry,k,side)
        if not 15 <= (expiry-s.day).days <= 90:
            raise ValueError("Outside fixed residual expiry support")
        ks = _strikes(c,(side,))
        candidates = [(k-a,a,2*k-a) for a in ks if a<k and 2*k-a in ks]
        if not candidates:
            raise ValueError("No symmetric butterfly neighbors")
        _,a,b = min(candidates)
        return (leg(c,a,side,1),leg(c,k,side,-2),leg(c,b,side,1))
    c = _chain(s,21,45,30)
    if family == "skew":
        f=c.independent_forward
        p=_k(c,("PE",),-.05,lambda x:x<f)
        pw=_k(c,("PE",),-.10,lambda x:x<p)
        q=_k(c,("CE",),.05,lambda x:x>f)
        qw=_k(c,("CE",),.10,lambda x:x>q)
        return (leg(c,p,"PE",1),leg(c,pw,"PE",-1),leg(c,q,"CE",-1),leg(c,qw,"CE",1))
    if family == "term":
        far=_chain(s,46,90,60)
        a=_k(c,("CE","PE"),0)
        b=_k(far,("CE","PE"),0)
        return tuple(leg(x,k,side,n) for x,k,n in ((c,a,-1),(far,b,1)) for side in ("CE","PE"))
    if family == "variance":
        a=_k(c,("CE","PE"),0)
        p=_k(c,("PE",),-.10,lambda x:x<a)
        q=_k(c,("CE",),.10,lambda x:x>a)
        return (leg(c,p,"PE",1),leg(c,a,"PE",-1),leg(c,a,"CE",-1),leg(c,q,"CE",1))
    raise ValueError("Unknown family")

def build_episode(path, legs, *, hedge=True, short_margin_fraction=None):
    """Package retained until fixed liquidation; hedge chosen at prior close.
    Missing held marks invalidate the original path; no alternative selection."""
    sessions=[]; decisions=[]; identities={}
    for i,s in enumerate(path):
        marks={}; targets={}; delta_units={}; futures={}
        for l in legs:
            c,m=s.option(l.expiry,l.strike,l.side)
            fid,f=s.future(l.expiry)
            if not isfinite(c.independent_forward or float("nan")) or abs(c.independent_forward-f.price)>1e-8*max(1,f.price):
                raise ValueError("Unreconciled independent forward")
            if abs(c.T-(l.expiry-s.day).days/365)>1e-12 or c.T<=0:
                raise ValueError("Invalid expiry path")
            lot=s.option_lots.get((l.expiry,l.strike,l.side))
            if lot is None:raise ValueError("Missing path lot")
            if identities.setdefault(l.key,(lot,fid,f.lot_size))!=(lot,fid,f.lot_size):
                raise ValueError("Contract identity changed")
            margin=None if short_margin_fraction is None else f.price*lot*short_margin_fraction
            marks[l.key]=ContractMark("option",m.price,lot,l.expiry,margin)
            marks[fid]=ContractMark("futures",f.price,f.lot_size,f.expiry)
            targets[l.key]=l.lots
            if hedge and i<len(path)-2:
                iv=implied_volatility(m.price,f.price,l.strike,c.T,c.D,l.side)
                if not iv.volatility or iv.status!="ok":
                    raise ValueError("Unidentified causal delta")
                d=forward_greeks(f.price,l.strike,c.T,iv.volatility,-log(c.D)/c.T,l.side).delta
                delta_units[fid]=delta_units.get(fid,0)+l.lots*lot*d
                futures[fid]=f
        if hedge:
            for fid,d in delta_units.items():
                targets[fid]=-round(d/futures[fid].lot_size)
        sessions.append(PortfolioSession(s.day,s.session,marks))
        if i<len(path)-2:
            decisions.append(PortfolioDecision(s.day,targets))
    return tuple(sessions),tuple(decisions)

def run_package(path, legs, *, mark_proxy, hedge=True, costs=LedgerCosts(),
                funding=Funding(), initial_cash=0., short_margin_fraction=None):
    if not legs:
        return portfolio_episode([PortfolioSession(s.day,s.session,{}) for s in path],
             [PortfolioDecision(s.day,{}) for s in path[:-2]],mark_proxy=mark_proxy,
             costs=costs,funding=funding,initial_cash=initial_cash)
    sessions,decisions=build_episode(path,legs,hedge=hedge,short_margin_fraction=short_margin_fraction)
    return portfolio_episode(sessions,decisions,mark_proxy=mark_proxy,costs=costs,
                             funding=funding,initial_cash=initial_cash)

def fixed_direction(signal, family):
    """Predeclared exploratory rules; not calibrated or validation-optimized."""
    if not isfinite(signal):raise ValueError("Missing origin signal")
    band={"variance":.005,"residual":.001,"skew":0.,"term":0.}[family]
    return 0 if abs(signal)<=band else (1 if signal>0 else -1)
