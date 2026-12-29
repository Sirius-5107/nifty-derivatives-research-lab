"""Synthetic hand calculations and boundary checks for the 2022–24 schedule."""

import sys
import unittest
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nifty_derivatives.historical_costs import HistoricalCosts, rates_on


class HistoricalCostsTests(unittest.TestCase):
    def test_rates_boundaries(self):
        for day, expected in (
            (date(2022, 1, 1), (0.00053, 0.000020, 0.0005, 0.0001, 1e-9, 1e-9)),
            (date(2023, 3, 31), (0.00053, 0.000020, 0.0005, 0.0001, 1e-9, 1e-9)),
            (date(2023, 4, 1), (0.00050, 0.000019, 0.000625, 0.000125, 0.000005, 0.000001)),
            (date(2024, 3, 31), (0.00050, 0.000019, 0.000625, 0.000125, 0.000005, 0.000001)),
            (date(2024, 4, 1), (0.000495, 0.0000188, 0.000625, 0.000125, 0.000005, 0.000001)),
            (date(2024, 9, 30), (0.000495, 0.0000188, 0.000625, 0.000125, 0.000005, 0.000001)),
            (date(2024, 10, 1), (0.0003503, 0.0000173, 0.001, 0.0002, 0.000005, 0.000001)),
            (date(2024, 12, 31), (0.0003503, 0.0000173, 0.001, 0.0002, 0.000005, 0.000001)),
        ):
            with self.subTest(day=day):
                r = rates_on(day)
                self.assertEqual((r.option_exchange, r.futures_exchange, r.option_stt,
                                  r.futures_stt, r.option_ipft, r.futures_ipft), expected)

    def test_option_buy_and_sell_distinct_tax_base(self):
        c = HistoricalCosts(option_slippage_bps=10.)
        for lots, side, stt, stamp, fee in (
            (1, "buy", 0., 0.15, 25.85217),
            (-1, "sell", 5., 0., 30.70217),
        ):
            b = c.breakdown(date(2024, 10, 1), "option", lots, 50, 100.)
            self.assertEqual(b.side, side)
            self.assertEqual(b.turnover, 5000.)
            self.assertEqual(b.brokerage, 20.)
            self.assertEqual(b.stt, stt)
            self.assertAlmostEqual(b.stamp_duty, stamp)
            self.assertAlmostEqual(b.exchange, 1.7515)
            self.assertAlmostEqual(b.sebi, .005)
            self.assertAlmostEqual(b.ipft, .025)
            self.assertAlmostEqual(b.gst, 3.92067)
            self.assertAlmostEqual(b.fee, fee)
            self.assertAlmostEqual(b.slippage, 5.)
            self.assertAlmostEqual(b.total, fee + 5.)
            self.assertEqual(c.quote_trade(date(2024, 10, 1), "option", lots, 50, 100.),
                             (b.fee, b.slippage, b.turnover))
            self.assertEqual(c.quote(date(2024, 10, 1), "option", lots, 50, 100.),
                             (b.fee, b.slippage, b.turnover))

    def test_futures_notional(self):
        c = HistoricalCosts(futures_slippage_bps=2.)
        day = date(2024, 10, 1)
        b = c.breakdown(day, "futures", -1, 50, 20000.)
        self.assertEqual(b.turnover, 1_000_000.)
        self.assertEqual(b.brokerage, 20.)
        self.assertAlmostEqual(b.stt, 200.)
        self.assertAlmostEqual(b.exchange, 17.3)
        self.assertAlmostEqual(b.sebi, 1.)
        self.assertAlmostEqual(b.ipft, 1.)
        self.assertAlmostEqual(b.gst, 7.074)
        self.assertAlmostEqual(b.fee, 246.374)
        self.assertAlmostEqual(b.total, 446.374)
        b = c.breakdown(day, "futures", 1, 50, 20000.)
        self.assertEqual(b.stt, 0.)
        self.assertAlmostEqual(b.stamp_duty, 20.)
        self.assertAlmostEqual(b.fee, 66.374)

    def test_sebi_gst_change_2022(self):
        c = HistoricalCosts()
        a = c.breakdown(date(2022, 7, 17), "futures", 1, 50, 18000.)
        b = c.breakdown(date(2022, 7, 18), "futures", 1, 50, 18000.)
        self.assertEqual(a.sebi, b.sebi)
        self.assertAlmostEqual(b.gst - a.gst, a.sebi * .18)
        self.assertAlmostEqual(b.fee - a.fee, a.sebi * .18)

    def test_actual_order_count_vs_lots(self):
        day = date(2023, 2, 1)
        c = HistoricalCosts()
        self.assertEqual(c.breakdown(day, "option", 3, 50, 100.).brokerage, 20.)
        self.assertEqual(c.breakdown(day, "option", 3, 50, 100., orders=2).brokerage, 40.)
        # Lot notional of 50*1000; one order costs min(45, 20), two orders
        # have the balanced integer split of two lots and one lot: 20+15.
        self.assertEqual(c.breakdown(day, "futures", 3, 50, 1000.).brokerage, 20.)
        self.assertAlmostEqual(c.breakdown(day, "futures", 3, 50, 1000., orders=2).brokerage, 35.)
        self.assertAlmostEqual(c.breakdown(day, "futures", 1, 50, 1000.).brokerage, 15.)
        self.assertEqual(c.quote_trade(day, "option", 0, 50, 100.), (0., 0., 0.))

    def test_out_of_scope_date_and_invalid_inputs_fail_closed(self):
        c = HistoricalCosts()
        for day in (date(2021, 12, 31), date(2025, 1, 1), "2024-01-01", datetime(2024, 1, 1)):
            with self.subTest(day=day), self.assertRaises(ValueError):
                c.quote(day, "option", 1, 50, 100.)
        day = date(2023, 1, 1)
        for instrument, lots, lot_size, mark, orders in (
            ("equity", 1, 50, 100., 1), ("option", 1.1, 50, 100., 1),
            ("option", True, 50, 100., 1), ("option", 1, 0, 100., 1),
            ("option", 1, True, 100., 1), ("option", 1, 50, 0., 1),
            ("option", 1, 50, float("inf"), 1), ("option", 1, 50, 100., 2),
            ("option", 1, 50, 100., 0), ("option", 1, 50, 100., True),
        ):
            with self.subTest(instrument=instrument, lots=lots, mark=mark), self.assertRaises(ValueError):
                c.quote(day, instrument, lots, lot_size, mark, orders=orders)
        for kwargs in ({"option_slippage_bps": float("nan")}, {"futures_slippage_bps": -1.},
                       {"option_brokerage_per_order": True}, {"futures_brokerage_cap": -5.}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                HistoricalCosts(**kwargs)


if __name__ == "__main__":
    unittest.main()
