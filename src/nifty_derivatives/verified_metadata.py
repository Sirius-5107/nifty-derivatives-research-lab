"""Phase 9A metadata-only adapter; no price, permission or final-test data IO.

Evidence rows are supplied by an independently reviewed custodian. An accepted
row is structurally consistent, not proof of source authenticity or licensing.
"""
from __future__ import annotations
from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
import csv
from pathlib import Path
from numbers import Integral

from .contract_metadata import ContractKey, LotInterval, LotResolver

START = date(2022, 1, 1)
END = date(2024, 12, 31)
CONTRACT_FIELDS = (
    "source_id", "instrument", "listed_expiry", "actual_expiry", "strike",
    "option_type", "effective_from", "effective_through", "lot_size", "tick_size",
    "source_kind", "source_as_of", "source_ref",
)
CALENDAR_FIELDS = ("date", "is_open", "source_ref")
# Independently corroborated special F&O sessions in Phase 0 documentation.
# A minimum cross-check, not an exhaustive exchange calendar.
SPECIAL_SESSIONS = frozenset(map(date.fromisoformat, [
    "2022-10-24", "2023-11-12", "2024-01-20", "2024-03-02", "2024-05-18", "2024-11-01",
]))

def _date(value, *, session=False):
    if type(value) is not date or (session and not START <= value <= END):
        raise ValueError("Expected date in exploratory 2022-24 scope" if session else "Expected calendar date")
    return value

def _parse_date(s):
    d = date.fromisoformat(s)
    if d.isoformat() != s:
        raise ValueError("Expected ISO date")
    return d

def _ref(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Explicit nonblank independent source reference required")
    return value.strip()

def _decimal_positive(value):
    try:
        d = Decimal(str(value))
    except InvalidOperation as e:
        raise ValueError("Invalid tick") from e
    if not d.is_finite() or d <= 0:
        raise ValueError("Positive finite tick required")
    return d

def _rows(path, fields):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None or len(reader.fieldnames) != len(fields) or set(reader.fieldnames) != set(fields):
            raise ValueError("Unexpected metadata CSV schema")
        for row in reader:
            if None in row or any(v is None for v in row.values()):
                raise ValueError(f"Malformed metadata CSV line {reader.line_num}")
            yield reader.line_num, row

@dataclass(frozen=True)
class ContractEvidence:
    """The original source ID and listed label are never silently remapped.

    Source validity is inclusive. A bhavcopy row can establish only its own
    date. Expiry amendments need separate, non-overlapping dated evidence.
    Actual expiry may extend beyond 2024 for contracts listed in 2024, but
    no trade-session evidence is accepted outside 2022-24.
    """
    source_id: str
    instrument: str
    listed_expiry: date
    actual_expiry: date
    strike: Decimal | str | float | int | None
    option_type: str | None
    effective_from: date
    effective_through: date
    lot_size: int
    tick_size: Decimal | str | float
    source_kind: str
    source_as_of: date
    source_ref: str

    def __post_init__(self):
        object.__setattr__(self, "source_id", _ref(self.source_id))
        object.__setattr__(self, "source_ref", _ref(self.source_ref))
        _date(self.listed_expiry)
        _date(self.actual_expiry)
        _date(self.effective_from, session=True)
        _date(self.effective_through, session=True)
        _date(self.source_as_of)
        key = self.key
        object.__setattr__(self, "strike", key.strike)
        object.__setattr__(self, "tick_size", _decimal_positive(self.tick_size))
        # Re-use the circular checks and point-in-time constraints in Phase 5.
        self.lot_interval

    @property
    def key(self):
        return ContractKey(self.instrument, self.actual_expiry, self.strike, self.option_type)

    @property
    def listed_key(self):
        return ContractKey(self.instrument, self.listed_expiry, self.strike, self.option_type)

    @property
    def lot_interval(self):
        return LotInterval(self.key, self.effective_from, self.effective_through,
                           self.lot_size, self.source_kind, self.source_as_of, self.source_ref)

    @property
    def expiry_differs(self):
        return self.listed_expiry != self.actual_expiry

@dataclass(frozen=True)
class ContractObservation:
    """Metadata key from a candidate row, not a market-price observation."""
    day: date
    listed_key: ContractKey
    source_id: str | None = None
    actual_expiry_claim: date | None = None
    lot_claim: int | None = None
    tick_claim: Decimal | str | float | None = None

    def __post_init__(self):
        _date(self.day, session=True)
        if not isinstance(self.listed_key, ContractKey):
            raise ValueError("Exact source-listed key required")
        if self.source_id is not None:
            _ref(self.source_id)
        if self.actual_expiry_claim is not None:
            _date(self.actual_expiry_claim)
        if self.lot_claim is not None and (not isinstance(self.lot_claim, Integral) or isinstance(self.lot_claim, bool) or self.lot_claim <= 0):
            raise ValueError("Positive integer lot claim required")
        if self.tick_claim is not None:
            object.__setattr__(self, "tick_claim", _decimal_positive(self.tick_claim))

class VerifiedContractMaster:
    """Resolve an exact listed contract to actual expiry and lot/tick evidence."""
    def __init__(self, evidence):
        entries = tuple(evidence)
        if not entries or any(not isinstance(r, ContractEvidence) for r in entries):
            raise ValueError("Require explicit ContractEvidence rows")
        grouped = defaultdict(list)
        source_ids = defaultdict(list)
        for r in entries:
            grouped[r.listed_key].append(r)
            source_ids[r.source_id].append(r)
        # A source ID and listing tuple cannot identify two contracts on a date.
        # LotResolver additionally rejects any overlapping canonical actual key.
        self._index = self._build(grouped, "listed contract")
        self._ids = self._build(source_ids, "source identifier")
        self.lot_resolver = LotResolver(r.lot_interval for r in entries)
        self.entries = entries

    @staticmethod
    def _build(grouped, label):
        result = {}
        for key, rows in grouped.items():
            ordered = sorted(rows, key=lambda r: r.effective_from)
            if any(b.effective_from <= a.effective_through for a, b in zip(ordered, ordered[1:])):
                raise ValueError(f"Overlapping {label} evidence for {key}")
            result[key] = (tuple(r.effective_from for r in ordered), tuple(ordered))
        return result

    @staticmethod
    def _lookup(index, key, day):
        starts, rows = index.get(key, ((), ()))
        i = bisect_right(starts, day) - 1
        return None if i < 0 or rows[i].effective_through < day else rows[i]

    @classmethod
    def from_csv(cls, path):
        evidence = []
        for line, row in _rows(path, CONTRACT_FIELDS):
            try:
                evidence.append(ContractEvidence(
                    row["source_id"], row["instrument"], _parse_date(row["listed_expiry"]),
                    _parse_date(row["actual_expiry"]), row["strike"] or None,
                    row["option_type"] or None, _parse_date(row["effective_from"]),
                    _parse_date(row["effective_through"]), int(row["lot_size"]),
                    row["tick_size"], row["source_kind"], _parse_date(row["source_as_of"]), row["source_ref"],
                ))
            except (ValueError, TypeError) as err:
                raise ValueError(f"Invalid contract metadata CSV line {line}: {err}") from err
        return cls(evidence)

    def resolve(self, instrument, listed_expiry, strike, option_type, day, source_id=None):
        obs = ContractObservation(day, ContractKey(instrument, listed_expiry, strike, option_type), source_id)
        matches = self._lookup(self._index, obs.listed_key, obs.day)
        if source_id is not None:
            by_id = self._lookup(self._ids, source_id.strip(), obs.day)
            if by_id is None:
                raise ValueError("Missing exact source-ID evidence")
            if matches != by_id:
                raise ValueError("Contradictory listed contract and source-ID evidence")
        if matches is None:
            raise ValueError("Missing exact listed-contract evidence")
        return matches

    def audit(self, observations):
        """Return all input keys, including unresolved/conflicting claims."""
        rows = []
        for obs in observations:
            if not isinstance(obs, ContractObservation):
                raise ValueError("Expected ContractObservation")
            key, day = obs.listed_key, obs.day
            row = {"date": day.isoformat(), "listed_contract_id": key.contract_id,
                   "source_id_claim": obs.source_id, "status": None, "reason": None,
                   "actual_contract_id": None, "listed_expiry": key.expiry.isoformat(),
                   "actual_expiry": None, "expiry_differs": None, "lot_size": None,
                   "tick_size": None, "source_ref": None}
            try:
                match = self.resolve(key.instrument, key.expiry, key.strike, key.option_type, day, obs.source_id)
            except ValueError as err:
                row.update(status="contradictory" if str(err).startswith("Contradictory") else "missing", reason=str(err))
            else:
                row.update(actual_contract_id=match.key.contract_id, actual_expiry=match.actual_expiry.isoformat(),
                           expiry_differs=match.expiry_differs, lot_size=int(match.lot_size), tick_size=str(match.tick_size),
                           source_ref=match.source_ref)
                differences = []
                if obs.actual_expiry_claim is not None and obs.actual_expiry_claim != match.actual_expiry:
                    differences.append("actual expiry")
                if obs.lot_claim is not None and obs.lot_claim != match.lot_size:
                    differences.append("lot size")
                if obs.tick_claim is not None and obs.tick_claim != match.tick_size:
                    differences.append("tick size")
                row.update(status="contradictory" if differences else "matched",
                           reason=", ".join(differences) if differences else None)
            rows.append(row)
        counts = {s: sum(r["status"] == s for r in rows) for s in ("matched", "missing", "contradictory")}
        return {"total": len(rows), **counts, "records": rows}


@dataclass(frozen=True)
class CalendarEvidence:
    day: date
    is_open: bool
    source_ref: str

    def __post_init__(self):
        _date(self.day, session=True)
        if type(self.is_open) is not bool:
            raise ValueError("Explicit boolean open/closed flag required")
        _ref(self.source_ref)

class VerifiedCalendar:
    """Complete daily calendar evidence over a declared contiguous range.

    A closed day is affirmative evidence, not merely absence of data. Half-
    days/weekends may be open. All independently verified open days survive
    reconciliation, including those missing from either or both price panels.
    """
    def __init__(self, evidence):
        items = tuple(evidence)
        if not items or any(not isinstance(r, CalendarEvidence) for r in items):
            raise ValueError("Require explicit CalendarEvidence rows")
        self.entries = tuple(sorted(items, key=lambda x: x.day))
        if any(b.day - a.day != timedelta(days=1) for a, b in zip(self.entries, self.entries[1:])):
            raise ValueError("Calendar missing or duplicate daily evidence")
        start, end = self.entries[0].day, self.entries[-1].day
        self._by_day = {r.day: r for r in self.entries}
        for special in SPECIAL_SESSIONS:
            if start <= special <= end and not self._by_day[special].is_open:
                raise ValueError(f"Calendar contradicts independently documented F&O session {special}")
        self.start, self.end = start, end
        self.sessions = tuple(r.day for r in self.entries if r.is_open)

    @classmethod
    def from_csv(cls, path):
        rows = []
        for line, row in _rows(path, CALENDAR_FIELDS):
            try:
                if row["is_open"] not in ("true", "false"):
                    raise ValueError("is_open must be lowercase true or false")
                rows.append(CalendarEvidence(_parse_date(row["date"]), row["is_open"] == "true", row["source_ref"]))
            except (ValueError, TypeError) as err:
                raise ValueError(f"Invalid calendar CSV line {line}: {err}") from err
        return cls(rows)

    def reconcile(self, option_dates, future_dates):
        """Audit date sets only; unexpected dates cannot expand authority."""
        options = {_date(d, session=True) for d in option_dates}
        futures = {_date(d, session=True) for d in future_dates}
        records = []
        for day in sorted(set(self._by_day) | options | futures):
            authority = self._by_day.get(day)
            opt, fut = day in options, day in futures
            if authority is None:
                status = "outside_authority"
            elif authority.is_open:
                status = ("complete" if opt and fut else "missing_both" if not opt and not fut else
                          "missing_options" if not opt else "missing_futures")
            else:
                status = "unexpected_observation" if opt or fut else "closed"
            records.append({"date": day.isoformat(), "is_open": authority.is_open if authority else None,
                            "option_present": opt, "future_present": fut, "status": status,
                            "source_ref": authority.source_ref if authority else None})
        statuses = ("complete", "missing_both", "missing_options", "missing_futures",
                    "unexpected_observation", "outside_authority", "closed")
        return {"expected_sessions": len(self.sessions),
                **{s: sum(r["status"] == s for r in records) for s in statuses},
                "records": records}
