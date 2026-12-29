"""Synthetic-only tests for Phase 7 feature diagnostics."""
import sys
import unittest
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from phase7_features import validate_dates, threshold, summary


class FeatureEconomicsTests(unittest.TestCase):
    def test_sealed_and_cross_period_guard(self):
        x = pd.DataFrame({'date':pd.to_datetime(['2021-12-20']),
                          'target_date':pd.to_datetime(['2022-01-03']),
                          'realized_variance_annual':[np.nan]})
        validate_dates(x)  # metadata only, outcome absent
        x['realized_variance_annual']=.01
        with self.assertRaises(ValueError):validate_dates(x)
        x['target_date']=pd.Timestamp('2025-01-03')
        x['realized_variance_annual']=np.nan
        with self.assertRaises(ValueError):validate_dates(x)

    def test_threshold_uses_absolute_origin_magnitude(self):
        self.assertAlmostEqual(threshold([-4,1,-2,3,np.nan]),3.25)
        self.assertIsNone(threshold([np.nan]))

    def test_summary_equal_date_missing_and_inactive(self):
        dates=pd.date_range('2022-01-03',periods=3,freq='7D')
        result=summary([dates[0],dates[0],dates[0],dates[1],dates[2]],
                       [1,3,9,-2,np.nan],[True,True,False,True,True],
                       [True]*5,dates)
        self.assertEqual(result['signal_rows'],4)
        self.assertEqual(result['evaluated_rows'],3)
        self.assertEqual(result['evaluated_dates'],2)
        self.assertAlmostEqual(result['equal_date']['mean'],0.)
        self.assertAlmostEqual(result['equal_row_diagnostic']['mean'],2/3)
        self.assertAlmostEqual(result['inactive_as_zero_equal_date']['mean'],-1/3)
        self.assertEqual(result['conditional_blocks']['4']['grid_length'],3)


if __name__=='__main__':unittest.main()
