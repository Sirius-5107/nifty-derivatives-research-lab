"""Numerical and support-accounting checks using handcrafted fixtures only."""
import sys
import unittest
from pathlib import Path
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from nifty_derivatives.research_stats import moving_block_mean,price_comparison,variance_comparison

class ResearchStatsTests(unittest.TestCase):
    def test_constant_bootstrap_and_seed(self):
        x=np.full(40,2.0);a=moving_block_mean(x,4,repetitions=101);b=moving_block_mean(x,4,repetitions=101)
        self.assertEqual(a,b);self.assertEqual(a["ci95"],[2.,2.])
        self.assertEqual(a["observations"],40)
    def test_bootstrap_preserves_gaps_and_suppresses_sparse(self):
        x=np.r_[np.arange(10.),np.full(8,np.nan),np.arange(10.)]
        a=moving_block_mean(x,4,repetitions=101)
        self.assertEqual(a["observations"],20);self.assertEqual(a["grid_length"],28)
        self.assertEqual(a["status"],"sparse_descriptive")
        self.assertIsNone(moving_block_mean(x[:4],1)["ci95"])
        self.assertEqual(moving_block_mean(np.zeros(9),5)["status"],"insufficient_blocks")
    def test_price_equal_date_and_row_weight_diverge(self):
        f=pd.DataFrame({"date":["2022-01-05"]*3+["2022-07-01"],
                        "observed":[10,10,10,10],"a":[11,11,11,15],"b":[13,13,13,11]})
        a=price_comparison(f,"a","b",models=("a","b"))
        self.assertEqual(a["paired_dates"],2)
        self.assertAlmostEqual(a["row_weighted_model_mae"],2.)
        self.assertAlmostEqual(a["row_weighted_benchmark_mae"],2.5)
        self.assertAlmostEqual(a["mean_daily_delta"],1.)
        self.assertEqual(a["date_weighted_model_mae"],3.)
        self.assertEqual(a["blocks"]["1"]["grid_length"],3)
    def test_common_and_pairwise_coverage(self):
        f=pd.DataFrame({"date":["2022-01-05","2022-04-01","2022-07-01"],
                        "observed":[10,10,10],"a":[11,None,15],"b":[13,13,11],"c":[None,10,10]})
        p=price_comparison(f,"a","b",models=("a","b","c"))
        c=price_comparison(f,"a","b",scope="common",models=("a","b","c"))
        self.assertEqual(p["paired_targets"],2);self.assertEqual(c["paired_targets"],1)
        self.assertEqual(p["model_available"],2);self.assertEqual(c["model_available"],2)
        self.assertEqual(c["blocks"]["1"]["grid_length"],3)
    def test_qlike_alignment_and_gap(self):
        f=pd.DataFrame({"date":pd.date_range("2023-01-01",periods=3),
                        "next_squared_return":[4.,np.nan,1.],"x":[4.,2.,1.],"ewma94":[2.,1.,2.],"y":[1.,2.,np.nan],
                        "common_validation":[True,False,False]})
        p=variance_comparison(f,"x",scope="pairwise",models=("x","ewma94","y"),blocks=(1,))
        c=variance_comparison(f,"x",scope="common",models=("x","ewma94","y"),blocks=(1,))
        expected=((np.log(4)+1)-(np.log(2)+2)+(1)-(np.log(2)+.5))/2
        self.assertAlmostEqual(p["mean_paired_delta"],expected)
        self.assertEqual(p["paired_sessions"],2);self.assertEqual(p["blocks"]["1"]["grid_length"],3)
        self.assertEqual(c["paired_sessions"],1)
    def test_no_final_year(self):
        f=pd.DataFrame({"date":["2025-01-01"],"observed":[10],"a":[11],"b":[12]})
        with self.assertRaises(ValueError):price_comparison(f,"a","b")

if __name__=="__main__":unittest.main()
