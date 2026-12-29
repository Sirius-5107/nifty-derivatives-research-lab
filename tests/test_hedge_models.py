"""Synthetic-only futures hedge delta conventions and numerical contracts."""
import math
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from dataclasses import replace

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"src"))
from nifty_derivatives.baseline import Mark, fit_baselines
from nifty_derivatives.black import black76, forward_greeks
from nifty_derivatives.dynamics import BatesParams, DynamicFit, HestonParams, delta, price
from nifty_derivatives.empirical import Slice, predict
from nifty_derivatives.hedge_models import hedge_delta, observed_iv_delta
from nifty_derivatives.surface_extensions import ExtendedSSVI, SurfaceFit
from nifty_derivatives.svi import Calibration, SSVI, TrainingSlice


def target(F=100., T=.2, D=.99):
    return Slice("synthetic", T, D, F, (), (), "synthetic", 0, None)


def fitted_baseline(T, F=100., D=.99):
    marks = []
    for K in np.linspace(80, 120, 21):
        k = np.log(K/F)
        sigma = .24*np.exp(-.75*k+.4*k*k)
        marks.append(Mark(K, "PE" if K<F else "CE", black76(F,K,T,sigma,D,"PE" if K<F else "CE")))
    return fit_baselines(marks,F,T,D)


class HedgeModelsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.times = (.2, .5)
        cls.baselines = {T: fitted_baseline(T) for T in cls.times}
        cls.training = tuple(TrainingSlice(T,21,21,0,(),-.2,.2) for T in cls.times)
        sm = SSVI(cls.times, (.016,.035), -.6,.8)
        em = ExtendedSSVI(cls.times, (.016,.035), (.12,.16), (.04,.065))
        h = HestonParams(.05,2.,.045,.3,-.6)
        b = BatesParams(h, .7,-.1,.2)
        cls.fits = {"atm":cls.baselines, "quadratic":cls.baselines,
                    "ssvi":Calibration(sm,"ok",cls.training,1,1,0.,.001,1),
                    "essvi":SurfaceFit(em,"ok","synthetic",0.,1,(),cls.training)}
        for name, model in (("heston",h),("bates",b)):
            cls.fits[name] = DynamicFit(model,"ok",cls.training,1,1,(0.,),1,0.,0.,1.,.001)

    def test_atm_delta_equals_black_and_matches_existing_price(self):
        t,m = target(), Mark(100.,"CE",7.)
        result = hedge_delta(self.fits,"atm",t,m)
        expected = forward_greeks(t.F,m.strike,t.T,self.baselines[.2].atm_vol,-math.log(t.D)/t.T,m.kind).delta
        self.assertAlmostEqual(result.forward_delta, expected, places=12)
        self.assertAlmostEqual(result.model_price,predict(self.fits,"atm",t,m),places=10)
        self.assertEqual(result.convention,"sticky_strike")
        self.assertEqual(result.chain_rule,1.)
        self.assertLess(result.fd_disagreement,1e-5)

    def test_smile_skew_changes_delta_analytic_chain_rule(self):
        t,m = target(), Mark(103.,"CE",5.)
        sticky = hedge_delta(self.fits,"quadratic",t,m,convention="sticky_strike")
        smile = hedge_delta(self.fits,"quadratic",t,m)
        a,b,c = self.baselines[.2].log_vol_coefficients
        k = np.log(m.strike/t.F); sigma = math.exp(a+b*k+c*k*k)
        g = forward_greeks(t.F,m.strike,t.T,sigma,-math.log(t.D)/t.T,m.kind)
        expected = g.delta-g.vega*sigma*(b+2*c*k)/t.F
        self.assertAlmostEqual(smile.forward_delta,expected,places=12)
        self.assertGreater(smile.forward_delta,sticky.forward_delta)
        self.assertAlmostEqual(smile.model_price,sticky.model_price,places=10)
        self.assertEqual(smile.convention,"sticky_moneyness")
        self.assertLess(smile.fd_disagreement,1e-5)

    def test_static_interior_maturity_and_finite_difference(self):
        t,m = target(T=.35), Mark(102.,"CE",5.)
        for name in ("atm","quadratic","ssvi","essvi"):
            with self.subTest(name=name):
                h = .002
                result = hedge_delta(self.fits,name,t,m)
                finite = (predict(self.fits,name,target(F=t.F+h,T=t.T),m)-predict(self.fits,name,target(F=t.F-h,T=t.T),m))/(2*h)
                self.assertAlmostEqual(result.model_price,predict(self.fits,name,t,m),places=10)
                self.assertAlmostEqual(result.forward_delta,finite,places=6)
                self.assertLess(result.fd_disagreement,1e-5)

    def test_put_call_delta_parity_all_models(self):
        t=target(T=.35)
        for name in self.fits:
            with self.subTest(name=name):
                call=hedge_delta(self.fits,name,t,Mark(104.,"CE",5.))
                put=hedge_delta(self.fits,name,t,Mark(104.,"PE",8.))
                self.assertAlmostEqual(call.forward_delta-put.forward_delta,t.D,places=7)

    def test_same_expiry_and_proportional_cross_expiry_chain_rule(self):
        t,m=target(),Mark(100.,"CE",6.)
        near=hedge_delta(self.fits,"quadratic",t,m)
        far=hedge_delta(self.fits,"quadratic",t,m,hedge_forward=102.)
        self.assertAlmostEqual(far.forward_delta,near.forward_delta,places=12)
        self.assertAlmostEqual(far.futures_delta,near.forward_delta*t.F/102.,places=12)
        self.assertAlmostEqual(far.chain_rule,t.F/102.,places=12)
        # Independently bump the hedge future with F/H locally constant.
        h=.01
        finite=(predict(self.fits,"quadratic",target(F=t.F*(102.+h)/102.),m)-predict(self.fits,"quadratic",target(F=t.F*(102.-h)/102.),m))/(2*h)
        self.assertAlmostEqual(far.futures_delta,finite,places=6)

    def test_dynamic_frozen_state_vs_sticky_strike(self):
        t,m=target(),Mark(103.,"PE",7.)
        for name in ("heston","bates"):
            with self.subTest(name=name):
                model=self.fits[name].model
                f=hedge_delta(self.fits,name,t,m)
                s=hedge_delta(self.fits,name,t,m,convention="sticky_strike")
                self.assertEqual(f.convention,"fixed_state")
                self.assertAlmostEqual(f.model_price,price(model,t.F,m.strike,t.T,t.D,m.kind),places=8)
                self.assertAlmostEqual(f.model_price,s.model_price,places=8)
                self.assertAlmostEqual(f.forward_delta,delta(model,t.F,m.strike,t.T,t.D,m.kind),places=8)
                self.assertGreater(abs(f.forward_delta-s.forward_delta),1e-3)
                self.assertLess(f.fd_disagreement,1e-5)

    def test_model_mark_not_used_and_market_mark_observed_only(self):
        t=target()
        a,b=Mark(95.,"CE",8.),Mark(95.,"CE",15.)
        for name in self.fits:
            self.assertEqual(hedge_delta(self.fits,name,t,a),hedge_delta(self.fits,name,t,b))
        aa=observed_iv_delta(t,a);bb=observed_iv_delta(t,b)
        self.assertNotEqual(aa.implied_vol,bb.implied_vol)
        self.assertEqual(aa.convention,"observed_iv_sticky_strike")
        self.assertAlmostEqual(aa.model_price,a.price,places=8)
        direct=forward_greeks(t.F,a.strike,t.T,aa.implied_vol,-np.log(t.D)/t.T,a.kind).delta
        self.assertAlmostEqual(aa.forward_delta,direct,places=8)

    def test_reject_outside_support_and_no_fit(self):
        for name in self.fits:
            for t,m in [(target(T=.1),Mark(100.,"CE",5.)),(target(),Mark(160.,"PE",60.))]:
                with self.subTest(name=name, T=t.T, K=m.strike), self.assertRaisesRegex(ValueError,"support"):
                    hedge_delta(self.fits,name,t,m)
        # A centered smile bump at a training boundary must not extend wings.
        k=self.baselines[.2].k_max
        with self.assertRaisesRegex(ValueError,"support"):
            hedge_delta(self.fits,"quadratic",target(),Mark(100.*math.exp(k),"CE",1.))
        with self.assertRaisesRegex(ValueError,"unavailable"):
            hedge_delta({},"quadratic",target(),Mark(100.,"CE",4.))
        with self.assertRaisesRegex(ValueError,"unavailable"):
            hedge_delta(self.fits,"lattice",target(),Mark(100.,"CE",4.))

    def test_invalid_derivative_fails_fd_check_and_smile_slope_not_clipped(self):
        with patch('nifty_derivatives.hedge_models.dynamic_delta',return_value=100.):
            with self.assertRaisesRegex(ValueError,"finite-difference"):
                hedge_delta(self.fits,"heston",target(),Mark(100.,"CE",4.))
        # Deliberately pathological synthetic coefficients demonstrate that a
        # non-arbitrage-constrained smile slope is flagged, not clipped.
        weird=replace(self.baselines[.2],log_vol_coefficients=(np.log(.24),50.,0.))
        result=hedge_delta({"quadratic":{.2:weird}},"quadratic",target(),Mark(100.,"CE",4.))
        self.assertTrue(result.outside_black_bounds)
        self.assertLess(result.forward_delta,0.)

    def test_invalid_observed_iv_inputs_and_convention(self):
        t=target();m=Mark(100.,"CE",5.)
        for bad in (0., -1., 105., float('nan')):
            with self.assertRaisesRegex(ValueError,"implied volatility unavailable"):
                observed_iv_delta(t,Mark(100.,"CE",bad))
        for args in ({"hedge_forward":-10.},{"relative_bump":0.},{"convention":"fixed_state"}):
            with self.assertRaises(ValueError):
                hedge_delta(self.fits,"atm",t,m,**args)
        with self.assertRaisesRegex(ValueError,"convention"):
            hedge_delta(self.fits,"heston",t,m,convention="sticky_moneyness")


if __name__ == "__main__":
    unittest.main()
