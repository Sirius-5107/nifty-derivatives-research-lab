"""Tests of descriptive stress-bucket alignment and holdout guard."""
import sys,unittest
from pathlib import Path
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/"scripts"))
from phase4_stress import stress,group_metrics,MODELS

class StressTests(unittest.TestCase):
    def fixture(self):
        rows=[]
        for d,p in [("2022-01-03",10.),("2022-01-04",20.)]:
            row={"date":d,"period":"validation","T":30/365,"k":.03,"kind":"CE","OTM":True,"forward_source":"training_parity","observed":p}
            row.update({m:p+1 for m in MODELS});rows.append(row)
        rows[1]["bates"]=np.nan
        return pd.DataFrame(rows)
    def test_common_denominator(self):
        g=group_metrics(self.fixture())
        self.assertEqual(g["common_targets"],1)
        self.assertEqual(g["models"]["atm"]["available"],2)
        self.assertEqual(g["models"]["atm"]["common_mae"],1.)
    def test_missing_state_and_final_guard(self):
        x=self.fixture();v=pd.DataFrame({"date":pd.to_datetime(["2022-01-03"]),"volatility_state":["lower"]})
        r=stress(x,v)
        self.assertEqual(r["volatility_state"]["unavailable"]["targets"],1)
        self.assertEqual(r["volatility_state"]["unavailable"]["common_targets"],0)
        x.loc[1,"date"]="2025-01-02"
        with self.assertRaises(ValueError):stress(x,v)
if __name__=="__main__":unittest.main()
