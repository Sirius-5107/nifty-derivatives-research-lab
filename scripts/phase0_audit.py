"""Audit daily NIFTY option candidate files and reconcile sample exchange bhavcopies.

Run from the repository root: python scripts/phase0_audit.py
Only aggregate diagnostics are written; raw market records are not exported.
"""
from pathlib import Path
import hashlib
import json
import zipfile

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/phase0"
SAMPLES = ROOT / "phase0_samples"
KEY = ["date", "expiry", "strike", "option_type"]
FIELDS = ["open", "high", "low", "close", "settle_price", "volume", "oi"]


def canonical(df):
    df = df.copy()
    for c in ("date", "expiry"):
        df[c] = pd.to_datetime(df[c], format="mixed", errors="coerce").dt.normalize()
    for c in ["strike", *FIELDS]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def annual_audit(path):
    df = canonical(pd.read_parquet(path))
    is_option = df.underlying.eq("NIFTY") & df.option_type.isin(["CE", "PE"])
    active = df.volume.gt(0)
    valid = (is_option & df[KEY].notna().all(axis=1) & df.strike.gt(0)
             & df.expiry.gt(df.date) & active & df.close.gt(0)
             & df.open.gt(0) & df.high.gt(0) & df.low.gt(0)
             & df.high.ge(df.low) & df.close.between(df.low, df.high)
             & df.open.between(df.low, df.high))
    clean = df.loc[valid].drop_duplicates(KEY, keep=False)
    paired = clean.groupby(["date", "expiry", "strike"]).option_type.nunique().eq(2)
    pair_counts = paired.groupby(level=["date", "expiry"]).sum()
    days = clean.groupby("date").size()
    return df, {
        "file": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "rows": len(df), "dates": int(df.date.nunique()),
        "first": str(df.date.min().date()), "last": str(df.date.max().date()),
        "non_nifty_or_non_option": int((~is_option).sum()),
        "duplicate_key_rows": int(df.duplicated(KEY, keep=False).sum()),
        "invalid_key_rows": int(df[KEY].isna().any(axis=1).sum()),
        "negative_volume": int(df.volume.lt(0).sum()),
        "zero_volume": int(df.volume.eq(0).sum()),
        "positive_volume": int(active.sum()),
        "expiry_on_or_before_trade": int(df.expiry.le(df.date).sum()),
        "active_positive_ohlc_eligible_excluding_expiry_day": int(len(clean)),
        "eligible_dates": int(len(days)),
        "median_eligible_contracts_per_day": float(days.median()) if len(days) else None,
        "eligible_call_put_pairs": int(paired.sum()),
        "date_expiry_chains_with_at_least_five_pairs": int(pair_counts.ge(5).sum()),
        "dates_with_at_least_one_five_pair_chain": int(pair_counts[pair_counts.ge(5)].index.get_level_values("date").nunique()),
        "eligible_distinct_expiries": int(clean.expiry.nunique()),
        "source_counts": {str(k): int(v) for k, v in df.source.value_counts().items()},
        "exercise_style_column_present": "exercise_style" in df.columns,
    }


def load_bhavcopy(path):
    with zipfile.ZipFile(path) as archive:
        csv = [n for n in archive.namelist() if n.lower().endswith(".csv")]
        if len(csv) != 1:
            raise ValueError(f"Expected exactly one CSV in {path}")
        with archive.open(csv[0]) as f:
            df = pd.read_csv(f, low_memory=False)
    if "INSTRUMENT" in df:
        opts = df.loc[df.SYMBOL.eq("NIFTY") & df.INSTRUMENT.eq("OPTIDX")]
        futures = df.loc[df.SYMBOL.eq("NIFTY") & df.INSTRUMENT.eq("FUTIDX")]
        mapping = dict(zip(["TIMESTAMP", "EXPIRY_DT", "STRIKE_PR", "OPTION_TYP", "OPEN", "HIGH", "LOW", "CLOSE", "SETTLE_PR", "CONTRACTS", "OPEN_INT"], KEY + FIELDS))
        format_name = "legacy"
    else:
        opts = df.loc[df.TckrSymb.eq("NIFTY") & df.FinInstrmTp.eq("IDO")]
        futures = df.loc[df.TckrSymb.eq("NIFTY") & df.FinInstrmTp.eq("IDF")]
        mapping = dict(zip(["TradDt", "XpryDt", "StrkPric", "OptnTp", "OpnPric", "HghPric", "LwPric", "ClsPric", "SttlmPric", "TtlTradgVol", "OpnIntrst"], KEY + FIELDS))
        format_name = "UDiFF"
    return canonical(opts.rename(columns=mapping)[KEY + FIELDS]), format_name, len(futures), len(df)


def reconcile(path, annual):
    exchange, format_name, futures_count, all_count = load_bhavcopy(path)
    dates = exchange.date.dropna().unique()
    if len(dates) != 1:
        raise ValueError(f"Unexpected date coverage in {path}")
    date = pd.Timestamp(dates[0]); candidate = annual.get(date.year)
    report = {"file": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
              "date": str(date.date()), "format": format_name, "source_rows": all_count,
              "nifty_options": len(exchange), "nifty_futures": futures_count}
    if candidate is None:
        return report | {"status": "no candidate year available"}
    candidate = candidate.loc[candidate.date.eq(date), KEY + FIELDS]
    for label, frame in [("exchange", exchange), ("candidate", candidate)]:
        report[f"{label}_duplicate_key_rows"] = int(frame.duplicated(KEY, keep=False).sum())
    if report["exchange_duplicate_key_rows"] or report["candidate_duplicate_key_rows"]:
        return report | {"status": "duplicate keys prevent one-to-one reconciliation"}
    joined = exchange.merge(candidate, on=KEY, how="outer", suffixes=("_nse", "_hf"), indicator=True, validate="one_to_one")
    both = joined.loc[joined._merge.eq("both")]
    checks = {}
    for c in FIELDS:
        x, y = both[f"{c}_nse"], both[f"{c}_hf"]
        equal = np.isclose(x, y, rtol=0, atol=1e-7, equal_nan=True)
        checks[c] = {"matches": int(equal.sum()), "mismatches": int((~equal).sum())}
    return report | {"status": "compared", "candidate_options": len(candidate),
                     "matched_keys": len(both), "exchange_only": int(joined._merge.eq("left_only").sum()),
                     "candidate_only": int(joined._merge.eq("right_only").sum()), "fields": checks}


def main():
    annual, summary = {}, []
    for p in sorted(RAW.glob("NIFTY_*.parquet")):
        year = int(p.stem.split("_")[-1]); df, meta = annual_audit(p)
        annual[year] = df; summary.append(meta)
    paths = sorted(RAW.glob("mirror_*.zip")) + sorted(SAMPLES.glob("*.zip"))
    comparisons = [reconcile(p, annual) for p in paths]
    gap_files = [reconcile(p, annual) for p in sorted(RAW.glob("gap_*.zip"))]
    option_dates = set().union(*(set(df.date.dropna().dt.date) for df in annual.values()))
    calendar = None
    spot_path = RAW / "yahoo_nsei_2014_2025.parquet"
    if spot_path.exists():
        spot = pd.read_parquet(spot_path)
        spot_dates = set(pd.to_datetime(spot.index).date)
        calendar = {"spot_source": "Yahoo Finance ^NSEI; reference only, not official calendar",
                    "spot_dates": len(spot_dates), "option_dates": len(option_dates),
                    "intersecting_dates": len(spot_dates & option_dates),
                    "spot_only": sorted(map(str, spot_dates-option_dates)),
                    "options_only": sorted(map(str, option_dates-spot_dates))}
    out = ROOT / "outputs/phase0_audit.json"
    out.parent.mkdir(exist_ok=True)
    results = {"annual_audit": summary, "comparisons": comparisons,
               "calendar_crosscheck": calendar, "gap_files": gap_files}
    out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
