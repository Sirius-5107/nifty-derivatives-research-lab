"""Phase 8 additional private feature hypotheses, not a trading study.

E10's true signed downside and density targets cannot be reconstructed from
Phase 6. Test high realized variance as an explicitly different target.
Test next-week ATM IV and lagged residual feature convergence as diagnostics.
This CLI reads only three existing Phase 6 derived tables, never source chains.
"""
import sys

def offline(event, args):
    if (event.startswith("socket.") and event != "socket.gethostname") or event in ("subprocess.Popen", "os.system"):
        raise RuntimeError("Offline diagnostics: network and external process creation forbidden")

if __name__ == "__main__":
    sys.addaudithook(offline)

from pathlib import Path
import json
import numpy as np
import pandas as pd
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
# This utility has no package-relative imports. Load directly to avoid loading
# unrelated pricing/scipy dependencies which query Windows platform via subprocess.
import importlib.util
_spec = importlib.util.spec_from_file_location("phase8_research_stats",
    ROOT/"src"/"nifty_derivatives"/"research_stats.py")
_stats = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_stats)
moving_block_mean = _stats.moving_block_mean

BLOCKS = (4, 8, 12)
DEV_END = 2021
VAL_END = 2024

def guard(frame, outcome_cols):
    """Validate input dates before any fit. Cross-split missing endpoints allowed."""
    a = pd.to_datetime(frame['date'])
    t = pd.to_datetime(frame['target_date'])
    if a.isna().any() or a.dt.year.gt(VAL_END).any() or t.dt.year.gt(VAL_END).any():
        raise ValueError('Invalid or sealed date')
    has_outcome = frame[outcome_cols].notna().any(axis=1)
    invalid = t.isna() | t.le(a) | (a.dt.year.le(DEV_END) != t.dt.year.le(DEV_END))
    if (invalid & has_outcome).any():
        raise ValueError('Target boundary or chronology violation')

def zscore(X, train):
    mu = X[train].mean(0)
    sigma = X[train].std(0)
    sigma = np.where(sigma > 1e-12, sigma, 1.)
    return (X - mu) / sigma

def expit(h):
    with np.errstate(invalid="ignore"):
        return np.exp(-np.logaddexp(0.,-h))

def logistic(X, y, train):
    """Fixed 0.01 mean-loss L2 penalty (intercept excluded)."""
    Z = zscore(X, train)
    A = np.column_stack([np.ones(len(X)), Z])
    At, yt = A[train], y[train]
    def loss(beta):
        h = At @ beta
        return (np.logaddexp(0., h) - yt*h).mean() + .005*(beta[1:]**2).sum()
    def jac(beta):
        grad = At.T @ (expit(At @ beta) - yt) / len(yt)
        grad[1:] += .01*beta[1:]
        return grad
    # Deterministic damped Newton, convex penalized loss.
    b = np.zeros(A.shape[1])
    reg = np.eye(A.shape[1])*.01
    reg[0,0] = 0.
    for _ in range(100):
        g = jac(b)
        if np.linalg.norm(g)<1e-8:break
        p = expit(At @ b)
        H = (At.T * (p*(1-p))) @ At / len(yt) + reg
        step = np.linalg.solve(H,g)
        scale = 1.
        while scale>1e-10 and loss(b-scale*step)>loss(b)-1e-4*scale*(g@step):
            scale *= .5
        b -= scale*step
    if np.linalg.norm(jac(b)) > 1e-6:
        raise RuntimeError('Logistic optimization failed')
    return np.clip(expit(A @ b), 1e-7, 1-1e-7)
def ridge(X, y, train):
    Z = zscore(X, train)
    A = np.column_stack([np.ones(len(X)), Z])
    At, yt = A[train], y[train]
    P = np.eye(A.shape[1]) * len(yt)*.01
    P[0,0] = 0.
    return A @ np.linalg.solve(At.T@At+P, At.T@yt)

def intervals(values):
    return {str(b):moving_block_mean(values,b) for b in BLOCKS}

def scored(date, y, predictions, benchmark, grid, *, binary):
    """Every model scored on full common outcomes; block inference on weekly grid."""
    y = np.asarray(y, float)
    p = {k:np.asarray(v,float) for k,v in predictions.items()}
    mask = np.isfinite(y)
    for v in p.values():mask &= np.isfinite(v)
    result = {'validation_slots':len(grid),'paired_dates':int(mask.sum()),'models':{}}
    if not mask.any():return result
    # Brier/log loss or squared/absolute error. No directional proxy masquerades as pnl.
    def losses(v):
        if binary:
            v = np.clip(v, 1e-7, 1-1e-7)
            return {'brier':(v-y)**2,'log_loss':-y*np.log(v)-(1-y)*np.log1p(-v)}
        return {'squared_error':(v-y)**2,'absolute_error':np.abs(v-y)}
    base = losses(p[benchmark])
    for label,v in p.items():
        l = losses(v); out={}
        for k,w in l.items():
            valid_diff = pd.Series(np.where(mask,w-base[k],np.nan), index=date).reindex(grid)
            out[k] = float(w[mask].mean())
            out[k+'_minus_'+benchmark] = intervals(valid_diff)
        if binary:
            out['average_probability'] = float(v[mask].mean())
            out['observed_event_rate'] = float(y[mask].mean())
        else:
            out['rmse'] = float(np.sqrt(out['squared_error']))
        result['models'][label] = out
    return result

def join_shape_variance(shape, variance):
    guard(shape,['atm30_target','skew_target','term_target'])
    guard(variance,['realized_variance_annual'])
    if shape.date.duplicated().any() or variance.date.duplicated().any():
        raise ValueError('Duplicate weekly origin')
    if set(shape.date) != set(variance.date):
        raise ValueError('Weekly grid mismatch')
    f = shape[['date','atm30','skew','term','atm30_target']].merge(
        variance[['date','realized_variance_annual','ewma_variance_annual']],on='date',validate='one_to_one')
    return f.sort_values('date').reset_index(drop=True)

def event_screen(f, grid):
    # High variance is not signed downside or physical tail probability.
    x = f[['atm30','ewma_variance_annual','skew','term']].to_numpy(float)
    with np.errstate(invalid='ignore',divide='ignore'):
        x[:,0] = np.log(x[:,0]); x[:,1] = np.log(x[:,1])
    y = f.realized_variance_annual.to_numpy(float)
    complete = np.isfinite(x).all(axis=1)&np.isfinite(y)&(y>=0)
    train = complete&f.date.dt.year.le(DEV_END).to_numpy()
    val = complete&f.date.dt.year.gt(DEV_END).to_numpy()
    if train.sum()<30:raise ValueError('Insufficient common development sample')
    q = np.quantile(y[train], .75)
    b = (y > q).astype(float)
    preds = {
        'development_frequency':np.repeat(b[train].mean(),len(f)),
        'atm_only':logistic(x[:,:1],b,train),
        'atm_ewma':logistic(x[:,:2],b,train),
        'atm_ewma_plus_shape':logistic(x,b,train)}
    out=scored(f.date[val],b[val],{k:v[val] for k,v in preds.items()},'atm_ewma',grid,binary=True)
    out.update(development_dates=int(train.sum()),threshold_annual_variance=float(q),
               threshold_annualized_volatility=float(np.sqrt(q)),
               interpretation='Higher Brier/log losses are worse. Event is realized volatility above dev Q75, not signed downside.')
    return out

def atm_screen(f, grid):
    # ATM feature movement in IV points. Ridge conditional on origin-only feature vector.
    x = f[['atm30','skew','term']].to_numpy(float)*100
    y = (f.atm30_target-f.atm30).to_numpy(float)*100
    complete=np.isfinite(x).all(axis=1)&np.isfinite(y)
    train=complete&f.date.dt.year.le(DEV_END).to_numpy()
    val=complete&f.date.dt.year.gt(DEV_END).to_numpy()
    if train.sum()<30:raise ValueError('Insufficient common development sample')
    preds={'persistence':np.zeros(len(f)),
           'atm_mean_reversion':ridge(x[:,:1],y,train),
           'atm_plus_shape':ridge(x,y,train)}
    out=scored(f.date[val],y[val],{k:v[val] for k,v in preds.items()},
               'atm_mean_reversion',grid,binary=False)
    out.update(development_dates=int(train.sum()),
               interpretation='ATM IV change in IV points at t+5; feature target starts at t, no t+1 entry mark available.')
    return out

KEY=['date','expiry','strike','kind']
def delayed_rows(residual, h, model):
    """Exact origin key intersection t+1 and t+h; origin rank fixed before t+1.
    Outer merge preserves origins with a missing endpoint. Same residual value
    at origin must agree across horizons; mismatched origin is rejected.
    """
    if h not in (5,10) or model not in ('quadratic','ssvi'):raise ValueError('Unsupported horizon/model')
    guard(residual,[model+'_future'])
    cols=KEY+['target_date',model+'_t',model+'_future']
    a=residual.loc[residual.horizon.eq(1),cols]
    b=residual.loc[residual.horizon.eq(h),cols]
    f=a.merge(b,on=KEY,suffixes=('_1','_h'),how='outer',validate='one_to_one')
    o1=f[model+'_t_1']; oh=f[model+'_t_h']; both=o1.notna()&oh.notna()
    if not np.allclose(o1[both],oh[both],atol=1e-12,rtol=1e-10):
        raise ValueError('Different origin residuals across horizons')
    t1=pd.to_datetime(f.target_date_1); th=pd.to_datetime(f.target_date_h)
    m=t1.notna()&th.notna()
    if (t1[m]>=th[m]).any():raise ValueError('Invalid delayed endpoint')
    return pd.DataFrame({'date':f.date,'origin':o1.combine_first(oh)*100,
                         'entry':f[model+'_future_1']*100,'exit':f[model+'_future_h']*100})

def describe_daily(f, values, active, grid):
    eligible=f.origin.notna()
    valid=eligible&np.isfinite(values)&active
    daily=pd.DataFrame({'date':f.date[valid],'value':values[valid]}).groupby('date').value.mean().reindex(grid)
    a=daily.dropna()
    return {'opportunities':int((eligible&active).sum()),'paired_contracts':int(valid.sum()),
            'paired_dates':len(a),'mean':float(a.mean()) if len(a) else None,
            'positive_date_fraction':float((a>0).mean()) if len(a) else None,'intervals':intervals(daily)}

def delayed_screen(residual, grid):
    out={}
    # q75 estimated on t+1-origin development table only, independent of future availability.
    for model in ('quadratic','ssvi'):
        origin=residual.loc[residual.horizon.eq(1)&residual.date.dt.year.le(DEV_END),model+'_t'].dropna()
        q=float(np.quantile(np.abs(origin)*100,.75)); out[model]={'origin_threshold_iv_points':q}
        for h in (5,10):
            f=delayed_rows(residual,h,model)
            f=f.loc[f.date.dt.year.gt(DEV_END)].reset_index(drop=True)
            all_=np.ones(len(f),bool); strong=f.origin.abs().ge(q).to_numpy()
            entry=f.entry.to_numpy(float); exit_=f.exit.to_numpy(float); start=f.origin.to_numpy(float)
            # Require both endpoints on identical support even for naive origin metrics.
            ok=np.isfinite(start)&np.isfinite(entry)&np.isfinite(exit_)
            origin_signed=np.where(ok,np.sign(start)*(start-exit_),np.nan)
            delayed_signed=np.where(ok,np.sign(start)*(entry-exit_),np.nan)
            absolute=np.where(ok,np.abs(entry)-np.abs(exit_),np.nan)
            lost=np.where(ok,origin_signed-delayed_signed,np.nan)
            out[model][str(h)]={key:{
                'origin_signed':describe_daily(f,origin_signed,active,grid),
                'delayed_signed':describe_daily(f,delayed_signed,active,grid),
                'delayed_absolute_shrink':describe_daily(f,absolute,active,grid),
                'lost_first_session':describe_daily(f,lost,active,grid)}
                for key,active in [('all',all_),('strong',strong)]}
    return out

def main():
    inp=ROOT/'outputs/phase6'; out=ROOT/'outputs/phase8'
    shape=pd.read_parquet(inp/'shape_observations.parquet')
    variance=pd.read_parquet(inp/'variance_observations.parquet')
    residual=pd.read_parquet(inp/'residual_observations.parquet')
    f=join_shape_variance(shape,variance)
    grid=pd.DatetimeIndex(f.loc[f.date.dt.year.gt(DEV_END),'date'])
    if not residual.loc[residual.date.dt.year.gt(DEV_END),'date'].isin(grid).all():
        raise ValueError('Residual origin outside weekly grid')
    report={'scope':'private exploratory cached-feature diagnostics only; no trading P&L',
            'true_e10':'Blocked: no signed physical returns, downside event labels, or risk-neutral density observations in cached Phase 6 tables. High variance is distinct from downside.',
            'limits':['Prior validation seen; not confirmatory; sealed 2025 not opened.',
                      'Training standardization, penalties fixed, common support, 4/8/12-week paired block intervals.',
                      'Delay test uses exact same cached contract and t+1/t+5/t+10 feature marks, not option prices or fills.',
                      'Missing paired marks can select a nonrepresentative subset; no forward fill or path replacement.',
                      'Residual surface reference changes at each endpoint; convergence is not monetizable P&L.'],
            'high_realized_variance_probability':event_screen(f,grid),
            'atm_iv_change':atm_screen(f,grid),
            'delayed_cross_strike':delayed_screen(residual,grid)}
    out.mkdir(exist_ok=True,parents=True)
    (out/'extra_features.json').write_text(json.dumps(report,allow_nan=False,indent=2),encoding='utf-8')
    print('Private cached-feature screens complete; report stored locally only.')
if __name__=='__main__':main()
