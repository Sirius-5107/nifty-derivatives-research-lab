import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import pandas as pd
from nifty_derivatives.predictive_audit import weekly_grid,validate_observation_dates,eligibility_grid

class CalendarTests(unittest.TestCase):
    def setUp(self):self.d=pd.DatetimeIndex(['2021-12-27','2021-12-28','2021-12-30','2022-01-03','2022-01-04','2022-01-10'])
    def test_first_session_no_replacement(self):
        self.assertEqual(list(weekly_grid(self.d)),[self.d[0],self.d[3],self.d[5]])
        with self.assertRaisesRegex(ValueError,'outside weekly'):validate_observation_dates(pd.DataFrame({'date':[self.d[1]],'target_date':[self.d[2]]}),self.d,1)
    def test_horizon_and_cross_split(self):
        x=validate_observation_dates(pd.DataFrame({'date':[self.d[0]],'target_date':[self.d[3]]}),self.d,3)
        self.assertTrue(x.crosses_split.iloc[0])
        with self.assertRaisesRegex(ValueError,'Wrong target'):validate_observation_dates(pd.DataFrame({'date':[self.d[0]],'target_date':[self.d[3]]}),self.d,2)
    def test_coverage_keeps_holes(self):
        f=eligibility_grid(self.d,{'a':[self.d[0],self.d[3]],'b':[self.d[3]]})
        self.assertEqual(f.all_families.tolist(),[False,True,False]);self.assertEqual(len(f),3)
    def test_sealed_year(self):
        with self.assertRaisesRegex(ValueError,'sealed'):weekly_grid(pd.DatetimeIndex(['2025-01-01']))
