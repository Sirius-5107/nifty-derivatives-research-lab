"""Synthetic-only mathematical acceptance tests. Independent QuantLib oracle optional."""
import math
import sys
import unittest
from pathlib import Path
from datetime import date, datetime
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
if (ROOT/".phase1_deps").exists():
    sys.path.insert(0,str(ROOT/".phase1_deps"))
from nifty_derivatives import *
from nifty_derivatives.baseline import interpolate_total_variance
from nifty_derivatives.diagnostics import check_strike_shape
try:
    import QuantLib as ql
except ImportError:
    ql=None


class BlackTests(unittest.TestCase):
    def test_known_bsm(self):
        self.assertAlmostEqual(black_scholes(100,100,1,.2,.05,0,"CE"),10.450583572185565,places=10)
        self.assertAlmostEqual(black_scholes(100,100,1,.2,.05,0,"PE"),5.573526022256971,places=10)

    def test_parity_bounds_and_broadcast(self):
        K=np.linspace(50.,150.,101); F=100.; T=.4; D=math.exp(-.03*T)
        c=black76(F,K,T,.25,D,"CE"); p=black76(F,K,T,.25,D,"PE")
        np.testing.assert_allclose(c-p,D*(F-K),atol=1e-12)
        for kind,price in [("CE",c),("PE",p)]:
            lo,hi=price_bounds(F,K,T,D,kind)
            self.assertTrue(np.all(price>=lo-1e-12) and np.all(price<=hi+1e-12))
            delta=np.diff(price)
            self.assertTrue(np.all(delta<=1e-12) if kind=="CE" else np.all(delta>=-1e-12))
            self.assertTrue(np.all(np.diff(delta)>=-1e-12))

    def test_limiting_and_invalid(self):
        self.assertEqual(black76(110,100,0,.3,1,"CE"),10)
        self.assertEqual(black76(90,100,0,.3,1,"PE"),10)
        self.assertAlmostEqual(black76(110,100,.5,0,.97,"CE"),9.7)
        self.assertEqual(black76(110,100,.5,0,.97,"PE"),0)
        for args in [(0,100,1,.2,1,"CE"),(100,100,-1,.2,1,"CE"),(100,100,0,.2,.9,"CE"),(100,100,1,.2,1,"X")]:
            with self.assertRaises(ValueError): black76(*args)

    def test_act365f(self):
        self.assertAlmostEqual(act365f(date(2024,2,28),date(2024,3,1)),2/365)
        with self.assertRaises(ValueError): act365f(date(2024,3,1),date(2024,2,28))
        with self.assertRaises(TypeError): act365f(datetime(2024,2,28),date(2024,3,1))

    @unittest.skipIf(ql is None,"QuantLib optional oracle not installed")
    def test_quantlib_stressed_grid(self):
        count=0
        for F in (100.,25000.):
            for ratio in (.2,.5,.8,.99,1.,1.01,1.2,2.,5.):
                for T in (1/365,7/365,.25,1.,3.):
                    for sigma in (.01,.1,.2,.6,2.):
                        for r in (-.02,.0,.08):
                            K=F*ratio; D=math.exp(-r*T)
                            for kind,qkind in [("CE",ql.Option.Call),("PE",ql.Option.Put)]:
                                ref=ql.blackFormula(qkind,K,F,sigma*math.sqrt(T),D)
                                actual=black76(F,K,T,sigma,D,kind)
                                self.assertLessEqual(abs(actual-ref),1e-10*D*max(F,K))
                                count+=1
        self.assertEqual(count,2700)

    def test_iv_roundtrip_and_failure(self):
        for K in (80,95,100,105,120):
            for T in (.02,.25,1.):
                for sigma in (.12,.3,.8):
                    for kind in ("CE","PE"):
                        D=math.exp(-.05*T); p=black76(100,K,T,sigma,D,kind)
                        result=implied_volatility(p,100,K,T,D,kind)
                        if result.status=="ok":
                            self.assertLess(abs(result.repricing_error),1e-9)
                            vega=forward_greeks(100,K,T,sigma,.05,kind).vega
                            if vega>1e-3:
                                self.assertAlmostEqual(result.volatility,sigma,places=7)
                        else:
                            self.assertEqual(result.status,"lower_bound_unidentifiable")
        for p,expected in [(-1,"outside_bounds"),(0,"lower_bound_unidentifiable"),(100,"upper_bound_unidentifiable"),(101,"outside_bounds")]:
            self.assertEqual(implied_volatility(p,100,100,1,1,"CE").status,expected)
        self.assertEqual(implied_volatility(0,100,100,0,1,"CE").status,"expired")
        self.assertEqual(implied_volatility(float("nan"),100,100,1,1,"CE").status,"invalid_input")

    def test_greeks_finite_difference(self):
        for F,K,T,sigma,r,q in [(100.,95.,.6,.25,.05,.02),(25000.,25500.,7/365,.3,.07,.01),(100.,75.,2.,.8,-.02,.01)]:
            for kind in ("CE","PE"):
                for spot in (False,True):
                    if spot:
                        p=lambda x,v,t,z:black_scholes(x,K,t,v,z,q,kind)
                        g=spot_greeks(F,K,T,sigma,r,q,kind)
                    else:
                        p=lambda x,v,t,z:black76(x,K,t,v,math.exp(-z*t),kind)
                        g=forward_greeks(F,K,T,sigma,r,kind)
                    dx=F*1e-4; dv=1e-5; dt=min(T/1000,1e-6); dr=1e-6
                    d=(p(F+dx,sigma,T,r)-p(F-dx,sigma,T,r))/(2*dx)
                    gm=(p(F+dx,sigma,T,r)-2*p(F,sigma,T,r)+p(F-dx,sigma,T,r))/dx**2
                    v=(p(F,sigma+dv,T,r)-p(F,sigma-dv,T,r))/(2*dv)
                    th=(p(F,sigma,T-dt,r)-p(F,sigma,T+dt,r))/(2*dt)
                    rho=(p(F,sigma,T,r+dr)-p(F,sigma,T,r-dr))/(2*dr)
                    np.testing.assert_allclose([g.delta,g.gamma,g.vega,g.theta,g.rho],[d,gm,v,th,rho],rtol=2e-4,atol=1e-7)
        with self.assertRaises(ValueError): forward_greeks(100,100,0,.2,.05,"CE")


class BaselineTests(unittest.TestCase):
    def marks(self,smile=False):
        F=100.; T=.5; D=.97
        return tuple(Mark(float(k),side,black76(F,k,T,.2*np.exp(-.6*np.log(k/F)+.8*np.log(k/F)**2) if smile else .2,D,side))
                     for k in np.arange(70,131,2.5) for side in ("CE","PE"))

    def test_split_and_parity(self):
        train,test=strike_split(self.marks(True))
        self.assertFalse({m.strike for m in train}&{m.strike for m in test})
        self.assertEqual(len(train)+len(test),50)
        self.assertAlmostEqual(parity_forward(train,.97).forward,100.,places=10)
        with self.assertRaises(ValueError): parity_forward([Mark(100,"CE",5)],.97)

    def test_flat_and_quadratic_recovery(self):
        for smile in (False,True):
            train,test=strike_split(self.marks(smile))
            F=parity_forward(train,.97).forward
            fitted=fit_baselines(train,F,.5,.97)
            self.assertIn(fitted.fit_status,("ok","ok_boundary"))
            errs=[abs(fitted.price(m.strike,m.kind,"quadratic")-m.price) for m in test if fitted.k_min<=np.log(m.strike/F)<=fitted.k_max]
            self.assertLess(max(errs),1e-4)
            if not smile:
                self.assertAlmostEqual(fitted.atm_vol,.2,places=9)
            with self.assertRaises(ValueError): fitted.price(250,"CE","quadratic")

    def test_term_variance_and_shape(self):
        def snapshot(T,F,vol):
            return fit_baselines(tuple(Mark(k,kind,black76(F,k,T,vol,.97,kind))
                    for k in (F*.9,F,F*1.1) for kind in ("CE","PE")),F,T,.97)
        left=snapshot(.25,100.,.2); right=snapshot(.75,102.,.3)
        expected=math.sqrt((.25*.2**2+.75*.3**2)/2/.5)
        self.assertAlmostEqual(interpolate_total_variance(left,right,.5,0.,"atm"),expected,places=10)
        self.assertAlmostEqual(interpolate_total_variance(left,right,.5,0.,"quadratic"),expected,places=6)
        with self.assertRaises(ValueError): interpolate_total_variance(left,right,.8,0.,"atm")
        K=np.array([80.,90.,100.,115.,130.])
        c=black76(100,K,.5,.2,.97,"CE")
        result=check_strike_shape(100,.5,.97,K,c,"CE")
        self.assertEqual(sum([result.bound_violations,result.monotonic_violations,result.vertical_spread_violations,result.convexity_violations]),0)
        c[2]+=100
        broken=check_strike_shape(100,.5,.97,K,c,"CE")
        self.assertGreater(broken.bound_violations,0)
        self.assertGreater(broken.convexity_violations,0)

    def test_holdout_prices_cannot_influence_fit(self):
        train,test=strike_split(self.marks(True))
        baseline=fit_baselines(train,parity_forward(train,.97).forward,.5,.97)
        altered=tuple(Mark(m.strike,m.kind,m.price+100.) for m in test)
        second_train,second_test=strike_split(train+altered)
        self.assertEqual(set(train),set(second_train))
        self.assertEqual(baseline,fit_baselines(second_train,parity_forward(second_train,.97).forward,.5,.97))

    def test_duplicates_and_sparse_fit(self):
        with self.assertRaises(ValueError): strike_split([Mark(100,"CE",1),Mark(100,"CE",2)])
        fit=fit_baselines([Mark(100,"CE",black76(100,100,.5,.2,.97,"CE"))],100,.5,.97)
        self.assertEqual(fit.fit_status,"insufficient_training_strikes")
        with self.assertRaises(ValueError): fit.price(100,"CE","quadratic")


if __name__=="__main__":
    unittest.main()
