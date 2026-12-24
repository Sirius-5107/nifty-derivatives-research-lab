"""Synthetic local-volatility acceptance tests; no historical input."""
import sys
import unittest
from pathlib import Path
import numpy as np
from scipy.special import ndtr
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/'src'))
from nifty_derivatives.svi import SSVI
from nifty_derivatives.surface_extensions import ExtendedSSVI,PowerSSVI
from nifty_derivatives.local_vol import dupire_local_variance,forward_calls,backward_call_grid
from nifty_derivatives.diagnostics import butterfly_factor
from nifty_derivatives.black import black76


class LocalVolTests(unittest.TestCase):
    def setUp(self):
        self.ts=(.05,.25,.5); self.flat=SSVI(self.ts,(.002,.01,.02),0.,0.)
        self.skew=SSVI(self.ts,(.003,.016,.033),-.5,.5)
        self.extended=ExtendedSSVI(self.ts,(.004,.018,.032),(.025,.06,.08),(.015,.035,.05))
        self.power=PowerSSVI(self.ts,(.003,.016,.033),-.5,.5,.25)

    def test_dupire_flat_and_short_end(self):
        k=np.linspace(-1,1,101)
        for t in (.001,.04,.05,.12,.25,.5):
            np.testing.assert_allclose(dupire_local_variance(self.flat,k,t),.04,atol=1e-14)
        for model in (self.skew,self.extended,self.power):
            # Fixed-shape short-end continuation: w(t,k)=t/first*w(first,k).
            w,dw,ddw=model.derivatives(k,model.maturities[0]); fraction=.02/.05
            g=butterfly_factor(k,fraction*w,fraction*dw,fraction*ddw)
            np.testing.assert_allclose(dupire_local_variance(model,k,.02),w/.05/g,atol=1e-12)

    def test_analytic_calendar_derivative(self):
        k=np.linspace(-.6,.6,101); h=1e-6
        for model in (self.skew,self.extended,self.power):
            for t in (.12,.37):
                numerical=(model.total_variance(k,t+h)-model.total_variance(k,t-h))/(2*h)
                g=butterfly_factor(k,*model.derivatives(k,t))
                np.testing.assert_allclose(dupire_local_variance(model,k,t),numerical/g,atol=1e-9,rtol=1e-8)
            # Deliberate right-side convention at interior knots, left at final.
            for t,direction in ((.05,1),(.25,1),(.5,-1)):
                num=(model.total_variance(k,t+direction*h)-model.total_variance(k,t))/(direction*h)
                g=butterfly_factor(k,*model.derivatives(k,t))
                np.testing.assert_allclose(dupire_local_variance(model,k,t),num/g,atol=2e-6,rtol=2e-5)

    def test_forward_grid_refines_to_surface(self):
        strikes=np.array([80.,90.,100.,110.,120.]); T=.25
        for model in (self.flat,self.skew,self.extended,self.power):
            exact=black76(100.,strikes,T,np.sqrt(model.total_variance(np.log(strikes/100),T)/T),1.,'CE')
            coarse=forward_calls(model,T,strikes,n_space=201,n_time=80,log_bound=1.8)
            fine=forward_calls(model,T,strikes,n_space=801,n_time=320,log_bound=1.8)
            self.assertLess(float(abs(fine-exact).max()),.002)
            self.assertLess(float(abs(fine-exact).mean()),float(abs(coarse-exact).mean())/5)

    def test_backward_black_price_delta(self):
        T=.25; grid=backward_call_grid(self.flat,T,100.,n_space=801,n_time=320,log_bound=1.8,hedge_times=[.071,.17])
        S=np.array([90.,100.,110.]); t=.071; remaining=T-t
        exact=black76(S,100.,remaining,.2,1.,'CE')
        np.testing.assert_allclose(grid.price(t,S),exact,atol=.002)
        expected=ndtr((np.log(S/100.)+.5*.04*remaining)/(.2*np.sqrt(remaining)))
        np.testing.assert_allclose(grid.delta(t,S),expected,atol=.0004)
        np.testing.assert_array_equal(grid.price(T,[80.,100.,120.]),[0.,0.,20.])
        np.testing.assert_array_equal(grid.delta(T,[80.,120.]),[0.,1.])
        with self.assertRaises(ValueError): grid.delta(T,100.)

    def test_backward_consistency_with_forward_surface(self):
        for model in (self.skew,self.extended,self.power):
            T=.25
            for K in (90.,100.,110.):
                grid=backward_call_grid(model,T,K,n_space=801,n_time=320,log_bound=1.8)
                forward=forward_calls(model,T,K,n_space=801,n_time=320,log_bound=1.8)
                truth=black76(100.,K,T,np.sqrt(model.total_variance(np.log(K/100),T)/T),1.,'CE')
                self.assertLess(abs(grid.price(0.,100.)-truth),.002)
                self.assertLess(abs(grid.price(0.,100.)-forward),.002)

    def test_domain_failures(self):
        for t in (0.,-.1,.51):
            with self.assertRaises(ValueError): dupire_local_variance(self.flat,0.,t)
        with self.assertRaises(ValueError): dupire_local_variance(self.flat,np.nan,.1)
        with self.assertRaises(TypeError): dupire_local_variance(object(),0.,.1)
        with self.assertRaises(ValueError): forward_calls(self.flat,.25,1.)
        with self.assertRaises(ValueError): forward_calls(self.flat,.25,100.,n_space=100)
        grid=backward_call_grid(self.flat,.25,100.,hedge_times=[.1])
        with self.assertRaises(ValueError): grid.delta(.100123,100.)
        with self.assertRaises(ValueError): grid.price(.1,1000.)
        with self.assertRaises(ValueError): backward_call_grid(self.flat,.25,100.,hedge_times=[.3])


if __name__=='__main__': unittest.main()
