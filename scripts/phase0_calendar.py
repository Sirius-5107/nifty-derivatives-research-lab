"""Cross-check the NIFTY study session universe against secondary spot sources.

Run from repo root: python scripts/phase0_calendar.py [--fetch]
This is a coverage diagnostic, not an authoritative exchange calendar. No
secondary spot series is inserted into the research panel. The two auxiliary
CSVs remain git-ignored, and only aggregate diagnostics are written publicly.
"""

import argparse
import hashlib
import io
import json
from pathlib import Path

import pandas as pd

from phase0_audit import load_bhavcopy


ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/phase0"
LOCAL = ROOT / "data/raw/calendar"
SOURCES = {
    "google_finance": {
        "url": "https://raw.githubusercontent.com/Gajapathy-Selvaraj/Stock_Market_Datasets_NSE/master/NIFTY_50(INDEX)from2000.csv",
        "provenance": "Repository README identifies Google Finance via Sheets; no exchange certification",
        "date_format": "%m/%d/%Y",
        "close_column": "Close",
    },
    "investing_candidate": {
        "url": "https://raw.githubusercontent.com/bhuvancw/nifty50-time-series-analysis/main/Nifty%2050%20Historical%20Data%20-%20Original.csv",
        "provenance": "GitHub research CSV; original data provider and redistribution rights unverified",
        "date_format": "%d-%m-%Y",
        "close_column": "Price",
    },
}

# Sources corroborate the existence of trading, not the quality of the entire
# option chain or the accuracy of prices in any secondary spot dataset.
SESSION_EVIDENCE = {
    "2014-03-22": "https://nsearchives.nseindia.com/global/content/about_us/NSEIL_Annual_Report_2014.pdf#page=17",
    "2015-02-28": "https://nsearchives.nseindia.com/global/content/about_us/NSEIL_Annual_Report_2015.pdf#page=12",
    "2014-01-01": "https://www.moneycontrol.com/news/business/markets/sensex-ends-flat1st-day2014-midcap-smallcap-shine-1364953.html",
    "2014-02-17": "https://www.moneycontrol.com/news/business/markets/live-market-updates-sensex-ends97-pts-bank-nifty-gains-1-mm-soars-3-1154679.html",
    "2014-10-23": "https://www.business-standard.com/article/reuters/sensex-gains-in-special-trading-session-on-diwali-114102300576_1.html",
    "2015-01-01": "https://www.business-standard.com/article/news-cm/key-indices-churn-out-tiny-gains-115010100843_1.html",
    "2015-04-15": "https://www.business-standard.com/amp/article/markets/nifty-ends-seven-day-winning-streak-to-end-at-8-750-115041500583_1.html",
    "2015-11-11": "https://www.financialexpress.com/market/bse-sensex-nse-nifty-currency-markets-closed-today-and-tomorrow-muhurt-trading-in-evening/164303/",
    "2016-01-01": "https://www.business-standard.com/article/news-cm/nifty-hits-more-than-eight-week-closing-high-116010100926_1.html",
    "2016-08-12": "https://indianexpress.com/article/business/market/bse-sensex-sensex-today-markets-today-nse-nifty-nifty-today-markets-stocks-stock-rates-stock-markets-sensex-finish-sensex-gain-market-sentiment-investor-sentiments-2970933/",
    "2018-01-01": "https://www.business-standard.com/article/reuters/nifty-starts-2018-on-weak-note-sees-worst-day-in-1-month-118010100486_1.html",
    "2019-01-01": "https://www.business-standard.com/article/reuters/nifty-sensex-start-new-year-on-positive-note-119010100465_1.html",
    "2019-02-13": "https://www.business-standard.com/article/news-cm/volatile-session-ends-with-losses-nifty-settles-below-10-800-119021300773_1.html",
    "2019-03-29": "https://www.moneycontrol.com/news/business/markets/closing-bell-nifty-ends-fy19-above-11600-sensex-gains-127-pts-metal-stocks-surge-3722631.html/amp",
    "2016-10-30": "https://nsearchives.nseindia.com/global/content/about_us/annualreport16-17-1.pdf",
    "2019-10-27": "https://www.steelcitynettrade.com/Circulars/Muhurat%20Trading%20session%20on%20account%20of%20Diwali%202019_1.pdf",
    "2020-02-01": "https://nsearchives.nseindia.com/content/circulars/FAOP43291.pdf",
    "2020-11-14": "https://nsearchives.nseindia.com/content/circulars/FAOP46231.pdf",
    "2021-03-30": "https://indianexpress.com/article/business/market/markets-live-updates-bse-sensex-nse-nifty-50-stocks-shares-global-cues-7251043/",
    "2023-11-12": "https://nsearchives.nseindia.com/content/circulars/FAOP59126.pdf",
    "2024-01-20": "https://zerodha.com/marketintel/bulletin/369143/equity-and-fo-markets-open-on-january-20-2024",
    "2024-03-02": "https://nsearchives.nseindia.com/content/circulars/CMPT60769.pdf",
    "2024-05-18": "https://nsearchives.nseindia.com/content/circulars/FAOP62001.pdf",
    "2025-02-01": "https://nsearchives.nseindia.com/content/circulars/FAOP65730.pdf",
}


def date_strings(dates):
    return sorted(pd.Timestamp(d).date().isoformat() for d in dates)


def read_secondary(name, details, fetch):
    path = LOCAL / f"{name}.csv"
    if fetch and not path.exists():
        import requests

        response = requests.get(details["url"], timeout=30)
        response.raise_for_status()
        # Confirm the expected fields before retaining any downloaded bytes.
        preview = pd.read_csv(io.BytesIO(response.content), nrows=1)
        if not {"Date", details["close_column"]}.issubset(preview.columns):
            raise ValueError(f"Unexpected CSV columns from {details['url']}")
        LOCAL.mkdir(parents=True, exist_ok=True)
        path.write_bytes(response.content)
    if not path.exists():
        raise FileNotFoundError(f"Missing {path}; run with --fetch or supply source CSV")
    frame = pd.read_csv(path)
    frame["date"] = pd.to_datetime(frame["Date"], format=details["date_format"], errors="raise")
    frame["source_close"] = pd.to_numeric(frame[details["close_column"]].astype(str).str.replace(",", ""), errors="raise")
    frame = frame.set_index("date").sort_index().loc["2014":"2025", ["source_close"]]
    if frame.index.has_duplicates or frame.source_close.isna().any():
        raise ValueError(f"Duplicated dates or missing close in {path}")
    return frame, hashlib.sha256(path.read_bytes()).hexdigest()


def expiry_audit(pairs):
    # Includes old expiry labels before a contract amendment. Do not modify
    # original records using today's expiry rules.
    pairs = pairs.loc[pairs.expiry.ge(pairs.date)].drop_duplicates()
    expiry = pairs.drop_duplicates("expiry").copy()
    expiry["year"] = expiry.expiry.dt.year
    expiry["weekday"] = expiry.expiry.dt.day_name()
    counts = expiry.groupby(["year", "weekday"]).size().unstack(fill_value=0)
    counts_by_year = {
        str(year): {day: int(n) for day, n in row.items()}
        for year, row in counts.iterrows()
    }
    # Last time a quote was seen under either old 2025 long-dated label.
    labels = pairs.loc[pairs.expiry.isin(pd.to_datetime(["2025-09-25", "2025-12-24"]))]
    stale = labels.groupby("expiry").date.agg(["min", "max"])
    return {
        "unique_trade_date_expiry_pairs": int(len(pairs)),
        "distinct_expiry_label_weekdays": counts_by_year,
        "old_2025_expiry_label_observed_range": {
            str(k.date()): {"first": str(v["min"].date()), "last": str(v["max"].date())}
            for k, v in stale.iterrows()
        },
    }


def main(fetch=False):
    files = sorted(RAW.glob("NIFTY_*.parquet"))
    if len(files) != 12:
        raise ValueError("Expected twelve raw candidate annual option files, 2014–2025")
    pairs = pd.concat([
        pd.read_parquet(path, columns=["date", "expiry"])
        .apply(lambda s: pd.to_datetime(s, format="mixed", errors="raise").dt.normalize())
        .drop_duplicates()
        for path in files
    ], ignore_index=True)
    option_dates = set(pairs.date.dropna().unique())
    yahoo = pd.read_parquet(RAW / "yahoo_nsei_2014_2025.parquet")
    yahoo.index = pd.to_datetime(yahoo.index).normalize()
    # A one-ticker yfinance download has two-level column names.
    yahoo = yahoo[[('Close', '^NSEI')]].set_axis(["yahoo_close"], axis=1)
    if yahoo.index.has_duplicates:
        raise ValueError("Duplicate Yahoo dates")
    yahoo_dates = set(yahoo.index.unique())
    spot_reference_dates = set()
    comparisons = {}
    for name, details in SOURCES.items():
        frame, checksum = read_secondary(name, details, fetch)
        source_dates = set(frame.index.unique())
        spot_reference_dates.update(source_dates)
        differences = (frame.join(yahoo, how="inner").eval("source_close - yahoo_close")).abs()
        comparisons[name] = {
            "url": details["url"],
            "provenance": details["provenance"],
            "sha256": checksum,
            "date_count": len(source_dates),
            "first_date": str(frame.index.min().date()),
            "last_date": str(frame.index.max().date()),
            "corroborated_options_only_dates": date_strings(source_dates & (option_dates-yahoo_dates)),
            "neither_raw_options_nor_yahoo": date_strings(source_dates-option_dates-yahoo_dates),
            "common_spot_dates": len(differences),
            "common_close_matches_within_0_01_index_points": int(differences.le(0.01).sum()),
            "max_absolute_close_difference_index_points": float(differences.max()),
        }

    gap_dates = set()
    for path in sorted(RAW.glob("gap_*.zip")) + sorted(LOCAL.glob("official_*.zip")):
        frame, _, _, _ = load_bhavcopy(path)
        dates = set(frame.date.dropna().unique())
        if len(dates) != 1:
            raise ValueError(f"Expected exactly one option trade date in {path}")
        gap_dates.update(dates)
    evidence_dates = set(pd.to_datetime(list(SESSION_EVIDENCE)))
    extended = option_dates | yahoo_dates | spot_reference_dates | gap_dates | evidence_dates
    covered = option_dates | gap_dates
    unresolved = date_strings(extended-covered)
    new_extras = date_strings(spot_reference_dates-option_dates-yahoo_dates)
    # An unknown new date must be reviewed rather than silently pronounced an
    # official exchange session. A supported date only establishes that trading
    # occurred; none of the secondary sources verifies the full NSE calendar.
    report = {
        "scope": "2014–2025; lower-bound observed session universe, not official calendar",
        "raw_option_dates": len(option_dates),
        "yahoo_spot_dates": len(yahoo_dates),
        "raw_options_only_dates": date_strings(option_dates-yahoo_dates),
        "raw_yahoo_only_dates": date_strings(yahoo_dates-option_dates),
        "secondary_spot_comparisons": comparisons,
        "additional_neither_raw_options_nor_yahoo": new_extras,
        "recovered_gap_zip_dates": date_strings(gap_dates-option_dates),
        "official_evidence_only_dates": date_strings(evidence_dates-option_dates-yahoo_dates-spot_reference_dates-gap_dates),
        "observed_union_dates": len(extended),
        "covered_by_raw_or_recovered_option_zip": len(covered),
        "coverage_fraction_of_observed_union": len(covered)/len(extended),
        "unresolved_option_dates": unresolved,
        "unresolved_with_source": {d: SESSION_EVIDENCE.get(d) for d in unresolved},
        "options_only_with_source": {d: SESSION_EVIDENCE.get(d) for d in date_strings(option_dates-yahoo_dates)},
        "extra_secondary_dates_pending_corroboration": [d for d in new_extras if d not in SESSION_EVIDENCE],
        "expiry_audit": expiry_audit(pairs),
    }
    out = ROOT / "outputs/phase0_calendar.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="fetch missing secondary CSVs from public research repositories")
    main(parser.parse_args().fetch)
