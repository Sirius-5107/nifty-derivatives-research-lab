"""Reconstruct candidate sessions from public holiday notices; NOT verified evidence."""
import csv
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

BASE = "https://nsearchives.nseindia.com/content/circulars/"
ANNUAL = {2022: "FAOP50561.pdf", 2023: "FAOP54759.pdf", 2024: "FAOP59723.pdf"}
HOLIDAYS = {
    2022: "01-26 03-01 03-18 04-14 04-15 04-10 05-01 05-03 07-10 08-09 08-15 08-31 10-02 10-05 10-24 10-26 11-08 12-25",
    2023: "01-26 02-18 03-07 03-30 04-04 04-07 04-14 04-22 05-01 06-28 07-29 08-15 09-19 10-02 10-24 11-12 11-14 11-27 12-25",
    2024: "01-26 03-08 03-25 03-29 04-11 04-14 04-17 04-21 05-01 06-17 07-17 08-15 09-07 10-02 10-12 11-01 11-02 11-15 12-25",
}
# Explicit amendments and special sessions. The June and January changes
# have corroborating public references rather than an independently audited
# complete F&O notice set.
OVERRIDES = {
    "2022-10-24": (True, BASE+"FAOP54024.pdf"),
    "2023-06-28": (True, "https://www.niftyindices.com/Press_Release/ind_prs27062023.pdf"),
    "2023-06-29": (False, "https://www.niftyindices.com/Press_Release/ind_prs27062023.pdf"),
    "2023-11-12": (True, BASE+"FAOP59126.pdf"),
    "2024-01-20": (True, "https://zerodha.com/marketintel/bulletin/369143/equity-and-fo-markets-open-on-january-20-2024"),
    "2024-01-22": (False, BASE+"CMTR60338.pdf"),
    "2024-03-02": (True, BASE+"CMPT60769.pdf"),
    "2024-05-18": (True, BASE+"FAOP62001.pdf"),
    "2024-05-20": (False, BASE+"FAOP61517.pdf"),
    "2024-11-01": (True, BASE+"FAOP64630.pdf"),
    "2024-11-20": (False, BASE+"FAOP64959.pdf"),
}

def rows():
    holidays = {f"{y}-{m}" for y, dates in HOLIDAYS.items() for m in dates.split()}
    d = date(2022, 1, 1)
    while d <= date(2024, 12, 31):
        key = d.isoformat()
        is_open = d.weekday() < 5 and key not in holidays
        ref = BASE + ANNUAL[d.year]
        reason = "annual holiday" if key in holidays else ("ordinary weekday" if is_open else "ordinary weekend")
        if key in OVERRIDES:
            is_open, ref = OVERRIDES[key]
            reason = "special session or amendment"
        yield key, int(is_open), reason, ref, "candidate_needs_independent_review"
        d += timedelta(days=1)

if __name__ == "__main__":
    out = Path(__file__).resolve().parents[1]/"docs"/"phase9_candidate_calendar_2022_24.csv"
    records = list(rows())
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        # Deliberately incompatible with the verified calendar schema.
        w.writerow(["date", "candidate_is_open", "reason", "source_ref", "review_status"])
        w.writerows(records)
    print(len(records), "calendar days", dict(Counter(d[:4] for d, opened, *_ in records if opened)))
