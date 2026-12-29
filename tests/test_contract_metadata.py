import csv
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from nifty_derivatives.contract_metadata import (
    CSV_FIELDS, ContractKey, LotInterval, LotResolver, circular_lot_candidates,
)


D = date.fromisoformat
FUTURE = ContractKey("FUTIDX", D("2024-05-30"))
CALL = ContractKey("OPTIDX", D("2024-05-30"), 22000, "CE")
PUT = ContractKey("OPTIDX", D("2024-05-30"), 22000, "PE")


def master(key=FUTURE, start="2024-04-26", end="2024-05-30", lots=25, ref="fixture-master"):
    return LotInterval(key, D(start), D(end), lots, "dated_contract_master", D(start), ref)


class ContractKeyTests(unittest.TestCase):
    def test_id_exact_option_and_future(self):
        self.assertEqual(CALL.contract_id, "NIFTY:OPTIDX:2024-05-30:22000:CE")
        self.assertEqual(FUTURE.contract_id, "NIFTY:FUTIDX:2024-05-30")
        self.assertEqual(CALL, ContractKey("OPTIDX", CALL.expiry, "22000.00", "CE"))
        self.assertNotEqual(CALL, PUT)

    def test_invalid_keys(self):
        for args in [("FUTIDX", FUTURE.expiry, 0, "CE"), ("OPTIDX", CALL.expiry, 0, "CE"),
                     ("OPTIDX", CALL.expiry, "NaN", "PE"), ("OPTIDX", CALL.expiry, 100, "C"),
                     ("FUTSTK", FUTURE.expiry), ("FUTIDX", "2024-05-30")]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                ContractKey(*args)


class LotResolverTests(unittest.TestCase):
    def test_circular_bands_trade_date_not_expiry(self):
        self.assertEqual(circular_lot_candidates(FUTURE, D("2024-04-25")), {50})
        self.assertEqual(circular_lot_candidates(FUTURE, D("2024-04-26")), {25})
        dec = ContractKey("FUTIDX", D("2024-12-26"))
        mar = ContractKey("OPTIDX", D("2025-03-27"), 100, "PE")
        self.assertEqual(circular_lot_candidates(dec, D("2024-11-20")), {25})
        self.assertEqual(circular_lot_candidates(mar, D("2024-11-20")), {25, 75})
        self.assertIsNone(circular_lot_candidates(mar, D("2025-01-01")))

    def test_exact_lookup_and_inclusive_bounds(self):
        r = LotResolver([master()])
        self.assertEqual(r.resolve(FUTURE, D("2024-04-26")), master())
        self.assertEqual(r.lot_size(FUTURE, D("2024-05-30")), 25)
        for key, day in ((FUTURE, D("2024-04-25")), (CALL, D("2024-05-01")),
                         (FUTURE, D("2024-05-31"))):
            with self.assertRaises(ValueError):
                r.lot_size(key, day)

    def test_identical_expiry_is_not_shared_across_strikes_or_sides(self):
        r = LotResolver([master(CALL)])
        for wrong in [PUT, ContractKey("OPTIDX", CALL.expiry, 22050, "CE"), FUTURE]:
            with self.assertRaises(ValueError):
                r.resolve(wrong, D("2024-05-01"))

    def test_no_annual_lot_fallback(self):
        with self.assertRaises(ValueError):
            LotResolver([])
        r = LotResolver([master()])
        missing = ContractKey("FUTIDX", D("2024-06-27"))
        self.assertEqual(circular_lot_candidates(missing, D("2024-05-01")), {25})
        with self.assertRaisesRegex(ValueError, "No documented lot"):
            r.lot_size(missing, D("2024-05-01"))

    def test_invalid_lot_evidence(self):
        for kw in [{"lots": 25.0}, {"lots": True}, {"lots": 0}, {"ref": " "},
                   {"start": "2024-04-20", "lots": 25}, {"end": "2024-05-31"},
                   {"start": "2024-05-29", "end": "2024-05-28"}]:
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                master(**kw)
        with self.assertRaises(ValueError):
            LotInterval(FUTURE, D("2024-04-26"), D("2024-05-01"), 25,
                        "inferred_annual_constant", D("2024-04-26"), "fixture")
        with self.assertRaises(ValueError):
            LotInterval(FUTURE, D("2024-04-26"), D("2024-05-01"), 25,
                        "dated_contract_master", D("2024-04-27"), "fixture")

    def test_board_lot_only_its_own_observation_date(self):
        row = LotInterval(FUTURE, D("2024-05-01"), D("2024-05-01"),
                          25, "dated_bhavcopy_board_lot", D("2024-05-01"), "fixture-bhavcopy")
        r = LotResolver([row])
        self.assertEqual(r.lot_size(FUTURE, D("2024-05-01")), 25)
        with self.assertRaises(ValueError):
            r.lot_size(FUTURE, D("2024-05-02"))
        with self.assertRaises(ValueError):
            LotInterval(FUTURE, D("2024-05-01"), D("2024-05-02"),
                        25, "dated_bhavcopy_board_lot", D("2024-05-01"), "fixture-bhavcopy")

    def test_overlap_rejected_even_same_lot(self):
        with self.assertRaisesRegex(ValueError, "Overlapping"):
            LotResolver([master(), master(start="2024-05-01")])

    def test_contiguous_distinct_intervals_path(self):
        r = LotResolver([master(end="2024-05-01"), master(start="2024-05-02")])
        self.assertEqual(r.validate_path(FUTURE, [D("2024-05-01"), D("2024-05-02")]), 25)
        for days in [[], [D("2024-05-02"), D("2024-05-01")], [D("2024-05-01"), D("2024-05-01")]]:
            with self.assertRaises(ValueError):
                r.validate_path(FUTURE, days)

    def test_holding_across_april_amendment_rejected(self):
        r = LotResolver([master(start="2024-04-25", end="2024-04-25", lots=50), master()])
        with self.assertRaisesRegex(ValueError, "Lot amendment"):
            r.validate_path(FUTURE, [D("2024-04-25"), D("2024-04-26")])

    def test_holding_missing_session_evidence_rejected(self):
        r = LotResolver([master(end="2024-05-01"), master(start="2024-05-03")])
        with self.assertRaisesRegex(ValueError, "No documented lot"):
            r.validate_path(FUTURE, [D("2024-05-01"), D("2024-05-02"), D("2024-05-03")])

    def test_csv_roundtrip_and_schema_guard(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "lots.csv"
            with path.open("w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(CSV_FIELDS)
                writer.writerow(["FUTIDX", "2024-05-30", "", "", "2024-04-26", "2024-05-30", "25", "dated_contract_master", "2024-04-26", "fixture"])
            r = LotResolver.from_csv(path)
            self.assertEqual(r.lot_size(FUTURE, D("2024-04-26")), 25)
            with path.open("w", encoding="utf-8") as f:
                f.write("date,lot_size,price\n2024-04-26,25,100\n")
            with self.assertRaisesRegex(ValueError, "schema"):
                LotResolver.from_csv(path)

    def test_csv_source_required(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "lots.csv"
            with path.open("w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(CSV_FIELDS)
                writer.writerow(["FUTIDX", "2024-05-30", "", "", "2024-04-26", "2024-05-30", "25", "dated_contract_master", "2024-04-26", ""])
            with self.assertRaisesRegex(ValueError, "CSV line 2"):
                LotResolver.from_csv(path)


if __name__ == "__main__":
    unittest.main()
