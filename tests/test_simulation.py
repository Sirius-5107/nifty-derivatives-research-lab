"""Synthetic-only Phase 3 path simulator and cash-ledger tests."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from math import exp, sqrt
from scipy.stats import poisson
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from nifty_derivatives.black import black76
from nifty_derivatives.simulation import (SimulationPaths,simulate_heston,simulate_local_vol,mc_call,hedge_short_call)


def params(**changes):
    return SimpleNamespace(**(dict(v0=.04,kappa=2.,theta=.04,xi=.35,rho=-.65)|changes))


class SimulationTests(unittest.TestCase):
    def test_reproducibility_and_sampling_grid(self):
        p=params();a=simulate_heston(p,100.,.25,24,300,seed=7,hedge_every=3)
        b=simulate_heston(p,100.,.25,24,300,seed=7)
        c=simulate_heston(p,100.,.25,24,300,seed=7,hedge_every=3)
        np.testing.assert_array_equal(a.spot,b.spot[::3]);np.testing.assert_array_equal(a.variance,b.variance[::3]);np.testing.assert_array_equal(a.spot,c.spot)
        self.assertEqual(a.spot.shape,(9,300));self.assertEqual(a.times[-1],.25);self.assertTrue(np.all(a.variance>=0));self.assertTrue(np.all(a.spot>0))
        self.assertEqual(a.jump_counts.sum(),0)

    def test_constant_variance_matches_black(self):
        # With constant v and log steps, exact terminal GBM, not just a limiting Euler check.
        p=params(xi=0.);a=simulate_heston(p,100.,.5,20,24000,seed=5107,hedge_every=20)
        result=mc_call(a,100.);target=black76(100.,100.,.5,.2,1.,'CE')
        self.assertLess(abs(result.price-target),4*result.se)
        self.assertLess(abs(result.martingale_z),4.);self.assertTrue(np.all(a.variance==.04))

    def test_jump_compensator_and_counts(self):
        h=params(xi=0.);b=SimpleNamespace(heston=h,intensity=1.7,jump_mean=-.12,jump_vol=.2)
        a=simulate_heston(b,100.,.6,24,24000,seed=5107,hedge_every=24);res=mc_call(a,100.)
        expected=b.intensity*.6;self.assertLess(abs(res.mean_jump_count-expected),4*np.sqrt(expected/res.paths))
        self.assertLess(abs(res.martingale_z),4.)
        # Independent Merton Poisson sum: each conditional terminal law is
        # lognormal when CIR variance is constant. Unconditional mean one
        # via intensity times E[exp(J)-1] compensation.
        jump_comp=b.intensity*np.expm1(b.jump_mean+.5*b.jump_vol**2)
        price=0.
        for n in range(25):
            forward=100.*exp(-jump_comp*.6+n*(b.jump_mean+.5*b.jump_vol**2))
            vol=sqrt(.04+n*b.jump_vol**2/.6)
            price+=poisson.pmf(n,expected)*black76(forward,100.,.6,vol,1.,'CE')
        self.assertLess(abs(res.price-price),4*res.se)
        nojump=SimpleNamespace(heston=h,intensity=0.,jump_mean=-.12,jump_vol=.2)
        b0=simulate_heston(nojump,100.,.6,24,100,seed=13);base=simulate_heston(h,100.,.6,24,100,seed=13)
        np.testing.assert_array_equal(b0.spot,base.spot)

    def test_deterministic_variance_time_step_convergence(self):
        h=params(v0=.015,theta=.09,xi=0.,kappa=1.4)
        t=.8;target=h.theta+(h.v0-h.theta)*exp(-h.kappa*t)
        coarse=simulate_heston(h,100.,t,4,10,seed=1,hedge_every=4)
        fine=simulate_heston(h,100.,t,80,16000,seed=5107,hedge_every=80)
        err_coarse=abs(coarse.variance[-1,0]-target);err_fine=abs(fine.variance[-1,0]-target)
        self.assertLess(err_fine,err_coarse/10)
        integrated=h.theta*t+(h.v0-h.theta)*(-np.expm1(-h.kappa*t))/h.kappa
        res=mc_call(fine,100.);reference=black76(100.,100.,t,sqrt(integrated/t),1.,'CE')
        self.assertLess(abs(res.price-reference),4*res.se)

    def test_full_truncation_and_local_vol(self):
        a=simulate_heston(params(xi=.9),100.,.25,30,1000,seed=4,hedge_every=5)
        self.assertGreater(a.negative_variance_updates,0);self.assertGreaterEqual(a.variance.min(),0.)
        lv=simulate_local_vol(lambda k,t:.04,100.,.5,20,24000,seed=5107,hedge_every=20)
        self.assertIsNone(lv.variance);res=mc_call(lv,100.);target=black76(100.,100.,.5,.2,1.,'CE')
        self.assertLess(abs(res.price-target),4*res.se);self.assertLess(abs(res.martingale_z),4.)

    def test_ledger_exact_and_no_hedge(self):
        s=np.array([[100.],[110.],[90.],[120.]])
        paths=SimulationPaths(np.array([0.,.1,.2,.3]),s,None,np.array([0]),0)
        delta=np.array([[.5],[.7],[.4]]);h=hedge_short_call(paths,100.,8.,delta,10.)
        self.assertAlmostEqual(h.turnover[0],147.);self.assertAlmostEqual(h.costs[0],.147)
        self.assertAlmostEqual(h.gross_pnl[0],-9.);self.assertAlmostEqual(h.pnl[0],-9.147)
        self.assertLess(h.summary['self_financing_max_abs_error'],1e-12)
        self.assertAlmostEqual(h.summary['rmse'],9.147)
        base=hedge_short_call(paths,100.,8.,np.zeros_like(delta),0.);self.assertAlmostEqual(base.pnl[0],-12.)
        # Positive cost never improves the same hedge's pathwise P&L.
        no_cost=hedge_short_call(paths,100.,8.,delta,0.);np.testing.assert_allclose(no_cost.pnl-h.pnl,h.costs,atol=1e-12)

    def test_invalid_inputs(self):
        for f in [lambda:simulate_heston(params(rho=1.1),100.,1.,10,10),
                  lambda:simulate_heston(params(),100.,1.,10,10,hedge_every=3),
                  lambda:simulate_heston(params(),100.,1.,10,10,seed=-1),
                  lambda:simulate_local_vol(lambda k,t:-1.,100.,.5,2,3),
                  lambda:simulate_local_vol(lambda k,t:np.nan,100.,.5,2,3)]:
            with self.assertRaises(ValueError): f()
        a=simulate_heston(params(),100.,.3,3,4)
        with self.assertRaises(ValueError): hedge_short_call(a,100.,5.,np.zeros((4,4)))
        with self.assertRaises(ValueError): hedge_short_call(a,100.,5.,np.zeros((3,4)),-1.)
        with self.assertRaises(ValueError): mc_call(a,0.)

if __name__=='__main__':unittest.main()
