"""Measure option/rate/futures/spot coverage without using pricing outcomes.

Run after the three source audits. A same-day futures match is not a fill or
proof of synchronization, and an exact-expiry future is not required for a
separately validated parity-inferred forward. No price prediction is produced.
"""
from pathlib import Path
import json

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OPTION_DIR = ROOT / "data/processed/options"
FUTURES = ROOT / "data/processed/futures/nifty_futures_daily.parquet"
RATES = ROOT / "data/processed/rates/tbill_daily.csv"
SPOT = ROOT / "data/raw/phase0/yahoo_nsei_2014_2025.parquet"
FIRST_HEDGE = pd.Timestamp("2020-04-13")


def dates(series):
    return pd.to_datetime(series, errors="raise").dt.normalize()


def option_chains():
    pieces = []
    for p in sorted(OPTION_DIR.glob("NIFTY_options_*.parquet")):
        df = pd.read_parquet(p, columns=["date", "expiry", "strike", "option_type", "preliminary_eligible"])
        df = df.loc[df.preliminary_eligible]
        keys = ["date", "expiry"]
        counts = df.groupby(keys).size().rename("option_rows")
        pairs = df.groupby(keys + ["strike"]).option_type.nunique().eq(2).groupby(level=[0, 1]).sum().rename("paired_strikes")
        pieces.append(pd.concat([counts, pairs], axis=1).reset_index())
    if not pieces:
        raise FileNotFoundError(OPTION_DIR)
    chain = pd.concat(pieces, ignore_index=True)
    chain["date"] = dates(chain.date)
    chain["expiry"] = dates(chain.expiry)
    if chain.duplicated(["date", "expiry"]).any():
        raise ValueError("Duplicate candidate date-expiry chain")
    chain["dte"] = (chain.expiry-chain.date).dt.days
    chain["year"] = chain.date.dt.year
    return chain


def add_rates(chain):
    if not RATES.exists():
        chain["rate_proxy_available"] = False
        return "rate file unavailable"
    rate = pd.read_csv(RATES)
    rate["date"] = dates(rate.date)
    rate["available_date"] = pd.to_datetime(rate.available_date, errors="coerce").dt.normalize()
    rate["tenor_days"] = pd.to_numeric(rate.tenor_days, errors="raise")
    rate["zero_rate_cc"] = pd.to_numeric(rate.zero_rate_cc, errors="coerce")
    if rate.duplicated(["date", "tenor_days"]).any():
        raise ValueError("Duplicate rate date/tenor")
    good = rate.zero_rate_cc.notna() & np.isfinite(rate.zero_rate_cc)
    if (good & (rate.available_date.isna() | rate.available_date.gt(rate.date))).any():
        raise ValueError("Dated rate panel has an undated or future availability observation")
    good &= rate.available_date.le(rate.date) & pd.to_numeric(rate.age_days, errors="coerce").le(28)
    valid = rate.assign(valid=good).pivot(index="date", columns="tenor_days", values="valid")
    def present(tenor):
        if tenor not in valid.columns:
            return pd.Series(False, index=chain.index)
        return chain.date.map(valid[tenor]).eq(True)
    a, b, c = present(91), present(182), present(364)
    # Proxy: flat zero rate below 91d, log-discount interpolation between
    # observed tenors; no >364d extrapolation. Coverage only, no curve fit.
    d = chain.dte
    chain["rate_proxy_available"] = ((d.gt(0) & d.le(91) & a)
                                     | (d.gt(91) & d.lt(182) & a & b)
                                     | (d.eq(182) & b)
                                     | (d.gt(182) & d.lt(364) & b & c)
                                     | (d.eq(364) & c))
    return "lagged auction-yield proxy; bounded to 364 days"


def add_futures(chain):
    if not FUTURES.exists():
        chain["any_live_future"] = False
        chain["exact_expiry_future"] = False
        return {"status": "futures file unavailable"}
    fut = pd.read_parquet(FUTURES)
    fut["date"] = dates(fut.date)
    fut["expiry"] = dates(fut.expiry)
    if "actual_expiry" in fut:
        actual = pd.to_datetime(fut.actual_expiry, errors="coerce").dt.normalize()
        fut["expiry"] = actual.fillna(fut.expiry)
    if fut.duplicated(["date", "expiry"]).any():
        raise ValueError("Duplicate futures date-expiry keys")
    present_dates = set(fut.date)
    live = fut.loc[fut.non_expiry_mark_eligible & fut.expiry.gt(fut.date)]
    chain["any_live_future"] = chain.date.isin(set(live.date))
    candidate = pd.MultiIndex.from_frame(chain[["date", "expiry"]])
    chain["exact_expiry_future"] = candidate.isin(pd.MultiIndex.from_frame(live[["date", "expiry"]]))
    return {"source_rows": len(fut), "source_dates": len(present_dates),
            "live_rows": len(live), "live_dates": int(live.date.nunique()),
            "first": str(fut.date.min().date()), "last": str(fut.date.max().date())}


def counts(frame):
    return {"dates": int(frame.date.nunique()), "chains": len(frame),
            "option_rows": int(frame.option_rows.sum()), "paired_strikes": int(frame.paired_strikes.sum())}


def main():
    chain = option_chains()
    spot = pd.read_parquet(SPOT)
    chain["spot_reference_available"] = chain.date.isin(pd.to_datetime(spot.index).normalize())
    rate_status = add_rates(chain)
    futures_status = add_futures(chain)
    recent = chain.loc[chain.date.ge(FIRST_HEDGE)]
    coverage = {"candidate": counts(chain), "spot_reference": counts(chain.loc[chain.spot_reference_available]),
                "rate_proxy": counts(chain.loc[chain.rate_proxy_available]),
                "spot_and_rate": counts(chain.loc[chain.spot_reference_available & chain.rate_proxy_available]),
                "five_pair_chains_and_rate": counts(chain.loc[chain.paired_strikes.ge(5) & chain.rate_proxy_available]),
                "hedge_window_candidate": counts(recent),
                "hedge_window_any_live_future": counts(recent.loc[recent.any_live_future]),
                "hedge_window_exact_expiry_future": counts(recent.loc[recent.exact_expiry_future]),
                "hedge_window_live_future_and_rate": counts(recent.loc[recent.any_live_future & recent.rate_proxy_available]),
                "rates_status": rate_status, "futures_status": futures_status,
                "annual": {str(year): {"candidate": counts(y), "rate_proxy": counts(y.loc[y.rate_proxy_available]),
                                         "any_live_future": counts(y.loc[y.any_live_future]),
                                         "exact_expiry_future": counts(y.loc[y.exact_expiry_future])}
                           for year, y in chain.groupby("year")},
                "limitations": ["EOD source-date joins only; no synchronized bid/ask or execution proof",
                                "Yahoo is a reference spot calendar, not an official calendar",
                                "Counts do not resolve lot sizes, actual expiry in option repackaging, or source rights",
                                "A live future can have a different expiry; hedge basis still requires a rule"]}
    out = ROOT / "outputs/phase0_join_coverage.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(coverage, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(coverage, indent=2))


if __name__ == "__main__":
    main()
