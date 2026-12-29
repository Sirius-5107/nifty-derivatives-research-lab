"""Private Phase 7 economic feature screen; no trading, source chains, or P&L."""
import sys


def _offline(event, args):
    if event in ('socket.__new__', 'socket.connect', 'socket.connect_ex',
                 'socket.getaddrinfo', 'socket.gethostbyname', 'socket.gethostbyname_ex'):
        raise RuntimeError('Offline predictive research: networking forbidden')


# Install only for executable CLI, before importing numerical dependencies.
if __name__ == '__main__':
    sys.addaudithook(_offline)

import json
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from nifty_derivatives.research_stats import moving_block_mean
from nifty_derivatives.predict_shape import frozen_ar_forecast

DEV_END = 2021
LAST_YEAR = 2024
BLOCKS = (4, 8, 12)
Q = .75


def validate_dates(frame):
    """Refuse any sealed date, even on incomplete outcomes."""
    for c in ('date', 'target_date'):
        d = pd.to_datetime(frame[c], errors='raise')
        if d.dropna().dt.year.gt(LAST_YEAR).any():
            raise ValueError(f'Sealed date in {c}')
        if c == 'date' and d.isna().any():
            raise ValueError('Missing origin date')
    d = pd.to_datetime(frame.date)
    t = pd.to_datetime(frame.target_date)
    cross = (t.notna()) & ((t.dt.year <= DEV_END) != (d.dt.year <= DEV_END))
    outcomes = [c for c in ('skew_target','term_target','realized_variance_annual','quadratic_future','ssvi_future') if c in frame]
    if (cross & frame[outcomes].notna().any(axis=1)).any():
        raise ValueError('Cross-split outcome')


def threshold(x):
    a = np.abs(np.asarray(x, float))
    a = a[np.isfinite(a)]
    return float(np.quantile(a, Q)) if len(a) else None


def _stats(arr):
    a = np.asarray(arr, float)
    x = a[np.isfinite(a)]
    if not len(x):
        return dict(count=0, mean=None, median=None, p10=None, p90=None, positive_fraction=None)
    return dict(count=len(x), mean=float(x.mean()), median=float(np.median(x)),
                p10=float(np.quantile(x,.1)), p90=float(np.quantile(x,.9)),
                positive_fraction=float((x > 0).mean()))


def summary(date, value, active, opportunity, grid):
    """Equal-date estimates. Include zero only for deliberate inactivity;
    missing outcome retains NaN even on an inactive signal.
    """
    frame = pd.DataFrame(dict(date=np.asarray(date), score=np.asarray(value,float),
                              active=np.asarray(active,bool), opportunity=np.asarray(opportunity,bool)))
    valid = frame.opportunity & np.isfinite(frame.score)
    used = valid & frame.active
    conditional = frame.loc[used].groupby('date').score.mean().reindex(grid)
    all_value = frame.loc[valid, ['date','score']].copy()
    all_value.loc[~frame.loc[valid,'active'].to_numpy(),'score'] = 0.
    deployed = all_value.groupby('date').score.mean().reindex(grid)
    r = _stats(conditional)
    return dict(opportunity_rows=int(frame.opportunity.sum()),
                opportunity_dates=int(frame.loc[frame.opportunity,'date'].nunique()),
                signal_rows=int((frame.opportunity & frame.active).sum()),
                signal_dates=int(frame.loc[frame.opportunity & frame.active,'date'].nunique()),
                evaluated_rows=int(used.sum()), evaluated_dates=r['count'],
                evaluated_opportunity_rows=int(valid.sum()),
                evaluated_opportunity_dates=int(frame.loc[valid,'date'].nunique()),
                active_fraction_of_evaluated_rows=float(used.sum()/valid.sum()) if valid.any() else None,
                equal_date=r, equal_row_diagnostic=_stats(frame.loc[used,'score']),
                positive_break_even_adverse_move_proxy=max(0., r['mean']) if r['mean'] is not None else None,
                inactive_as_zero_equal_date=_stats(deployed),
                conditional_blocks={str(b):moving_block_mean(conditional,b) for b in BLOCKS},
                inactive_as_zero_blocks={str(b):moving_block_mean(deployed,b) for b in BLOCKS})


def shape_screen(x, grid):
    result = {}
    dev = x.date.dt.year.le(DEV_END).to_numpy()
    val = ~dev
    for feature in ('skew','term'):
        fit, forecasts = frozen_ar_forecast(x,feature)
        current = x[feature].to_numpy(float)
        actual = (x[feature+'_target'].to_numpy(float)-current)*100
        f = {name:(pred-current)*100 for name,pred in forecasts.items()}
        common = np.isfinite(actual)&np.isfinite(f['ar1'])&np.isfinite(f['dev_mean'])
        # Outcome availability must not determine origin signal eligibility.
        opportunity = np.isfinite(f['ar1'])&np.isfinite(f['dev_mean'])
        q = threshold(f['ar1'][dev])
        strong = np.abs(f['ar1']) >= q if q is not None else np.zeros(len(x),bool)
        date=x.date[val]
        models={}
        for name,pred in f.items():
            value=np.where(common,np.sign(pred)*actual,np.nan)
            models[name] = dict(
                all_directional=summary(date,value[val],(np.abs(pred)>0)[val],opportunity[val],grid),
                ar1_strong_same_subset=summary(date,value[val],(strong & (np.abs(pred)>0))[val],opportunity[val],grid))
        ar1_score=np.sign(f['ar1'])*actual
        bm_score=np.sign(f['dev_mean'])*actual
        incremental=np.where(common,ar1_score-bm_score,np.nan)
        result[feature]=dict(fit=fit, ar1_strong_threshold_iv_points=q, models=models,
            ar1_minus_dev_mean_all=summary(date,incremental[val],np.ones(val.sum(),bool),opportunity[val],grid),
            ar1_minus_dev_mean_strong=summary(date,incremental[val],strong[val],opportunity[val],grid))
    return result


def variance_screen(x, grid):
    dev = x.date.dt.year.le(DEV_END).to_numpy()
    val=~dev
    iv=x.iv_variance_annual.to_numpy(float)
    realized=x.realized_variance_annual.to_numpy(float)
    # IV in decimal; annual variance gap in squared volatility points.
    actual=(iv-realized)*1e4
    names=('gap_forecast','calibrated_ewma','calibrated_iv')
    f={name:(iv-x[name].to_numpy(float))*1e4 for name in names}
    common=np.isfinite(actual)&(iv>0)&(realized>=0)
    opportunity=np.isfinite(iv)&(iv>0)
    for name in names:
        common &= np.isfinite(f[name])
        opportunity &= np.isfinite(f[name])
    date=x.date[val]
    q=threshold(f['gap_forecast'][dev])
    strong=np.abs(f['gap_forecast'])>=q if q is not None else np.zeros(len(x),bool)
    always=np.ones(len(x),bool)
    unconditional=np.where(common,actual,np.nan)
    models={}
    for name,pred in f.items():
        value=np.where(common,np.sign(pred)*actual,np.nan)
        models[name]=dict(
            fraction_forecast_positive_on_available_validation=float((pred[opportunity&val]>0).mean()) if (opportunity&val).any() else None,
            all_directional=summary(date,value[val],(np.abs(pred)>0)[val],opportunity[val],grid),
            gap_strong_same_subset=summary(date,value[val],(strong&(np.abs(pred)>0))[val],opportunity[val],grid),
            gap_minus_unconditional_all=summary(date,(value-unconditional)[val],always[val],opportunity[val],grid),
            gap_minus_unconditional_strong=summary(date,(value-unconditional)[val],strong[val],opportunity[val],grid))
    return dict(strong_threshold_squared_iv_points=q,
        unconditional=summary(date,unconditional[val],always[val],opportunity[val],grid),
        unconditional_on_gap_strong_subset=summary(date,unconditional[val],strong[val],opportunity[val],grid),
        models=models)


def residual_screen(x, grid):
    result={}
    for h in (1,5,10):
        a=x.loc[x.horizon.eq(h)]
        dev=a.date.dt.year.le(DEV_END).to_numpy()
        val=~dev
        result[str(h)]={}
        for model in ('quadratic','ssvi'):
            r=a[model+'_t'].to_numpy(float)*100
            future=a[model+'_future'].to_numpy(float)*100
            date=a.date[val]
            opportunity=np.isfinite(r)
            q=threshold(r[dev])
            strong=np.abs(r)>=q if q is not None else np.zeros(len(r),bool)
            shrink=np.abs(r)-np.abs(future)
            signed=np.sign(r)*(r-future)
            result[str(h)][model]=dict(
                threshold_iv_points=q, training_origin_rows=int((dev&opportunity).sum()),
                absolute_convergence=dict(
                    all=summary(date,shrink[val],(np.abs(r)>0)[val],opportunity[val],grid),
                    strong=summary(date,shrink[val],strong[val],opportunity[val],grid)),
                signed_convergence=dict(
                    all=summary(date,signed[val],(np.abs(r)>0)[val],opportunity[val],grid),
                    strong=summary(date,signed[val],strong[val],opportunity[val],grid)))
    return result


def main():
    inp=ROOT/'outputs/phase6'
    out=ROOT/'outputs/phase7'
    # Only pre-materialized observation tables. No historical trades or market data scan.
    shape=pd.read_parquet(inp/'shape_observations.parquet')
    variance=pd.read_parquet(inp/'variance_observations.parquet')
    residual=pd.read_parquet(inp/'residual_observations.parquet')
    for f in (shape,variance,residual):validate_dates(f)
    for f,k in ((shape,'period'),(variance,'split')):
        if f.date.duplicated().any() or not f[k].eq(np.where(f.date.dt.year.le(DEV_END),'development','validation')).all():
            raise ValueError('Invalid weekly table/split')
    grid=pd.DatetimeIndex(shape.loc[shape.date.dt.year.gt(DEV_END),'date']).sort_values()
    if not variance.loc[variance.date.dt.year.gt(DEV_END),'date'].isin(grid).all() or not residual.loc[residual.date.dt.year.gt(DEV_END),'date'].isin(grid).all():
        raise ValueError('Validation origin missing from weekly grid')
    r=dict(scope='private exploratory economic feature diagnostics; not financial return or P&L',
           date_grid_validation=len(grid),development_end=DEV_END,validation_end=LAST_YEAR,
           strong_rule='absolute predicted move or origin residual >= development-only 75th percentile; pooled origins for residual',
           units=dict(shape='IV points',variance='annual variance in squared IV points',residual='IV points'),
           interpretation=['Equal date weight; median and tails are across date means.',
                           'Feature break-even is mean adverse feature drift eliminating the average proxy, not an executable cost estimate.',
                           'Validation was seen in Phase 6, so these screens are descriptive, not confirmatory; 2025 untouched.',
                           'Variance gap is ATM IV squared minus forward realized variance, not a model-free variance swap or straddle payoff.',
                           'Shape change is interpolated constant-maturity feature, not trade P&L; persistence implies no directional position.',
                           'Residual shrink is absolute convergence; signed convergence may benefit from sign crossing and changing reference fit.',
                           'Origin records can have missing endpoints; all summaries explicitly account for attrition.',
                           'Scores are feature units, not profit; no costs, lot sizes, execution, margin, or hedging.'],
           shape=shape_screen(shape,grid),variance=variance_screen(variance,grid),residual=residual_screen(residual,grid))
    out.mkdir(parents=True,exist_ok=True)
    (out/'feature_economics.json').write_text(json.dumps(r,indent=2,allow_nan=False),encoding='utf-8')
    print('Private feature economics complete')


if __name__=='__main__':
    main()

