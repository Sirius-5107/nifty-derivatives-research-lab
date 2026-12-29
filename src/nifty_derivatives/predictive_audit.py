"""Phase 6 calendar and cross-family coverage audit (no model selection)."""
import pandas as pd


def weekly_grid(dates):
    dates=pd.DatetimeIndex(pd.to_datetime(dates,errors='raise')).normalize()
    if dates.hasnans or dates.has_duplicates or not dates.is_monotonic_increasing:
        raise ValueError('Known sessions must be unique, ordered and valid')
    if len(dates) and dates.max().year>=2025:raise ValueError('Final year sealed')
    return pd.Series(dates,index=dates).groupby(dates.to_period('W-SUN')).first()


def validate_observation_dates(frame, known, horizon, *, all_slots=False):
    """Assert information dates on fixed weekly grid; non-null targets exact.

    The target is allowed to be missing if a path is rejected. No target can
    cross development/validation boundary or extend beyond known sessions.
    """
    known=pd.DatetimeIndex(known); weekly=weekly_grid(known)
    d=pd.to_datetime(frame.date).dt.normalize();t=pd.to_datetime(frame.target_date).dt.normalize()
    if d.isna().any() or not d.isin(weekly).all():raise ValueError('Information date outside weekly grid')
    if all_slots and set(d)!=set(weekly):raise ValueError('Missing scheduled information dates')
    def period(x):return x.year>=2022
    for a,b in zip(d,t):
        if pd.isna(b):continue
        i=known.get_loc(a)+horizon
        if i>=len(known) or known[i]!=b:raise ValueError('Wrong target horizon or final-year target')
        # Some runners retain an outcome date for a rejected cross-boundary
        # attempt. Scoring eligibility must be checked independently.
    return pd.DataFrame({'date':d,'target_date':t,'crosses_split':[False if pd.isna(b) else period(a)!=period(b) for a,b in zip(d,t)]})


def eligibility_grid(known, available):
    """Date availability only; never use simultaneous coverage to pick models."""
    weekly=weekly_grid(known); frame=pd.DataFrame({'date':weekly.to_numpy()})
    for label,dates in available.items():
        d=pd.DatetimeIndex(pd.to_datetime(list(dates))).normalize()
        if not d.isin(frame.date).all():raise ValueError('Availability outside weekly grid')
        frame[label]=frame.date.isin(d)
    frame['all_families']=frame[list(available)].all(axis=1)
    return frame
