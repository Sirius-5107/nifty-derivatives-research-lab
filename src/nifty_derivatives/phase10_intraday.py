"""Exploratory fixed-rule tournament: verified public research F1/spot bars.

Not executable prices; F1 is a continuous nearby label, not exact contract ID.
No overnight futures holding, no inferred historical fees, no 2025.
"""
import hashlib
import io
import zipfile
from pathlib import Path
import numpy as np
import pandas as pd

SOURCE_MD5 = "240aecc77a7275ec2f05a092b976bf91"
YEARS = (2017, 2018, 2019, 2020)
COLS = ["symbol","date","time","open","high","low","close","volume","extra"]
TIMES = ("09:30","10:00","11:00","13:00","14:30")
COSTS = (0,2,5,10,20)  # round-trip bps of entry notional; not verified actual fees
FULL_TIME = pd.date_range("2000-01-01 09:16","2000-01-01 15:30",freq="min").strftime("%H:%M").tolist()
END = "15:25"

def read_archive(path):
    raw = Path(path).read_bytes()
    if hashlib.md5(raw).hexdigest() != SOURCE_MD5:
        raise ValueError("Archive checksum mismatch")
    frames = []
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for year in YEARS:
            with zipfile.ZipFile(io.BytesIO(z.read(f"Nifty spot and futures data/{year}.zip"))) as zz:
                for symbol in ("NIFTY","NIFTY_F1"):
                    f=pd.read_csv(zz.open(f"{year}/{symbol}.csv"),header=None,names=COLS)
                    if not f.symbol.eq(symbol).all():raise ValueError("Unexpected symbol")
                    f.date=pd.to_datetime(f.date,format="%Y/%m/%d",errors="raise")
                    if not f.date.dt.year.eq(year).all():raise ValueError("Unexpected year")
                    f=f[f.time.isin(FULL_TIME)].copy()
                    for c in ("open","high","low","close","volume"):f[c]=pd.to_numeric(f[c],errors="raise")
                    valid=np.isfinite(f[["open","high","low","close","volume"]]).all(axis=1)&f[["open","high","low","close"]].gt(0).all(axis=1)&f.high.ge(f[["open","close","low"]].max(axis=1))&f.low.le(f[["open","close","high"]].min(axis=1))&f.volume.ge(0)
                    f["valid"]=valid
                    frames.append(f)
    return pd.concat(frames,ignore_index=True)

def build_origins(frame):
    """No future features; outcome 2 bars after origin open to 15:25 open.
    Entire-minute coverage and duplicate checks are outcome eligibility only.
    Prior spot close required for gap; no cross-day futures returns.
    """
    dates=sorted(frame.date.unique())
    groups={(d,s):g for (d,s),g in frame.groupby(["date","symbol"])}
    rows=[];audit=[]
    prev_close=np.nan
    for d in dates:
        d=pd.Timestamp(d)
        s=groups.get((d,"NIFTY")); f=groups.get((d,"NIFTY_F1"))
        # Exclude late-month and first two dates to reduce F1 roll ambiguity,
        # not certify exact expiry. Retain observed session denominator.
        roll_safe=3<=d.day<=d.days_in_month-7
        good={}
        for label,g in (("spot",s),("futures",f)):
            if g is None or g.time.duplicated().any():
                good[label]=None
            else:good[label]=g.set_index("time").reindex(FULL_TIME)
        spot,fut=good["spot"],good["futures"]
        audit.append({"date":str(d.date()),"roll_safe":roll_safe,
                      "spot_rows":0 if s is None else len(s),"futures_rows":0 if f is None else len(f),
                      "complete_spot":bool(spot is not None and spot.valid.eq(True).all()),
                      "complete_futures":bool(fut is not None and fut.valid.eq(True).all())})
        for t in TIMES:
            r={"date":d,"time":t,"eligible":False,"outcome":np.nan}
            if roll_safe and spot is not None and fut is not None:
                i=FULL_TIME.index(t); h=FULL_TIME.index(END); entry=i+2
                # Complete prefix only; never require future quality to generate features.
                a=spot.iloc[:i+1]; b=fut.iloc[:i+1]
                if a.valid.eq(True).all() and b.valid.eq(True).all():
                    so,sc=float(a.open.iloc[0]),float(a.close.iloc[-1])
                    fo,fc=float(b.open.iloc[0]),float(b.close.iloc[-1])
                    gap=np.log(so/prev_close) if np.isfinite(prev_close) else np.nan
                    sr=np.log(sc/so);fr=np.log(fc/fo)
                    lag5=np.log(fc/b.close.iloc[-6])
                    lag15=np.log(fc/b.close.iloc[-16]) if len(b)>=16 else np.nan
                    basis=np.log(fc/sc)-np.log(fo/so)
                    hi,lo=b.high.max(),b.low.min()
                    range_loc=(2*fc-hi-lo)/(hi-lo) if hi>lo else 0.
                    vr=float(b.volume.sum())
                    vwap=np.dot(b.close,b.volume)/vr if vr>0 else np.nan
                    vol=float(np.sqrt(np.square(np.diff(np.log(b.close))).sum()))
                    rng=np.log(hi/lo)
                    # Compare last five-minute average volume to earlier bars.
                    vrel=b.volume.iloc[-5:].mean()/b.volume.iloc[:-5].mean() if b.volume.iloc[:-5].mean()>0 else np.nan
                    r.update(eligible=True,gap=gap,spot_return=sr,future_return=fr,lag5=lag5,lag15=lag15,
                             basis_change=basis,range_loc=range_loc,vwap_gap=np.log(fc/vwap) if vwap>0 else np.nan,
                             realized_vol=vol,range=rng,volume_relative=vrel,weekday=d.weekday(),day=d.day,
                             round_level=np.sin(2*np.pi*fc/100),opening_spot=so)
                    path=fut.iloc[entry:h+1]
                    if path.valid.eq(True).all() and path.volume.iloc[0]>0 and path.volume.iloc[-1]>0:
                        r["outcome"]=1e4*(path.open.iloc[-1]/path.open.iloc[0]-1)
            rows.append(r)
        prev_close=float(spot.close.loc["15:30"]) if spot is not None and spot.valid.loc["15:30"]==True else np.nan
    return pd.DataFrame(rows),audit

def sign(x):
    return np.sign(x.to_numpy(float) if isinstance(x,pd.Series) else x)

def gate(direction,condition,known):
    return np.where(known,np.where(condition,direction,0.),np.nan)

def rules(x,dev):
    """Fixed rules only. Distribution thresholds fitted solely on development prefixes."""
    out={}
    def add(n,d):out[n]=np.asarray(d,float)
    def pair(n,x_):
        add(n+"_follow",sign(x_));add(n+"_fade",-sign(x_))
    for k in ("spot_return","future_return","gap","lag5","lag15","basis_change","range_loc","vwap_gap","round_level"):
        pair(k,x[k])
    sr=x.spot_return.to_numpy(); fr=x.future_return.to_numpy(); gap=x.gap.to_numpy()
    agree=sign(sr)==sign(gap)
    add("gap_confirmed",gate(sign(sr),agree,np.isfinite(sr+gap)))
    add("gap_disagreement_fade",gate(-sign(sr),~agree,np.isfinite(sr+gap)))
    add("gap_fills_toward_prior_close",sign(-gap-sr))
    add("spot_leads_futures",sign(sr-fr))
    add("futures_leads_spot",sign(fr-sr))
    for k in ("realized_vol","range","volume_relative"):
        a=x[k].to_numpy(float); observed=a[dev&np.isfinite(a)]
        if len(observed)<30:raise ValueError("Too few development origin features")
        qlo,qhi=np.quantile(observed,[.25,.75])
        for side,mask in (("high",a>=qhi),("low",a<=qlo)):
            add(f"{k}_{side}_momentum",gate(sign(fr),mask,np.isfinite(a+fr)))
            add(f"{k}_{side}_reversal",gate(-sign(fr),mask,np.isfinite(a+fr)))
    for k in ("gap","future_return","basis_change"):
        a=x[k].to_numpy(float); q=np.quantile(np.abs(a[dev&np.isfinite(a)]),.75)
        add(k+"_extreme_follow",gate(sign(a),np.abs(a)>=q,np.isfinite(a)))
        add(k+"_extreme_fade",gate(-sign(a),np.abs(a)>=q,np.isfinite(a)))
    add("monday_long_other_short",np.where(x.weekday==0,1,-1))
    add("friday_long_other_short",np.where(x.weekday==4,1,-1))
    add("odd_calendar_day_placebo",np.where(x.day%2,1,-1))
    add("alternating_week_placebo",np.where(x.date.dt.isocalendar().week.to_numpy(dtype=int)%2,1,-1))
    add("static_long",np.ones(len(x)));add("static_short",-np.ones(len(x)));add("cash",np.zeros(len(x)))
    # Explicit signal opportunity; missing data never becomes a cash trade.
    return {k:np.where(x.eligible,d,np.nan) for k,d in out.items()}

def max_bootstrap(diffs,block=5,reps=1500,seed=929):
    """Simultaneous one-sided centered block max statistic over nonconstant columns.
    Calendar rows include missing observations and deliberate cash. Descriptive only.
    """
    d=np.asarray(diffs,float)
    n,p=d.shape
    count=np.isfinite(d).sum(axis=0)
    good=count>=30
    if not good.any():return np.full(p,np.nan)
    a=d[:,good]; means=np.nansum(a,axis=0)/count[good]
    rng=np.random.default_rng(seed+block)
    starts=rng.integers(0,n,size=(reps,(n+block-1)//block))
    ids=((starts[:,:,None]+np.arange(block))%n).reshape(reps,-1)[:,:n]
    # Each row is a set of bootstrap resampling multiplicities. Matrix
    # products preserve missingness and the shared draws across comparisons.
    weights=np.vstack([np.bincount(i,minlength=n) for i in ids]).astype(float)
    finite=np.isfinite(a)
    denominators=weights @ finite.astype(float)
    numerators=weights @ np.where(finite,a,0.)
    bm=np.divide(numerators,denominators,out=np.full_like(numerators,np.nan),where=denominators>0)
    se=np.nanstd(bm,axis=0,ddof=1); nonzero=se>1e-12
    z=np.full(p,np.nan)
    if nonzero.any():
        null=(bm[:,nonzero]-means[nonzero])/se[nonzero]
        maxstat=np.nanmax(null,axis=1)
        critical=np.nanquantile(maxstat,.95)
        tmp=np.full(len(means),np.nan); tmp[nonzero]=means[nonzero]-critical*se[nonzero]
        z[good]=tmp
    return z

def stats(a):
    v=np.asarray(a,float);v=v[np.isfinite(v)]
    if not len(v):return {"n":0}
    return {"n":len(v),"mean":float(v.mean()),"win_fraction":float((v>0).mean()),"worst":float(v.min()),
            "tail5_mean":float(np.sort(v)[:max(1,int(np.ceil(.05*len(v))))].mean())}

def tournament(frame):
    dates=pd.DatetimeIndex(sorted(frame.date.unique()))
    grid=dates[dates.year>=2019]
    rows=[];diffs=[];loc=[]
    for t,g in frame.groupby("time"):
        g=g.sort_values("date").reset_index(drop=True); dev=g.date.dt.year<=2018;val=~dev
        y=g.outcome.to_numpy(float)
        r=rules(g,dev.to_numpy())
        for name,d in r.items():
            valid=np.isfinite(d+y)&val
            if not valid.any():continue
            active=np.abs(d[valid]);gross=d[valid]*y[valid]
            entry={"time":t,"rule":name,"scheduled_validation_sessions":int(val.sum()),"signal_available":int((np.isfinite(d)&val).sum()),
                   "paired":int(valid.sum()),"active":int(active.sum()),"gross":stats(gross),
                   "break_even_roundtrip_bps":float(gross.sum()/active.sum()) if active.sum() else None,
                   "net":{str(c):stats(gross-c*active) for c in COSTS},
                   "year_5bp":{str(year):stats((gross-5*active)[g.date[valid].dt.year.to_numpy()==year]) for year in (2019,2020)}}
            # Comparisons on same eligible origins. Costs on each baseline exposure.
            score=d*y-5*np.abs(d)
            for base,bd in (("cash",np.zeros(len(g))),("static_long",np.ones(len(g))),("static_short",-np.ones(len(g)))):
                delta=score-(bd*y-5*np.abs(bd));delta[~valid]=np.nan
                ser=pd.Series(delta,index=g.date).reindex(grid)
                if name not in ("cash","static_long","static_short"):
                    loc.append((len(rows),base));diffs.append(ser.to_numpy(float))
                entry["delta_"+base]=stats(delta[valid])
            rows.append(entry)
    if diffs:
        matrix=np.column_stack(diffs)
        for block in (5,10,20):
            lower=max_bootstrap(matrix,block=block)
            for (i,base),value in zip(loc,lower):
                rows[i].setdefault("simultaneous_lower_5bp",{}).setdefault(str(block),{})[base]=float(value) if np.isfinite(value) else None
    return rows
