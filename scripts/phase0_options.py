"""Build a local candidate option panel with explicit missing-date recovery.

Run `python scripts/phase0_options.py` from the repository root. Outputs are
ignored by Git. These are candidate research marks, not execution prices.
"""
from pathlib import Path
import hashlib
import json

import pandas as pd

from phase0_audit import ROOT, RAW, KEY, FIELDS, canonical, load_bhavcopy

OUT = ROOT / "data/processed/options"
YEARS = range(2014, 2026)


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def provenance(frame, path, source):
    frame = frame.copy()
    frame["source"] = source
    frame["source_file"] = path.relative_to(ROOT).as_posix()
    frame["source_sha256"] = file_hash(path)
    frame["underlying"] = "NIFTY"
    # The date is recorded. Neither input establishes a last-trade timestamp.
    frame["observed_at"] = pd.NaT
    frame["data_available_at"] = pd.NaT
    return frame


def collect_gap_files():
    by_year = {}
    for path in sorted(RAW.glob("gap_*.zip")):
        frame, schema, _, _ = load_bhavcopy(path)
        dates = frame.date.dropna().unique()
        if len(dates) != 1 or frame[KEY].isna().any(axis=None):
            raise ValueError(f"Invalid recovered daily archive: {path}")
        date = pd.Timestamp(dates[0])
        if path.stem != f"gap_{date:%Y%m%d}":
            raise ValueError(f"Trade date disagrees with filename: {path}")
        if frame.duplicated(KEY).any():
            raise ValueError(f"Duplicate option keys: {path}")
        by_year.setdefault(date.year, []).append((date, provenance(frame, path, f"mirror_gap_{schema.lower()}")))
    return by_year


def eligibility(frame):
    # Diagnostic only; freeze the actual research cohort after the data gate.
    return (frame.underlying.eq("NIFTY") & frame.option_type.isin(["CE", "PE"])
            & frame[KEY].notna().all(axis=1) & frame.strike.gt(0)
            & frame.expiry.gt(frame.date) & frame.volume.gt(0)
            & frame[FIELDS[:4]].gt(0).all(axis=1)
            & frame.high.ge(frame.low) & frame.close.between(frame.low, frame.high)
            & frame.open.between(frame.low, frame.high))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    recovered = collect_gap_files()
    summaries, all_dates = [], set()
    for year in YEARS:
        path = RAW / f"NIFTY_{year}.parquet"
        if not path.exists():
            raise FileNotFoundError(path)
        base = canonical(pd.read_parquet(path))
        if not base.underlying.eq("NIFTY").all() or not base.date.dt.year.eq(year).all():
            raise ValueError(f"Unexpected instrument or year in {path}")
        base = provenance(base, path, base.source)
        additions = []
        for date, recovered_frame in recovered.get(year, []):
            if base.date.eq(date).any():
                raise ValueError(f"Refusing to overwrite existing date {date.date()}")
            additions.append(recovered_frame)
        frame = pd.concat([base, *additions], ignore_index=True, sort=False)
        if frame[KEY].isna().any(axis=None) or frame.duplicated(KEY).any():
            raise ValueError(f"Candidate option panel has invalid/duplicate keys: {year}")
        frame["preliminary_eligible"] = eligibility(frame)
        frame = frame.sort_values(KEY).reset_index(drop=True)
        dest = OUT / f"NIFTY_options_{year}.parquet"
        temp = dest.with_suffix(".tmp.parquet")
        frame.to_parquet(temp, index=False)
        temp.replace(dest)
        clean = frame.loc[frame.preliminary_eligible]
        dte = (clean.expiry - clean.date).dt.days
        maturity_counts = pd.cut(dte, [0, 7, 30, 90, 180, float("inf")],
                                 labels=["1-7", "8-30", "31-90", "91-180", "181+"]).value_counts(sort=False)
        pairs = clean.groupby(["date", "expiry", "strike"]).option_type.nunique().eq(2)
        chains = pairs.groupby(level=["date", "expiry"]).sum()
        all_dates.update(frame.date.dt.date.unique())
        summaries.append({"year": year, "base_rows": len(base), "added_rows": len(frame)-len(base),
                          "total_rows": len(frame), "observed_dates": int(frame.date.nunique()),
                          "preliminarily_eligible": len(clean), "paired_strikes": int(pairs.sum()),
                          "chains_with_at_least_five_pairs": int(chains.ge(5).sum()),
                          "eligible_maturity_counts": {str(k): int(v) for k, v in maturity_counts.items()}})
        print(year, summaries[-1], flush=True)
    spot = pd.read_parquet(RAW / "yahoo_nsei_2014_2025.parquet")
    spot_dates = set(pd.to_datetime(spot.index).date)
    results = {"status": "local candidate only; no forward fill or execution claims",
               "summary": summaries,
               "total_rows": sum(x["total_rows"] for x in summaries),
               "recovered_rows": sum(x["added_rows"] for x in summaries),
               "preliminarily_eligible": sum(x["preliminarily_eligible"] for x in summaries),
               "option_dates": len(all_dates), "yahoo_spot_overlap": len(all_dates & spot_dates),
               "yahoo_spot_only": sorted(map(str, spot_dates - all_dates)),
               "options_only_vs_yahoo": sorted(map(str, all_dates - spot_dates)),
               "calendar_reference": "Yahoo Finance ^NSEI, not official exchange calendar"}
    report = ROOT / "outputs/phase0_options.json"
    report.parent.mkdir(exist_ok=True)
    report.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
