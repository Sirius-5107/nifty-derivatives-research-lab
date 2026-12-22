"""Synthetic proof that missing sessions break continuity and no contracts mix."""
import sys
from pathlib import Path
import unittest
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from phase0_continuity import runs


class ContinuityTests(unittest.TestCase):
    def test_gap_and_contract_boundary(self):
        df=pd.DataFrame({"expiry":pd.Timestamp("2024-02-29"),"strike":[100,100,100,100,105],
                         "option_type":"CE","session_number":[1,2,4,5,5],
                         "date":pd.to_datetime(["2024-01-01","2024-01-02","2024-01-04","2024-01-05","2024-01-05"])})
        self.assertEqual(sorted(runs(df).length.tolist()),[1,2,2])


if __name__=="__main__":
    unittest.main()
