"""Offline tests of the Phase 0 diagnostic logic; all inputs are synthetic."""
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from phase0_rates import daily_rates, maturity_zero_rate
from phase0_options import eligibility


class Phase0Tests(unittest.TestCase):
    def test_rate_availability_and_age(self):
        rows = [{"tenor_days": t, "auction_date": pd.Timestamp("2024-01-01"),
                 "available_date": pd.Timestamp("2024-01-09"),
                 "cutoff_yield_pct": 7., "zero_rate_cc": .068}
                for t in (91, 182, 364)]
        daily = daily_rates(pd.DataFrame(rows), "2024-01-08", "2024-01-30")
        by_date = daily[daily.tenor_days == 91].set_index("date")
        self.assertTrue(by_date.loc["2024-01-08", "stale"])
        self.assertFalse(by_date.loc["2024-01-09", "stale"])
        self.assertFalse(by_date.loc["2024-01-29", "stale"])
        self.assertTrue(by_date.loc["2024-01-30", "stale"])
        self.assertTrue(np.isnan(by_date.loc["2024-01-30", "zero_rate_cc"]))

    def test_interpolation_and_bounds(self):
        rates = {91: .05, 182: .06, 364: .07}
        self.assertAlmostEqual(maturity_zero_rate(30, rates), .05)
        self.assertAlmostEqual(maturity_zero_rate(182, rates), .06)
        self.assertAlmostEqual(maturity_zero_rate(136.5, rates), (.05*91 + .06*182)/273)
        self.assertTrue(np.isnan(maturity_zero_rate(365, rates)))
        self.assertTrue(np.isnan(maturity_zero_rate(100, {91: .05})))

    def test_option_mark_screen(self):
        base = dict(underlying="NIFTY", option_type="CE", strike=20000.,
                    date=pd.Timestamp("2024-01-01"), expiry=pd.Timestamp("2024-01-04"),
                    open=120., high=130., low=100., close=110., volume=5)
        rows = [base, dict(base, volume=0), dict(base, close=150.),
                dict(base, expiry=base["date"]), dict(base, strike=-1.)]
        self.assertEqual(eligibility(pd.DataFrame(rows)).tolist(),
                         [True, False, False, False, False])


if __name__ == "__main__":
    unittest.main()
