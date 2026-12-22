"""Phase 0: build dated INR Treasury-bill auction rate proxies.

Source is a retrospective DBIE mirror (reports 307/308/309), independently
cross-checked against dated official RBI Handbook auction tables. Historical
auction results are considered final at announcement, but exact point-in-time
vintages have not been recovered. The conservative availability proxy is
auction date + eight calendar days (official DBIE publication lag: one week).
An auction yield is a proxy for the risk-free curve, not a live secondary quote.

Usage: python scripts/phase0_rates.py [--refresh] [--start YYYY-MM-DD] [--end YYYY-MM-DD]
Requires pandas, numpy, requests, and lxml (RBI HTML validation).
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import io
import json
from pathlib import Path

import numpy as np
import pandas as pd
import requests


ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/rates"
PROCESSED = ROOT / "data/processed/rates"
TENORS = (91, 182, 364)
LAG_DAYS = 8
MAX_AGE_DAYS = 28
MIRROR = "https://measure.thisindianlife.today/data/rates-tbill-{tenor}.json"
RBI_TABLE = "https://www.rbi.org.in/scripts/PublicationsView.aspx?id={id}"
HANDBOOK_IDS = {
    91: [16009, 19204, 19946, 23391, 24043],
    182: [16010, 19205, 19947, 23392, 24044],
    364: [16011, 19206, 19948, 23393, 24045],
}


def fetch(url: str, dest: Path, refresh: bool) -> Path:
    if not dest.exists() or refresh:
        response = requests.get(url, timeout=60)
        response.raise_for_status()
        # Don't replace a good existing file with HTML masquerading as JSON.
        if dest.suffix == ".json":
            payload = response.json()
            if not {"meta", "dates", "series"}.issubset(payload):
                raise ValueError(f"Unexpected schema: {url}")
        dest.write_bytes(response.content)
    return dest


def normalize(tenor: int, path: Path) -> tuple[pd.DataFrame, dict]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    meta = raw["meta"]
    if meta.get("mock") is not False or meta.get("unit") != "pct" or "Reserve Bank" not in meta["source"]:
        raise ValueError(f"Unexpected source metadata in {path.name}")
    series = raw["series"]
    frame = pd.DataFrame({
        "auction_date": pd.to_datetime(raw["dates"], errors="raise"),
        "tenor_days": tenor,
        "cutoff_yield_pct": pd.to_numeric(series["cutoff_yield"]["data"], errors="raise"),
        "cutoff_price": pd.to_numeric(series["cutoff_price"]["data"], errors="raise"),
        "source": f"RBI DBIE {dict(zip(TENORS, (307, 308, 309)))[tenor]} via Measure of India",
    })
    if frame.auction_date.duplicated().any():
        raise ValueError(f"Duplicate auction date in {path.name}")
    if (~frame.cutoff_yield_pct.dropna().between(0, 30)).any():
        raise ValueError(f"Invalid yield in {path.name}")
    frame["available_date"] = frame.auction_date + pd.Timedelta(days=LAG_DAYS)
    tau = tenor / 365.0
    frame["zero_rate_cc"] = np.log1p(frame.cutoff_yield_pct / 100.0 * tau) / tau
    frame = frame[["auction_date", "available_date", "tenor_days", "cutoff_yield_pct", "zero_rate_cc", "cutoff_price", "source"]]
    return frame.sort_values("auction_date"), meta


def handbook_yields(tenor: int, id: int, path: Path) -> pd.DataFrame:
    html = path.read_bytes().decode("utf-8", errors="replace")
    if f"Auctions of {tenor}-Day Government" not in html:
        raise ValueError(f"RBI table {id} title doesn't match tenor {tenor}")
    table = max(pd.read_html(io.StringIO(html)), key=len)
    column = next(i for i in table.columns if any("Implicit" in str(x) and "Yield" in str(x) for x in table[i].iloc[:6]))
    dates = pd.to_datetime(table[0].astype(str).str.replace(r"\s+", "", regex=True), format="%d-%b-%Y", errors="coerce")
    yields = pd.to_numeric(table[column], errors="coerce")
    return pd.DataFrame({"auction_date": dates, "official_yield_pct": yields}).dropna()


def daily_rates(auctions: pd.DataFrame, start: str, end: str) -> pd.DataFrame:
    parts = []
    calendar = pd.DataFrame({"date": pd.date_range(start, end, freq="D")})
    for tenor in TENORS:
        valid = auctions.loc[(auctions.tenor_days == tenor) & auctions.zero_rate_cc.notna(), ["auction_date", "available_date", "cutoff_yield_pct", "zero_rate_cc"]].sort_values("available_date")
        if valid.empty:
            raise ValueError(f"No valid data at tenor {tenor}")
        daily = pd.merge_asof(calendar, valid, left_on="date", right_on="available_date", direction="backward")
        daily["tenor_days"] = tenor
        daily["age_days"] = (daily.date - daily.auction_date).dt.days
        daily["stale"] = daily.age_days.isna() | (daily.age_days > MAX_AGE_DAYS)
        daily.loc[daily.stale, ["cutoff_yield_pct", "zero_rate_cc"]] = np.nan
        assert (daily.available_date.dropna() <= daily.loc[daily.available_date.notna(), "date"]).all()
        parts.append(daily)
    return pd.concat(parts).sort_values(["date", "tenor_days"])[["date", "tenor_days", "auction_date", "available_date", "age_days", "cutoff_yield_pct", "zero_rate_cc", "stale"]]


def maturity_zero_rate(days: float, rates: dict[int, float]) -> float:
    """Flat 91d CC zero for shorter maturities; interpolate log discounts only.

    Return NaN for nonpositive maturity, outside support, missing or stale
    required brackets. No extrapolation above one year.
    """
    if not 0 < days <= 364:
        return float("nan")
    if days <= 91:
        return float(rates.get(91, np.nan))
    if days in TENORS:
        return float(rates.get(int(days), np.nan))
    lower, upper = (91, 182) if days < 182 else (182, 364)
    lo, hi = rates.get(lower, np.nan), rates.get(upper, np.nan)
    if not np.isfinite([lo, hi]).all():
        return float("nan")
    return float(np.interp(days, [lower, upper], [lo * lower, hi * upper]) / days)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--start", default="2014-01-01")
    parser.add_argument("--end", default="2025-12-31")
    args = parser.parse_args()
    RAW.mkdir(parents=True, exist_ok=True)
    PROCESSED.mkdir(parents=True, exist_ok=True)
    if pd.Timestamp(args.start) > pd.Timestamp(args.end):
        raise ValueError("start must not exceed end")
    inputs = [(MIRROR.format(tenor=t), RAW / f"rates-tbill-{t}.json") for t in TENORS]
    inputs += [(RBI_TABLE.format(id=id), RAW / f"rbi_handbook_{id}.html") for ids in HANDBOOK_IDS.values() for id in ids]
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as executor:
        list(executor.map(lambda pair: fetch(*pair, args.refresh), inputs))

    parts, metadata, matches = [], {}, []
    for tenor in TENORS:
        normalized, meta = normalize(tenor, RAW / f"rates-tbill-{tenor}.json")
        parts.append(normalized)
        metadata[str(tenor)] = meta
        for id in HANDBOOK_IDS[tenor]:
            official = handbook_yields(tenor, id, RAW / f"rbi_handbook_{id}.html")
            cross = official.merge(normalized[["auction_date", "cutoff_yield_pct"]], on="auction_date", how="inner")
            cross = cross.dropna(subset=["cutoff_yield_pct"])
            cross["abs_diff_pct"] = (cross.official_yield_pct - cross.cutoff_yield_pct).abs()
            if cross.empty or len(cross) != len(official) or (cross.abs_diff_pct > 0.0001).any():
                raise ValueError(f"RBI cross-validation failed: {tenor} day, table {id}")
            matches.append({"tenor_days": tenor, "table_id": id, "official_rows": len(official), "matched": len(cross), "max_absolute_diff_pct": float(cross.abs_diff_pct.max()), "url": RBI_TABLE.format(id=id)})

    all_auctions = pd.concat(parts).sort_values(["auction_date", "tenor_days"])
    # Require only a short warmup in the exported history; daily as-of join uses all observations.
    start, end = pd.Timestamp(args.start), pd.Timestamp(args.end)
    auctions = all_auctions[all_auctions.auction_date.between(start - pd.Timedelta(days=90), end)].copy()
    daily = daily_rates(auctions, args.start, args.end)
    auctions.to_csv(PROCESSED / "tbill_auctions.csv", index=False)
    daily.to_csv(PROCESSED / "tbill_daily.csv", index=False)
    summary = {}
    for tenor in TENORS:
        series = daily[daily.tenor_days == tenor]
        in_period = auctions[(auctions.tenor_days == tenor) & auctions.auction_date.between(start, end)]
        summary[str(tenor)] = {
            "auctions_in_period": len(in_period),
            "valid_auctions_in_period": int(in_period.zero_rate_cc.notna().sum()),
            "days": len(series), "nonstale_days": int((~series.stale).sum()),
            "stale_days": int(series.stale.sum()), "max_age_days": int(series.age_days.max()),
            "min_yield_pct": float(series.cutoff_yield_pct.min()),
            "max_yield_pct": float(series.cutoff_yield_pct.max()),
        }
    manifest = {
        "start": args.start, "end": args.end,
        "availability_lag_calendar_days": LAG_DAYS,
        "stale_auction_age_calendar_days": MAX_AGE_DAYS,
        "rate_convention": "Reported annual simple percent converted to continuous decimal ACT/365; primary cutoff auction yield proxy, not a daily secondary market or OIS curve.",
        "interpolation": "Flat 91d continuously compounded zero <=91d; linear interpolation of log discounts 91/182/364d; missing brackets or >364d return NaN.",
        "publication_lag_reference": "https://www.mospi.gov.in/sites/default/files/publication_reports/Compendium_of_Datasets_and_Registries_in_India_2024_0.pdf#page=102",
        "source_metadata": metadata,
        "cross_validation": matches,
        "coverage": summary,
        "inputs": [{"url": url, "file": str(path.relative_to(ROOT)).replace("\\", "/"), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()} for url, path in inputs],
    }
    (PROCESSED / "tbill_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"coverage": summary, "official_matched_auction_rows": sum(x["matched"] for x in matches)}, indent=2))


if __name__ == "__main__":
    main()
