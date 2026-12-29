"""Exact-key, as-of NIFTY contract lot metadata, never inferred from prices.

A circular provides a useful consistency check but is not an observed dated
contract master. This resolver requires independently sourced metadata for
all requested contract/session keys. It does not verify licensing or source
provenance, or invent spans between daily observations.
"""
from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
import csv
from numbers import Integral
from pathlib import Path


SOURCES = frozenset({"dated_contract_master", "dated_bhavcopy_board_lot"})
CSV_FIELDS = (
    "instrument", "expiry", "strike", "option_type", "effective_from",
    "effective_through", "lot_size", "source_kind", "source_as_of", "source_ref",
)


def _date(value, label):
    if type(value) is not date:
        raise ValueError(f"{label} must be a calendar date")
    return value


def _parse_date(value):
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value:
        raise ValueError("Dates must use YYYY-MM-DD")
    return parsed


@dataclass(frozen=True)
class ContractKey:
    """NIFTY contract identity, keyed by independently verified actual expiry."""

    instrument: str
    expiry: date
    strike: Decimal | str | float | int | None = None
    option_type: str | None = None

    def __post_init__(self):
        _date(self.expiry, "Actual expiry")
        if self.instrument == "FUTIDX":
            if self.strike is not None or self.option_type is not None:
                raise ValueError("Futures do not have an option strike/side")
        elif self.instrument == "OPTIDX":
            if self.option_type not in ("CE", "PE") or self.strike is None:
                raise ValueError("Options require CE/PE and a positive strike")
            try:
                strike = Decimal(str(self.strike))
            except InvalidOperation as exc:
                raise ValueError("Invalid strike") from exc
            if not strike.is_finite() or strike <= 0:
                raise ValueError("Options require a finite positive strike")
            object.__setattr__(self, "strike", strike)
        else:
            raise ValueError("Only NIFTY OPTIDX/FUTIDX are supported")

    @property
    def contract_id(self):
        root = f"NIFTY:{self.instrument}:{self.expiry.isoformat()}"
        if self.strike is None:
            return root
        strike = format(self.strike, "f")
        if "." in strike:
            strike = strike.rstrip("0").rstrip(".")
        return f"{root}:{strike}:{self.option_type}"


def circular_lot_candidates(key, day):
    """Conservative sanity bands, NOT a lot assignment or listing calendar.

    The 2022--24 study period is covered by NSE/FAOP/47854 (2021-03-31),
    61415 (2024-04-02) and 64625 (2024-10-18). New/existing expiries can
    have different lots from 2024-11-20. Beyond this period no band is
    defined. None means no check, never evidence of a contract lot.
    """
    if not isinstance(key, ContractKey):
        raise ValueError("Exact contract key required")
    _date(day, "Trade date")
    if day > key.expiry:
        raise ValueError("Trade date after actual expiry")
    if not date(2022, 1, 1) <= day <= date(2024, 12, 31):
        return None
    if day < date(2024, 4, 26):
        return frozenset({50})
    if day < date(2024, 11, 20) or key.expiry.year == 2024:
        return frozenset({25})
    # Do not infer contract generation date/maturity-cycle from its expiry.
    return frozenset({25, 75})


@dataclass(frozen=True)
class LotInterval:
    """Inclusive effective dates supported by a specific dated source.

    A daily bhavcopy observation establishes only its own date. For a
    multi-day interval the contract master evidence must explicitly support
    the entire validity range. source_as_of records the evidence date,
    rather than the later archival download date. No certification of the
    actual source follows merely from supplying this label.
    """

    key: ContractKey
    effective_from: date
    effective_through: date
    lot_size: int
    source_kind: str
    source_as_of: date
    source_ref: str

    def __post_init__(self):
        if not isinstance(self.key, ContractKey):
            raise ValueError("Exact contract key required")
        for field in ("effective_from", "effective_through", "source_as_of"):
            _date(getattr(self, field), field)
        if not self.source_as_of <= self.effective_from <= self.effective_through <= self.key.expiry:
            raise ValueError("Source must be dated no later than validity; validity cannot extend beyond expiry")
        if not isinstance(self.lot_size, Integral) or isinstance(self.lot_size, bool) or self.lot_size <= 0:
            raise ValueError("Lot size must be a documented positive integer")
        if not isinstance(self.source_kind, str) or self.source_kind not in SOURCES or not isinstance(self.source_ref, str) or not self.source_ref.strip():
            raise ValueError("Dated contract master or dated bhavcopy board-lot reference required")
        if self.source_kind == "dated_bhavcopy_board_lot" and not self.source_as_of == self.effective_from == self.effective_through:
            raise ValueError("A bhavcopy board lot establishes one observation date, not an interval")
        # Check every effective regime covered by an interval, including
        # transition boundaries that may lie between its endpoints.
        checkpoints = (self.effective_from, self.effective_through,
                       date(2022, 1, 1), date(2024, 4, 26),
                       date(2024, 11, 20), date(2024, 12, 31))
        for day in set(checkpoints):
            if self.effective_from <= day <= self.effective_through:
                candidates = circular_lot_candidates(self.key, day)
                if candidates is not None and self.lot_size not in candidates:
                    raise ValueError(f"Lot metadata contradicts dated NSE circular on {day.isoformat()}")


class LotResolver:
    """Fail closed for missing, overlapping, inconsistent or ambiguous lots."""

    def __init__(self, intervals):
        grouped = defaultdict(list)
        for item in intervals:
            if not isinstance(item, LotInterval):
                raise ValueError("Expected explicit LotInterval records")
            grouped[item.key].append(item)
        if not grouped:
            raise ValueError("No dated contract metadata supplied")
        self._intervals = {}
        self._starts = {}
        for key, items in grouped.items():
            items.sort(key=lambda x: x.effective_from)
            if any(b.effective_from <= a.effective_through for a, b in zip(items, items[1:])):
                raise ValueError(f"Overlapping lot evidence for {key.contract_id}")
            self._intervals[key] = tuple(items)
            self._starts[key] = tuple(item.effective_from for item in items)

    @classmethod
    def from_csv(cls, path):
        """Load a metadata-only table; no prices or annual inferred lots."""
        items = []
        with Path(path).open(encoding="utf-8-sig", newline="") as handle:
            rows = csv.DictReader(handle)
            if rows.fieldnames is None or len(rows.fieldnames) != len(CSV_FIELDS) or set(rows.fieldnames) != set(CSV_FIELDS):
                raise ValueError("Unexpected contract metadata CSV schema")
            for row in rows:
                try:
                    if None in row or any(v is None for v in row.values()):
                        raise ValueError("Malformed metadata row")
                    key = ContractKey(row["instrument"], _parse_date(row["expiry"]),
                                      row["strike"] or None, row["option_type"] or None)
                    items.append(LotInterval(
                        key, _parse_date(row["effective_from"]), _parse_date(row["effective_through"]),
                        int(row["lot_size"]), row["source_kind"], _parse_date(row["source_as_of"]),
                        row["source_ref"],
                    ))
                except (ValueError, TypeError) as exc:
                    raise ValueError(f"Invalid metadata CSV line {rows.line_num}: {exc}") from exc
        return cls(items)

    def resolve(self, key, day):
        if not isinstance(key, ContractKey):
            raise ValueError("Exact contract key required")
        _date(day, "Trade date")
        if day > key.expiry:
            raise ValueError("Trade date after actual expiry")
        entries = self._intervals.get(key, ())
        i = bisect_right(self._starts.get(key, ()), day) - 1
        if i < 0 or entries[i].effective_through < day:
            raise ValueError(f"No documented lot for {key.contract_id} on {day.isoformat()}")
        return entries[i]

    def lot_size(self, key, day):
        return self.resolve(key, day).lot_size

    def validate_path(self, key, days):
        """Return a constant documented lot over supplied known sessions.

        The caller must supply the known-session path. This is not calendar
        validation; the ledger separately rejects missing known sessions.
        Any lot amendment requires a dedicated position migration design.
        """
        days = tuple(days)
        if not days:
            raise ValueError("Empty holding path")
        if any(type(day) is not date for day in days) or any(b <= a for a, b in zip(days, days[1:])):
            raise ValueError("Holding dates must be increasing calendar dates")
        lots = {self.lot_size(key, day) for day in days}
        # An explicitly documented intervening amendment must not be hidden
        # by a sparse path with the same endpoint lot size.
        lots.update(item.lot_size for item in self._intervals.get(key, ())
                    if item.effective_from <= days[-1] and item.effective_through >= days[0])
        if len(lots) != 1:
            raise ValueError(f"Lot amendment during holding path for {key.contract_id}")
        return lots.pop()
