"""Resumable, source-pinned NSE index futures candidate-panel acquisition and audit.

This stores only NIFTY futures observations and archive provenance, not the full
daily all-instrument ZIPs, except pre-existing Phase 0 sample files. Market data
rights are not conferred by public mirror access. Derived data is Git-ignored.

From repository root:
  python scripts/phase0_futures.py --plan-only
  python scripts/phase0_futures.py --workers 4 --limit 30
  python scripts/phase0_futures.py --workers 4
  python scripts/phase0_futures.py --audit-only
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import threading
import zipfile
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/futures"
PROCESSED = ROOT / "data/processed/futures"
CHUNKS = PROCESSED / "daily"
MIRROR = "SantoshSrinivas79/NSE-FNO-Data-bank"
API = f"https://api.github.com/repos/{MIRROR}"
PINNED_COMMIT = "0e793a9aa7c0c6e0925cebfa90305ec9729ad11d"
FIRST = date(2020, 4, 13)
LAST = date(2025, 12, 31)
THREAD = threading.local()


def atomic_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def blob_sha(data: bytes) -> str:
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


def filename_date(path: str) -> date | None:
    match = re.fullmatch(r"data/(\d{4})/(\d{2})/fo(\d{2}[A-Z]{3}\d{4})bhav\.csv\.zip", path)
    if match:
        result = datetime.strptime(match[3], "%d%b%Y").date()
    else:
        match = re.fullmatch(r"data/(\d{4})/(\d{2})/BhavCopy_NSE_FO_0_0_0_(\d{8})_F_0000\.csv\.zip", path)
        if not match:
            return None
        result = datetime.strptime(match[3], "%Y%m%d").date()
    if result.year != int(match[1]) or result.month != int(match[2]):
        raise ValueError(f"Archive date conflicts with directory: {path}")
    return result


def plan(refresh: bool = False) -> dict:
    file = RAW / "mirror_manifest.json"
    if file.exists() and not refresh:
        cached = json.loads(file.read_text(encoding="utf-8"))
        if cached.get("commit") != PINNED_COMMIT:
            raise ValueError("Cached manifest is not from the pinned commit; use --refresh-manifest")
        return cached
    version = PINNED_COMMIT
    tree = requests.get(f"{API}/git/trees/{version}?recursive=1", timeout=(10, 30))
    tree.raise_for_status()
    doc = tree.json()
    if doc.get("truncated"):
        raise ValueError("Mirror tree is truncated; cannot claim inventory coverage")
    items, dates = [], set()
    for node in doc["tree"]:
        if node["type"] != "blob":
            continue
        d = filename_date(node["path"])
        if d is None or not FIRST <= d <= LAST:
            continue
        if d in dates:
            raise ValueError(f"Multiple archives for {d}; review manually")
        dates.add(d)
        items.append({"date": str(d), "path": node["path"], "blob_sha": node["sha"], "bytes": node["size"]})
    items.sort(key=lambda item: item["date"])
    if not items:
        raise ValueError("No futures candidate archives found")
    manifest = {"mirror": MIRROR, "commit": version, "tree": doc["sha"],
                "first_target_date": str(FIRST), "last_target_date": str(LAST),
                "archives": items, "rights_status": "Candidate mirror, permission and provenance not established by access"}
    atomic_json(file, manifest)
    return manifest


LEGACY = {"TIMESTAMP": "date", "EXPIRY_DT": "expiry", "SYMBOL": "symbol", "INSTRUMENT": "instrument",
          "OPEN": "open", "HIGH": "high", "LOW": "low", "CLOSE": "close", "SETTLE_PR": "settlement",
          "CONTRACTS": "volume_raw", "OPEN_INT": "open_interest_raw", "CHG_IN_OI": "change_oi_raw",
          "VAL_INLAKH": "turnover_raw"}
UDIFF = {"TradDt": "date", "BizDt": "business_date", "XpryDt": "expiry", "FininstrmActlXpryDt": "actual_expiry",
         "TckrSymb": "symbol", "FinInstrmTp": "instrument", "FinInstrmId": "instrument_id",
         "FinInstrmNm": "instrument_name", "OpnPric": "open", "HghPric": "high", "LwPric": "low",
         "ClsPric": "close", "LastPric": "last_price", "PrvsClsgPric": "previous_close",
         "SttlmPric": "settlement", "TtlTradgVol": "volume_raw", "OpnIntrst": "open_interest_raw",
         "ChngInOpnIntrst": "change_oi_raw", "TtlTrfVal": "turnover_raw", "TtlNbOfTxsExctd": "transactions",
         "UndrlygPric": "underlying_price", "NewBrdLotQty": "lot_size", "SsnId": "session_id"}


def extract(data: bytes, item: dict, commit: str) -> dict:
    if len(data) != item["bytes"] or blob_sha(data) != item["blob_sha"]:
        raise ValueError("Downloaded archive bytes do not match pinned Git object")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        files = [n for n in archive.namelist() if n.lower().endswith(".csv")]
        if len(files) != 1:
            raise ValueError("Archive contains other than one CSV")
        with archive.open(files[0]) as fp:
            df = pd.read_csv(fp, usecols=lambda col: col in LEGACY or col in UDIFF, low_memory=False)
    if "INSTRUMENT" in df:
        mapping, schema, dtype = LEGACY, "legacy", "FUTIDX"
        form = "%d-%b-%Y"
    elif "FinInstrmTp" in df:
        mapping, schema, dtype = UDIFF, "UDiFF", "IDF"
        form = "%Y-%m-%d"
    else:
        raise ValueError("Unknown schema")
    missing = set(mapping) - set(df.columns)
    if missing:
        raise ValueError(f"Missing expected columns: {missing}")
    df = df.rename(columns=mapping)
    df = df.loc[df.symbol.eq("NIFTY") & df.instrument.eq(dtype)].copy()
    if df.empty:
        raise ValueError("No NIFTY index futures records")
    for col in ["date", "expiry"] + (["business_date", "actual_expiry"] if schema == "UDiFF" else []):
        df[col] = pd.to_datetime(df[col], format=form, errors="raise").dt.strftime("%Y-%m-%d")
    if not df.date.eq(item["date"]).all():
        raise ValueError("Rows have unexpected trade dates")
    if df.duplicated(["date", "expiry"]).any():
        raise ValueError("Duplicate date/expiry futures records; review session aggregation")
    if df.expiry.lt(df.date).any():
        raise ValueError("Expiry precedes trading date")
    df["schema"] = schema
    df["archive_sha256"] = hashlib.sha256(data).hexdigest()
    df["archive_blob_sha"] = item["blob_sha"]
    df["archive_path"] = item["path"]
    df["mirror_commit"] = commit
    df["turnover_units"] = "INR lakh (reported)" if schema == "legacy" else "INR (reported); verify convention"
    rows = json.loads(df.to_json(orient="records"))
    return {"item": item, "archive_sha256": hashlib.sha256(data).hexdigest(), "source_commit": commit,
            "rows": rows}


def existing_samples() -> dict[str, Path]:
    paths = list((ROOT / "phase0_samples").glob("*.zip")) + list((ROOT / "data/raw/phase0").glob("*.zip"))
    return {blob_sha(p.read_bytes()): p for p in paths}


def acquire(item: dict, commit: str, samples: dict[str, Path]) -> dict:
    out = CHUNKS / (item["date"] + ".json")
    if out.exists():
        cached = json.loads(out.read_text(encoding="utf-8"))
        if cached.get("item", {}).get("blob_sha") == item["blob_sha"]:
            return {"date": item["date"], "status": "cached", "rows": len(cached["rows"])}
    try:
        local = samples.get(item["blob_sha"])
        if local:
            data = local.read_bytes()
            status = "local_sample"
        else:
            if not hasattr(THREAD, "session"):
                THREAD.session = requests.Session()
            url = f"https://raw.githubusercontent.com/{MIRROR}/{commit}/{item['path']}"
            response = THREAD.session.get(url, timeout=(10, 45))
            response.raise_for_status()
            data = response.content
            status = "downloaded"
        payload = extract(data, item, commit)
        atomic_json(out, payload)
        return {"date": item["date"], "status": status, "rows": len(payload["rows"])}
    except Exception as exc:
        return {"date": item["date"], "status": "failed", "error": f"{type(exc).__name__}: {exc}"}


def legacy_lot_diagnostic(frame: pd.DataFrame) -> dict:
    """Compare exchange-circular lot schedule to observable turnover bounds.

    This does NOT populate the missing legacy lot_size field. A circular schedule
    and compatible turnover are useful corroboration, not contract master data.
    The sample ends with migration to UDiFF in July 2024; only the legacy period
    is covered by this diagnostic. Turnover is reported in lakh INR rounded to
    0.01 lakh (allow 500 INR rounding in either direction).
    """
    legacy = frame.loc[frame.schema.eq("legacy")].copy()
    usable = legacy.loc[legacy.volume_raw.gt(0) & legacy.turnover_raw.gt(0) &
                        legacy.low.gt(0) & legacy.high.ge(legacy.low)].copy()
    # NSE/FAOP/47854: July 2021 and later maturities first revised, effective
    # April 30 2021; NSE/FAOP/61415: all live contracts from April 26 2024.
    expected = pd.Series(75, index=usable.index, dtype=int)
    expected.loc[usable.date.ge("2021-04-30") & usable.expiry.ge("2021-07-01")] = 50
    expected.loc[usable.date.ge("2024-04-26")] = 25
    turnover = usable.turnover_raw * 100_000
    lower = (turnover - 500) / (usable.volume_raw * usable.high)
    upper = (turnover + 500) / (usable.volume_raw * usable.low)
    supported = expected.ge(lower) & expected.le(upper)
    candidates = pd.DataFrame({lot: lower.le(lot) & upper.ge(lot) for lot in (25, 50, 75)})
    matches = candidates.sum(axis=1)
    return {"method": "Circular-schedule lot corroboration via turnover in INR / contracts / OHLC bounds; +/-500 INR rounding; candidates restricted to 25,50,75; raw lot_size untouched",
            "circulars": ["https://archives.nseindia.com/content/circulars/FAOP47854.pdf",
                          "https://nsearchives.nseindia.com/content/circulars/FAOP61415.pdf"],
            "legacy_rows": int(len(legacy)), "usable_rows": int(len(usable)),
            "circular_implied_lot_counts": {str(k): int(v) for k, v in expected.value_counts().sort_index().items()},
            "circular_implied_lot_inside_bounds_rows": int(supported.sum()),
            "zero_candidate_rows": int(matches.eq(0).sum()),
            "multiple_candidates_rows": int(matches.gt(1).sum()),
            "unique_candidate_rows": int(matches.eq(1).sum()),
            "incompatible_circular_lot_date_expiry": usable.loc[~supported, ["date", "expiry"]].to_dict(orient="records"),
            "authoritative_contract_master_still_required": True}

def audit(manifest: dict) -> dict:
    selected = {item["date"]: item for item in manifest["archives"]}
    records, acquired, rejected = [], set(), []
    for path in sorted(CHUNKS.glob("*.json")):
        chunk = json.loads(path.read_text(encoding="utf-8"))
        item = chunk["item"]
        if selected.get(item["date"], {}).get("blob_sha") != item["blob_sha"]:
            rejected.append(path.name)
            continue
        acquired.add(item["date"])
        records.extend(chunk["rows"])
    frame = pd.DataFrame(records)
    PROCESSED.mkdir(parents=True, exist_ok=True)
    missing = sorted(set(selected) - acquired)
    report = {"mirror_commit": manifest["commit"], "inventory_dates": len(selected), "acquired_dates": len(acquired),
              "first_inventory_date": min(selected), "last_inventory_date": max(selected),
              "inventory_bytes": sum(x["bytes"] for x in selected.values()),
              "missing_inventory_dates": missing, "rejected_chunks": rejected,
              "acquired_rows": len(frame), "complete_against_inventory": not missing,
              "calendar_is_not_official": True, "rights_status": manifest["rights_status"]}
    if not frame.empty:
        frame = frame.sort_values(["date", "expiry"]).reset_index(drop=True)
        frame["mark_eligible"] = (frame.volume_raw.gt(0) & frame.close.gt(0) & frame.settlement.gt(0)
                                  & frame.open.gt(0) & frame.high.ge(frame.low) & frame.low.gt(0)
                                  & frame.close.between(frame.low, frame.high) & frame.open.between(frame.low, frame.high))
        frame["non_expiry_mark_eligible"] = frame.mark_eligible & frame.expiry.gt(frame.date)
        frame.to_parquet(PROCESSED / "nifty_futures_daily.parquet", index=False)
        mismatch = frame.close.sub(frame.settlement).abs().gt(1e-7)
        lot = frame.get("lot_size", pd.Series(index=frame.index, dtype=float))
        actual_expiry = frame.get("actual_expiry", pd.Series(index=frame.index, dtype=object))
        # This is a units sanity check, not permission to assume or reconstruct legacy contract sizes.
        has_turnover = frame.schema.eq("UDiFF") & lot.gt(0) & frame.volume_raw.gt(0) & frame.turnover_raw.gt(0)
        turnover_avg = frame.turnover_raw / (frame.volume_raw * lot)
        report.update({"first_acquired": min(acquired), "last_acquired": max(acquired),
                       "dates_by_year": frame.groupby(frame.date.str[:4]).date.nunique().astype(int).to_dict(),
                       "rows_by_schema": frame.schema.value_counts().astype(int).to_dict(),
                       "duplicate_date_expiry_rows": int(frame.duplicated(["date", "expiry"], keep=False).sum()),
                       "records_per_date_histogram": {str(k): int(v) for k,v in frame.groupby("date").size().value_counts().sort_index().items()},
                       "positive_volume_rows": int(frame.volume_raw.gt(0).sum()),
                       "expiry_day_rows": int(frame.expiry.eq(frame.date).sum()),
                       "non_expiry_mark_eligible_rows": int(frame.non_expiry_mark_eligible.sum()),
                       "non_expiry_mark_eligible_dates": int(frame.loc[frame.non_expiry_mark_eligible, "date"].nunique()),
                       "missing_lot_size_rows": int(lot.isna().sum()),
                       "observed_lot_sizes": sorted(lot.dropna().unique().tolist()),
                       "nonpositive_open_interest_rows": int(frame.open_interest_raw.le(0).sum()),
                       "actual_expiry_present_rows": int(actual_expiry.notna().sum()),
                       "actual_expiry_differs_rows": int((actual_expiry.notna() & actual_expiry.ne(frame.expiry)).sum()),
                       "close_settlement_mismatch_rows": int(mismatch.sum()),
                       "non_expiry_close_settlement_mismatch_rows": int((mismatch & frame.expiry.gt(frame.date)).sum()),
                       "udiff_turnover_units_check_rows": int(has_turnover.sum()),
                       "udiff_turnover_implied_avg_price_in_ohlc_rows": int((has_turnover & turnover_avg.between(frame.low - .05, frame.high + .05)).sum())})
    if not frame.empty:
        report["legacy_lot_circular_diagnostic"] = legacy_lot_diagnostic(frame)
    reference = ROOT / "data/raw/phase0/yahoo_nsei_2014_2025.parquet"
    if reference.exists():
        spot = {str(d.date()) for d in pd.read_parquet(reference).index if FIRST <= d.date() <= LAST}
        report["yahoo_spot_reference"] = {"dates": len(spot), "reference_only_vs_inventory": sorted(spot - set(selected)),
                                           "inventory_only_vs_reference": sorted(set(selected) - spot),
                                           "reference_only_vs_acquired": sorted(spot-acquired)}
    atomic_json(PROCESSED / "audit.json", report)
    return report


def run(args):
    manifest = plan(args.refresh_manifest)
    print(f"Pinned mirror commit {manifest['commit']}; {len(manifest['archives'])} archives, "
          f"{sum(i['bytes'] for i in manifest['archives']) / 2**20:.1f} MiB transfer if complete", flush=True)
    if not (args.plan_only or args.audit_only):
        samples = existing_samples()
        # Prefer existing sample ZIPs and then a cross-year interleaving of remaining dates;
        # a partial run cannot be mistaken for the entire hedge period.
        items = sorted(manifest["archives"], key=lambda x: (x["blob_sha"] not in samples, x["date"][5:], x["date"][:4]))
        if args.year:
            items = [item for item in items if int(item["date"][:4]) in args.year]
        if args.limit is not None:
            items = items[:args.limit]
        pending, errors, completed = {}, [], 0
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            source = iter(items)
            def submit_next():
                try:
                    item = next(source)
                except StopIteration:
                    return
                future = pool.submit(acquire, item, manifest["commit"], samples)
                pending[future] = item
            for _ in range(args.workers):
                submit_next()
            while pending:
                finished, _ = wait(pending, return_when=FIRST_COMPLETED)
                blocked = False
                for future in finished:
                    pending.pop(future)
                    result = future.result()
                    completed += 1
                    if result["status"] == "failed":
                        errors.append(result)
                        print(result, flush=True)
                        if "403 Client Error" in result["error"] or "429 Client Error" in result["error"]:
                            blocked = True
                    if completed % 25 == 0 or completed == len(items):
                        print(f"attempted {completed}/{len(items)}; failures {len(errors)}", flush=True)
                if blocked:
                    print("Access or rate limit denied; stopping new requests, retain resumable progress.", flush=True)
                    source = iter(())
                for _ in finished:
                    submit_next()
        atomic_json(PROCESSED / "last_attempt.json", {"attempted": completed, "errors": errors})
    summary = audit(manifest)
    print(json.dumps({k:v for k,v in summary.items() if k not in {"missing_inventory_dates", "yahoo_spot_reference"}}, indent=2), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=4)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--year", type=int, choices=range(2020, 2026), action="append", help="Acquire only selected years; audit always covers the full pinned inventory")
    parser.add_argument("--plan-only", action="store_true")
    parser.add_argument("--audit-only", action="store_true")
    parser.add_argument("--refresh-manifest", action="store_true")
    run(parser.parse_args())
