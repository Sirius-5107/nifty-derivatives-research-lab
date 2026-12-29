"""Synthetic metadata fixtures; no actual exchange rows or price data."""
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import csv
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nifty_derivatives.contract_metadata import ContractKey
from nifty_derivatives.verified_metadata import (
    CONTRACT_FIELDS, CALENDAR_FIELDS, CalendarEvidence, ContractEvidence,
    ContractObservation, VerifiedCalendar, VerifiedContractMaster,
)
D = date.fromisoformat

def contract(**overrides):
    data = dict(source_id="fixture-1", instrument="OPTIDX", listed_expiry=D("2024-04-11"),
                actual_expiry=D("2024-04-10"), strike="22000", option_type="CE",
                effective_from=D("2024-04-01"), effective_through=D("2024-04-10"),
                lot_size=50, tick_size=".05", source_kind="dated_contract_master",
                source_as_of=D("2024-04-01"), source_ref="synthetic-fixture")
    return ContractEvidence(**(data | overrides))

class ContractMasterTests(unittest.TestCase):
    def test_verified_label_resolution_and_lot(self):
        r = contract()
        m = VerifiedContractMaster([r])
        match = m.resolve("OPTIDX", r.listed_expiry, 22000, "CE", D("2024-04-09"), "fixture-1")
        self.assertEqual(match.key.expiry, D("2024-04-10"))
        self.assertTrue(match.expiry_differs)
        self.assertEqual(m.lot_resolver.lot_size(match.key, D("2024-04-09")), 50)
        self.assertEqual(str(match.tick_size), "0.05")
        # Actual expiry is not silently treated as listed source label
        with self.assertRaisesRegex(ValueError, "Missing"):
            m.resolve("OPTIDX", r.actual_expiry, 22000, "CE", D("2024-04-09"))

    def test_exact_scope_and_conflicts(self):
        r = contract()
        m = VerifiedContractMaster([r])
        report = m.audit([
            ContractObservation(D("2024-04-05"), r.listed_key, "fixture-1"),
            ContractObservation(D("2024-04-05"), r.listed_key, lot_claim=25),
            ContractObservation(D("2024-04-05"), r.listed_key, tick_claim=".1", actual_expiry_claim=r.listed_expiry),
            ContractObservation(D("2024-04-11"), r.listed_key),
            ContractObservation(D("2024-04-05"), ContractKey("OPTIDX", r.listed_expiry, 22000, "PE")),
            ContractObservation(D("2024-04-05"), r.listed_key, "not-known"),
            ContractObservation(D("2024-04-05"), ContractKey("OPTIDX", r.listed_expiry, 22100, "CE"), "fixture-1"),
        ])
        self.assertEqual((report["total"], report["matched"], report["contradictory"], report["missing"]), (7, 1, 3, 3))
        self.assertEqual(report["records"][2]["reason"], "actual expiry, tick size")
        self.assertEqual(report["records"][1]["source_ref"], r.source_ref)

    def test_overlap_listed_source_and_canonical_id(self):
        r = contract()
        for duplicate in (
            contract(source_id="other"),
            contract(strike="22100"),
            contract(source_id="other", listed_expiry=D("2024-04-12")),
        ):
            with self.subTest(duplicate=duplicate), self.assertRaisesRegex(ValueError, "Overlapping"):
                VerifiedContractMaster([r, duplicate])

    def test_dated_amendment_requires_nonoverlap(self):
        a = contract(effective_through=D("2024-04-05"))
        b = contract(actual_expiry=D("2024-04-09"), effective_from=D("2024-04-06"),
                     effective_through=D("2024-04-09"), source_as_of=D("2024-04-06"))
        m = VerifiedContractMaster([a, b])
        self.assertEqual(m.resolve("OPTIDX", a.listed_expiry, 22000, "CE", D("2024-04-05")).actual_expiry, a.actual_expiry)
        self.assertEqual(m.resolve("OPTIDX", b.listed_expiry, 22000, "CE", D("2024-04-06")).actual_expiry, b.actual_expiry)
        with self.assertRaises(ValueError):
            m.lot_resolver.validate_path(a.key, [D("2024-04-05"), D("2024-04-06")])

    def test_reject_bad_metadata_and_sealed_session(self):
        bad = [
            {"source_ref": ""}, {"source_id": ""},
            {"tick_size": "0"}, {"tick_size": "nan"},
            {"lot_size": 25}, {"source_as_of": D("2024-04-02")},
            {"effective_through": D("2024-04-11")},
            {"source_kind": "guessed"}, {"source_kind": "dated_bhavcopy_board_lot"},
            {"effective_from": D("2025-01-01")},
        ]
        for changes in bad:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                contract(**changes)

    def test_csv_exact_keys(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "contracts.csv"
            with path.open("w", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                w.writerow(CONTRACT_FIELDS)
                w.writerow(["fixture-f",
                            "FUTIDX","2024-05-30","2024-05-30","","",
                            "2024-05-01","2024-05-30","25","0.05","dated_contract_master",
                            "2024-05-01","synthetic-fixture"])
            m = VerifiedContractMaster.from_csv(path)
            match = m.resolve("FUTIDX",D("2024-05-30"),None,None,D("2024-05-02"))
            self.assertEqual(match.key.contract_id,"NIFTY:FUTIDX:2024-05-30")
            path.write_text("date,price\n2024-05-01,5\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                VerifiedContractMaster.from_csv(path)

class CalendarTests(unittest.TestCase):
    def rows(self):
        return [CalendarEvidence(D(d), flag, "synthetic fixture") for d,flag in [
            ("2024-01-19",True), ("2024-01-20",True), ("2024-01-21",False),
            ("2024-01-22",False), ("2024-01-23",True), ("2024-01-24",True),
        ]]

    def test_weekend_and_missing_sessions_preserved(self):
        c = VerifiedCalendar(self.rows())
        self.assertEqual(c.sessions, tuple(map(D, ["2024-01-19","2024-01-20","2024-01-23","2024-01-24"])))
        report = c.reconcile(map(D, ["2024-01-19","2024-01-23","2024-01-22"]), map(D, ["2024-01-19","2024-01-24","2024-01-25"]))
        self.assertEqual({k:report[k] for k in ("complete","missing_both","missing_options","missing_futures","unexpected_observation","outside_authority","closed")},
                         dict(complete=1,missing_both=1,missing_options=1,missing_futures=1,unexpected_observation=1,outside_authority=1,closed=1))
        self.assertEqual(report["expected_sessions"],4)
        self.assertEqual(c.sessions[1],D("2024-01-20"))

    def test_calendar_gap_duplicate_special_date_and_sealed(self):
        rows = self.rows()
        for bad in (rows[:2]+rows[3:], rows+[rows[0]], rows[:1]+[CalendarEvidence(D("2024-01-20"),False,"fixture")]+rows[2:]):
            with self.assertRaises(ValueError):
                VerifiedCalendar(bad)
        with self.assertRaises(ValueError):
            CalendarEvidence(D("2025-01-01"), True, "fixture")
        with self.assertRaises(ValueError):
            VerifiedCalendar(rows).reconcile([D("2025-01-01")],[])

    def test_calendar_csv_requires_every_day_not_weekday_assumption(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"cal.csv"
            with path.open("w", encoding="utf-8", newline="") as f:
                w = csv.writer(f); w.writerow(CALENDAR_FIELDS)
                for row in self.rows():
                    w.writerow([row.day.isoformat(),str(row.is_open).lower(),row.source_ref])
            self.assertEqual(VerifiedCalendar.from_csv(path).sessions,VerifiedCalendar(self.rows()).sessions)
            path.write_text("date,is_open,source_ref\n2024-01-19,1,fixture\n",encoding="utf-8")
            with self.assertRaises(ValueError):
                VerifiedCalendar.from_csv(path)

if __name__ == "__main__":
    unittest.main()
