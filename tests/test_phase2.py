"""Synthetic-only surface contracts, constraints and calibration checks."""
import sys
import unittest
from pathlib import Path
import numpy as np
from scipy.integrate import quad

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from nifty_derivatives import Mark, RawSVI, SSVI, black76, fit_svi, fit_ssvi, strike_split
from nifty_derivatives.diagnostics import butterfly_factor, log_moneyness_density, calendar_check, check_strike_shape


def fixture(T,truth):
    F=100+T; D=np.exp(-.06*T)
    marks=tuple(Mark(F*np.exp(k),kind,black76(F,F*np.exp(k),T,np.sqrt(truth.total_variance(k,T)/T),D,kind))
                for k in np.linspace(-.3,.3,31) for kind in ("CE","PE"))
    return T,F,D,marks


class SurfaceTests(unittest.TestCase):
    def setUp(self):
        self.truth=SSVI((.1,.3,1.),(.012,.03,.08),-.6,.8)

    def test_raw_slice_and_derivatives(self):
        raw=RawSVI(.02,.09,-.4,.03,.2)
        k=np.linspace(-1,1,41); h=1e-4
        w,dw,ddw=raw.derivatives(k)
        np.testing.assert_allclose(dw,(raw.total_variance(k+h)-raw.total_variance(k-h))/(2*h),atol=1e-8)
        np.testing.assert_allclose(ddw,(raw.total_variance(k+h)-2*w+raw.total_variance(k-h))/h**2,atol=1e-7)
        for bad in [(-1,.1,0,0,.2),(.1,-1,0,0,.2),(.1,.1,1,0,.2)]:
            with self.assertRaises(ValueError): RawSVI(*bad)

    def test_ssvi_raw_equivalence(self):
        T=.3; theta=self.truth.theta_at(T); rho=self.truth.rho
        phi=self.truth.eta/np.sqrt(theta*(1+theta))
        raw=RawSVI(theta*(1-rho*rho)/2,theta*phi/2,rho,-rho/phi,np.sqrt(1-rho*rho)/phi)
        x=np.linspace(-3,3,301)
        for a,b in zip(raw.derivatives(x),self.truth.derivatives(x,T)):
            np.testing.assert_allclose(a,b,atol=1e-12)
        self.assertAlmostEqual(self.truth.total_variance(0,T),theta)

    def test_analytic_bound_and_calendar_on_wide_grid(self):
        k=np.linspace(-8,8,1601)
        for rho in (-.98,-.6,0.,.6,.98):
            for eta in (0.,.5,1.998/np.sqrt(1+abs(rho))):
                s=SSVI((.001,.2,3.),(.0005,.02,.5),rho,eta)
                grid=[]
                for T in np.linspace(.001,3,20):
                    vals=s.derivatives(k,T); grid.append(vals[0])
                    self.assertGreaterEqual(butterfly_factor(k,*vals).min(),-1e-12)
                self.assertEqual(calendar_check(grid)["violations"],0)
        for args in [((.1,.3),(.05,.04),0.,1.),((.3,.1),(.04,.05),0.,1.),((.1,.3),(.04,.05),.5,2.)]:
            with self.assertRaises(ValueError): SSVI(*args)
        with self.assertRaises(ValueError): self.truth.total_variance(0.,2.)

    def test_density_normalization_and_convexity(self):
        T=.3; s=self.truth
        for power in (0,1):
            v=quad(lambda k: float(np.exp(power*k)*log_moneyness_density(k,*s.derivatives(k,T))),-12,12,epsabs=1e-10)[0]
            self.assertAlmostEqual(v,1.,places=8)
        F=100; D=.97; K=np.linspace(30,200,501)
        P=black76(F,K,T,np.sqrt(s.total_variance(np.log(K/F),T)/T),D,"CE")
        result=check_strike_shape(F,T,D,K,P,"CE")
        self.assertEqual(result.bound_violations+result.monotonic_violations+result.vertical_spread_violations+result.convexity_violations,0)
        # Independent normalized call second derivative in strike space.
        for x in (.7,1.,1.3):
            h=1e-4
            call=lambda X: black76(1,X,T,np.sqrt(s.total_variance(np.log(X),T)/T),1,"CE")
            actual=(call(x+h)-2*call(x)+call(x-h))/h**2
            expected=log_moneyness_density(np.log(x),*s.derivatives(np.log(x),T))/x
            self.assertAlmostEqual(actual,expected,places=5)

    def test_raw_and_calendar_counterexamples(self):
        raw=RawSVI(.001,.7,0.,0.,.01)
        k=np.linspace(-2,2,4001)
        self.assertLess(butterfly_factor(k,*raw.derivatives(k)).min(),0.)
        self.assertGreater(calendar_check([[.05,.06],[.04,.07]])["violations"],0)

    def test_train_only_calibration_and_strike_support(self):
        trains=[]; tests=[]
        for T in self.truth.maturities:
            _,F,D,marks=fixture(T,self.truth); train,test=strike_split(marks)
            trains.append((T,F,D,train)); tests.append((T,F,D,test))
        fit=fit_ssvi(trains)
        self.assertIsNotNone(fit.model)
        self.assertGreater(fit.converged,0)
        self.assertAlmostEqual(fit.model.rho,self.truth.rho,places=4)
        self.assertAlmostEqual(fit.model.eta,self.truth.eta,places=4)
        for T,F,D,marks in tests:
            err=[abs(fit.price(F,m.strike,T,D,m.kind)-m.price) for m in marks]
            self.assertLess(max(err),1e-4)
        altered=[]
        for (T,F,D,train),(_,_,_,test) in zip(trains,tests):
            second,_=strike_split(train+tuple(Mark(m.strike,m.kind,m.price+50) for m in test))
            altered.append((T,F,D,second))
        self.assertEqual(fit,fit_ssvi(altered))
        T,F,D,marks=trains[1]; raw=fit_svi(marks,F,T,D)
        self.assertIsNotNone(raw.model)
        self.assertLess(max(abs(raw.price(F,m.strike,T,D,m.kind)-m.price) for m in tests[1][3]),1e-4)
        with self.assertRaises(ValueError): fit.price(F,3*F,T,D,"CE")
        self.assertTrue(np.isfinite(fit.price(F,3*F,T,D,"CE",allow_wings=True)))
        with self.assertRaises(ValueError): fit.price(F,F,2.,D,"CE")

    def test_whole_expiry_holdout_and_invalid_quotes(self):
        left=fixture(.1,self.truth); right=fixture(1.,self.truth)
        fit=fit_ssvi([left,right])
        self.assertIsNotNone(fit.model)
        T=.3; F=100+T; D=np.exp(-.06*T)
        # Withheld theta is nonlinear on this bracket: no exact-recovery assertion.
        self.assertTrue(np.isfinite(fit.price(F,F,T,D,"CE")))
        sparse=(.1,100.,.99,[Mark(100,"CE",2.),Mark(110,"CE",999.)])
        failed=fit_ssvi([sparse,right]); self.assertIsNone(failed.model)
        self.assertEqual(failed.status,"insufficient_training_strikes")
        self.assertIn(("outside_bounds",1),failed.training[0].iv_status_counts)
        self.assertIsNone(fit_svi(sparse[3],100,.1,.99).model)
        with self.assertRaises(ValueError): fit_ssvi([left,left])
        with self.assertRaises(ValueError): failed.price(100,100,.1,.99,"CE")


if __name__=="__main__":
    unittest.main()
