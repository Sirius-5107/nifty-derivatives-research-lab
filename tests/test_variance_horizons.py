"""Analytic and causal checks for multi-session variance forecasts."""
import sys
import unittest
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from nifty_derivatives.variance import Garch,LogSV,forecast_horizon,future_realized,kalman_logsv,particle_logsv

class HorizonTests(unittest.TestCase):
    def setUp(self):
        self.r=np.random.default_rng(42).normal(0,.01,90)
        self.g=Garch(.000002,.1,.88,.0001)
        self.s=LogSV(np.log(.0001),.95,.16)
    def test_garch_analytic_average(self):
        v=self.g.forecast(self.r);p,_=forecast_horizon(self.r,.0001,self.g,self.s,h=5)
        lr=self.g.omega/(1-self.g.alpha-self.g.beta)
        np.testing.assert_allclose(p["garch11"],lr+(v-lr)*np.mean((self.g.alpha+self.g.beta)**np.arange(5)),rtol=1e-14)
    def test_prefix_and_gap(self):
        r=self.r.copy();r[40]=np.nan
        a,_=forecast_horizon(r,.0001,self.g,self.s,h=20)
        b,_=forecast_horizon(r[:65],.0001,self.g,self.s,h=20)
        for name in a:
            np.testing.assert_allclose(a[name][:65],b[name],equal_nan=True)
            self.assertTrue(np.isnan(a[name][40]))
    def test_stationary_independent_state(self):
        s=LogSV(-9.,0.,.2)
        expected=np.exp(s.mean+s.innovation**2/2)
        for h in (1,5,20):
            q=kalman_logsv(self.r,s,h=h);p,_=particle_logsv(self.r,s,h=h)
            np.testing.assert_allclose(q,expected)
            np.testing.assert_allclose(p,expected)
    def test_realized_alignment(self):
        r=np.array([1.,2.,3.,4.,np.nan,6.])
        np.testing.assert_allclose(future_realized(r,2),[6.5,12.5,np.nan,np.nan,np.nan,np.nan],equal_nan=True)
        with self.assertRaises(ValueError):future_realized(r,0)

if __name__=="__main__":unittest.main()
