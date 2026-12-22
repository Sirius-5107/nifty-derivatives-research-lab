"""Synthetic-only mark diagnostics tests."""
import sys
from pathlib import Path
import unittest
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from phase0_mark_consistency import shape_diagnostics, parity_forwards


class MarkTests(unittest.TestCase):
    def test_convex_call_irregular_spacing(self):
        self.assertEqual(shape_diagnostics([90, 100, 120], [20, 12, 4], "CE"), (0, 2, 0, 1))
        self.assertEqual(shape_diagnostics([90, 100, 120], [20, 19, 4], "CE"), (0, 2, 1, 1))
    def test_monotonic_put(self):
        self.assertEqual(shape_diagnostics([90,100,110], [3,2,7], "PE"), (1,2,0,1))
    def test_parity(self):
        strike = np.array([90,100,110])
        put = np.array([2.,5.,12.])
        call = put + .98*(105-strike)
        np.testing.assert_allclose(parity_forwards(strike, call, put, .98), 105)
    def test_invalid_strikes(self):
        with self.assertRaises(ValueError):
            shape_diagnostics([90,90], [20,19], "CE")

if __name__ == "__main__":
    unittest.main()
