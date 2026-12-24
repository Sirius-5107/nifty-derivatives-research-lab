"""Synthetic zero-rate, zero-carry path simulation and a common cash ledger.

Full-truncation Euler for raw CIR variance; nonnegative effective variance in
both drifts and diffusions. Spot uses log Euler with correlated shocks. Bates
jumps are exact compound-Poisson increments conditional on the step's count.
This is a discretization, not an exact transition sampler. All values are per
underlying unit; costs are bps of traded spot notional, and only the hedge leg
is charged. No empirical execution, premium slippage, funding, or margin.
"""
from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True)
class SimulationPaths:
    times: np.ndarray
    spot: np.ndarray                 # [hedge date, path]; includes expiry
    variance: np.ndarray | None      # observable to synthetic oracle only
    jump_counts: np.ndarray          # count per whole path, not per hedge date
    negative_variance_updates: int   # raw CIR updates below 0 (full truncation)

    def __post_init__(self):
        t=np.asarray(self.times,dtype=float); s=np.asarray(self.spot,dtype=float)
        j=np.asarray(self.jump_counts)
        if (t.ndim!=1 or len(t)<2 or not np.isfinite(t).all() or t[0]!=0 or np.any(np.diff(t)<=0)
            or s.ndim!=2 or s.shape[0]!=len(t) or s.shape[1]==0 or not np.isfinite(s).all() or np.any(s<=0)
            or j.shape!=(s.shape[1],) or not np.isfinite(j).all() or np.any(j<0) or np.any(j!=np.floor(j))):
            raise ValueError('Invalid simulation path state')
        if self.variance is not None:
            v=np.asarray(self.variance,dtype=float)
            if v.shape!=s.shape or not np.isfinite(v).all() or np.any(v<0):
                raise ValueError('Invalid effective variance state')
            object.__setattr__(self,'variance',v)
        if not isinstance(self.negative_variance_updates,(int,np.integer)) or self.negative_variance_updates<0:
            raise ValueError('Invalid negative variance update count')
        object.__setattr__(self,'times',t);object.__setattr__(self,'spot',s)
        object.__setattr__(self,'jump_counts',j.astype(np.int64))


def _grid(spot,maturity,steps,paths,seed,hedge_every):
    if (not np.isfinite([spot,maturity]).all() or spot<=0 or maturity<=0
        or not all(isinstance(i,(int,np.integer)) and not isinstance(i,bool) and i>0 for i in (steps,paths,hedge_every))
        or not isinstance(seed,(int,np.integer)) or seed<0 or steps%hedge_every):
        raise ValueError('Positive finite spot/maturity, positive integer steps/paths and hedge_every dividing steps required')
    dt=maturity/steps; times=np.linspace(0.,maturity,steps//hedge_every+1)
    return dt,times,np.random.default_rng(seed)


def simulate_heston(params,spot,maturity,steps,paths,seed=5107,hedge_every=1):
    """Heston or Bates via HestonParams/BatesParams attribute interface.

    `jump_mean` is normal log-jump mean, not mean simple return. `variance`
    reports the effective nonnegative variance; raw Euler CIR state is internal.
    Brownian increments independent of jumps; exact conditional Gaussian sum
    for the jump component. r=q=0 by design. `hedge_every` controls storage,
    not integration resolution; it must divide `steps`.
    """
    dt,times,rng=_grid(spot,maturity,steps,paths,seed,hedge_every)
    h=getattr(params,'heston',params)
    try:
        v0,kappa,theta,xi,rho=(float(getattr(h,n)) for n in ('v0','kappa','theta','xi','rho'))
        intensity=float(getattr(params,'intensity',0.)); mu=float(getattr(params,'jump_mean',0.)); jump_vol=float(getattr(params,'jump_vol',0.))
    except (AttributeError,TypeError,ValueError) as e:
        raise ValueError('Invalid Heston/Bates parameter interface') from e
    if (not np.isfinite([v0,kappa,theta,xi,rho,intensity,mu,jump_vol]).all()
        or min(v0,theta,kappa,xi,intensity,jump_vol)<0 or abs(rho)>1):
        raise ValueError('Invalid Heston/Bates parameters')
    with np.errstate(over='ignore',invalid='ignore'):
        jump_drift=intensity*np.expm1(mu+.5*jump_vol**2) if intensity else 0.
    if not np.isfinite(jump_drift): raise ValueError('Nonfinite jump compensator')
    s=np.full(paths,np.log(spot));v=np.full(paths,v0); jumps=np.zeros(paths,dtype=np.int64)
    stored_s=np.empty((len(times),paths));stored_v=np.empty_like(stored_s)
    stored_s[0]=spot;stored_v[0]=v0;negative=0;orthogonal=np.sqrt(max(0.,1-rho*rho));idx=1
    for step in range(1,steps+1):
        z_v=rng.standard_normal(paths); z_ind=rng.standard_normal(paths)
        z_s=rho*z_v+orthogonal*z_ind; v_eff=np.maximum(v,0.); vol=np.sqrt(v_eff*dt)
        # Both Brownian increments use pre-step effective variance.
        s+=-(.5*v_eff+jump_drift)*dt+vol*z_s
        if intensity:
            n=rng.poisson(intensity*dt,size=paths);jumps+=n
            s+=mu*n+jump_vol*np.sqrt(n)*rng.standard_normal(paths)
        v+=kappa*(theta-v_eff)*dt+xi*vol*z_v
        negative+=int(np.count_nonzero(v<0))
        if step%hedge_every==0:
            with np.errstate(over='ignore',under='ignore',invalid='ignore'):
                stored_s[idx]=np.exp(s)
            stored_v[idx]=np.maximum(v,0.);idx+=1
    # SimulationPaths rejects overflow or otherwise nonfinite output rather than
    # silently masking paths. A finite-grid martingale check is reported by mc_call.
    return SimulationPaths(times,stored_s,stored_v,jumps,negative)


def simulate_local_vol(local_variance,spot,maturity,steps,paths,seed=5107,hedge_every=1):
    """Zero-carry log Euler, `local_variance(k,t)` returning annual variance.

    Use pre-step log spot/spot0 and midpoint time (avoids t=0). No volatility
    clipping or invalid-path deletion; nonfinite or negative values fail.
    No latent variance state is returned for a deterministic LV surface.
    """
    dt,times,rng=_grid(spot,maturity,steps,paths,seed,hedge_every)
    log_relative=np.zeros(paths);stored=np.empty((len(times),paths));stored[0]=spot;idx=1
    for step in range(1,steps+1):
        raw=np.asarray(local_variance(log_relative,(step-.5)*dt),dtype=float)
        try: v=np.broadcast_to(raw,(paths,))
        except ValueError as e: raise ValueError('Local variance shape must match paths') from e
        if not np.isfinite(v).all() or np.any(v<0): raise ValueError('Invalid local variance')
        log_relative+=-.5*v*dt+np.sqrt(v*dt)*rng.standard_normal(paths)
        if not np.isfinite(log_relative).all(): raise ValueError('Local-vol log path overflow')
        if step%hedge_every==0:
            with np.errstate(over='ignore',under='ignore',invalid='ignore'):
                stored[idx]=spot*np.exp(log_relative)
            idx+=1
    return SimulationPaths(times,stored,None,np.zeros(paths,dtype=np.int64),0)


@dataclass(frozen=True)
class MCResult:
    price: float
    se: float
    terminal_mean: float
    terminal_se: float
    martingale_error: float
    martingale_z: float | None
    mean_jump_count: float
    paths: int


def mc_call(paths,strike):
    """Undiscounted European call MC and terminal martingale diagnostic.

    Standard errors quantify sampling uncertainty, not discretization bias.
    Martingale z treats starting spot as deterministic or subtracts each path's
    initial value if varied. The simulated paths are independent (no antithetics).
    """
    if not np.isfinite(strike) or strike<=0: raise ValueError('Invalid strike')
    n=paths.spot.shape[1]
    if n<2: raise ValueError('MC standard error requires at least two paths')
    terminal=paths.spot[-1];payoff=np.maximum(terminal-strike,0.);changes=terminal-paths.spot[0]
    se=lambda a:float(np.std(a,ddof=1)/np.sqrt(n))
    err=float(changes.mean());err_se=se(changes)
    return MCResult(float(payoff.mean()),se(payoff),float(terminal.mean()),se(terminal),err,
                    err/err_se if err_se>0 else None,float(paths.jump_counts.mean()),n)


@dataclass(frozen=True)
class HedgeResult:
    pnl: np.ndarray
    costs: np.ndarray
    turnover: np.ndarray
    gross_pnl: np.ndarray
    summary: dict


def hedge_short_call(paths,strike,initial_premium,deltas,cost_bps=0.):
    """Short one call, trade spot hedge at given dates, zero interest and carry.

    `deltas[i]` is the hedge held just after trade at times[i], including t=0
    but excluding expiry. Same initial premium and paths can be reused across
    models. Include opening/rebalancing/liquidation costs, settle payoff at
    expiry. No position sizing/retuning. Causality of supplied deltas is a
    caller obligation. P&L can be negative; no result clipping.
    """
    s=paths.spot; n=s.shape[1]; d=np.asarray(deltas,dtype=float)
    if (not np.isfinite([strike,initial_premium,cost_bps]).all() or strike<=0 or initial_premium<0 or cost_bps<0
        or d.shape!=(s.shape[0]-1,n) or not np.isfinite(d).all()):
        raise ValueError('Invalid short-call ledger input; one finite delta per nonterminal date/path required')
    rate=cost_bps*1e-4
    # Explicit cash account: opening trade, changes in hedge shares, final
    # liquidation (no new delta at expiry), and short call payoff.
    turnover=np.abs(d[0])*s[0];cash=initial_premium-d[0]*s[0]-rate*turnover
    for i in range(1,len(d)):
        change=d[i]-d[i-1]; traded=np.abs(change)*s[i];turnover+=traded;cash-=change*s[i]+rate*traded
    traded=np.abs(d[-1])*s[-1];turnover+=traded;payoff=np.maximum(s[-1]-strike,0.)
    pnl=cash+d[-1]*s[-1]-rate*traded-payoff;costs=rate*turnover;gross=pnl+costs
    # Independent telescoping identity verifies self-financing arithmetic.
    direct=initial_premium-payoff+np.sum(d*np.diff(s,axis=0),axis=0)-costs
    scale=np.maximum(1.,abs(initial_premium)+turnover+payoff)
    if not np.isfinite([pnl,costs,turnover,direct]).all() or not np.all(abs(pnl-direct)<1e-10*scale):
        raise ValueError('Nonfinite or inconsistent hedge ledger')
    worst=np.sort(pnl)[:max(1,int(np.ceil(.05*n)))]
    summary={'paths':n,'mean_pnl':float(pnl.mean()),'std_pnl':float(np.std(pnl,ddof=1)) if n>1 else 0.,
             'rmse':float(np.sqrt(np.mean(pnl**2))),'p05':float(np.quantile(pnl,.05)),
             'expected_shortfall_05':float(worst.mean()),'mean_cost':float(costs.mean()),'mean_turnover':float(turnover.mean()),
             'gross_mean_pnl':float(gross.mean()),'gross_rmse':float(np.sqrt(np.mean(gross**2))),
             'self_financing_max_abs_error':float(np.max(abs(pnl-direct))),
             'cost_bps':float(cost_bps),'initial_premium':float(initial_premium)}
    return HedgeResult(pnl,costs,turnover,gross,summary)
