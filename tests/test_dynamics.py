"""Independent, synthetic-only Heston/Bates numerical contracts."""
import sys
import unittest
from pathlib import Path
import numpy as np
from scipy.stats import poisson

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
sys.path.insert(0,str(ROOT/'scripts'))
from nifty_derivatives.black import black76, price_bounds
from nifty_derivatives.baseline import Mark, strike_split
from nifty_derivatives.dynamics import (HestonParams,BatesParams,characteristic,
                                        expected_integrated_variance,price,price_fixed,delta,delta_states,fit_dynamics)
from phase3_oracle import ql_prices,oracle_available,oracle_cases


class DynamicsTests(unittest.TestCase):
    def setUp(self):
        self.h=HestonParams(.04,2.,.05,.4,-.65)
        self.b=BatesParams(self.h,1.2,-.12,.17)

    def test_characteristic_normalization_and_symmetry(self):
        z=np.array([0.,.1,.5,2.,10.,100.]); T=.4
        for m in (self.h,self.b):
            a=np.asarray(characteristic(m,z,T))
            self.assertTrue(np.isfinite(a).all())
            np.testing.assert_allclose(a[0],1.,atol=1e-12)
            np.testing.assert_allclose(characteristic(m,-z,T),a.conj(),atol=1e-12)
            self.assertLessEqual(np.abs(a).max(),1+1e-11)
            self.assertAlmostEqual(abs(characteristic(m,-1j,T)-1),0.,places=10)
            # Test near the martingale argument too, not only the exact endpoint.
            for eps in (-1e-6,1e-6):
                self.assertAlmostEqual(characteristic(m,eps-1j,T).real,1.,places=9)

    def test_deterministic_variance_limit(self):
        m=HestonParams(.09,1.8,.04,0.,-.7)
        F=100.; D=.97
        for T in (.03,.4,1.5):
            w=.04*T+(.09-.04)*(-np.expm1(-1.8*T))/1.8
            self.assertAlmostEqual(expected_integrated_variance(m,T),w,places=12)
            for kind in ('CE','PE'):
                for K in (75.,100.,120.):
                    truth=black76(F,K,T,np.sqrt(w/T),D,kind)
                    self.assertAlmostEqual(price(m,F,K,T,D,kind),truth,places=7)

    def test_zero_intensity_reduction(self):
        z=np.array([.01,.5,2.,20.])-.5j; T=.4; F=100.; D=.97
        b=BatesParams(self.h,0.,-.25,.35)
        np.testing.assert_allclose(characteristic(b,z,T),characteristic(self.h,z,T),atol=1e-14)
        for K in (70.,100.,130.):
            self.assertAlmostEqual(price(b,F,K,T,D,'CE'),price(self.h,F,K,T,D,'CE'),places=8)

    def test_bates_poisson_mixture_limit(self):
        # Independent conditional-lognormal mixture when variance is deterministic.
        # A jump compensator is required or the conditional forwards fail to sum to F.
        h=HestonParams(.04,2.,.04,0.,-.5)
        intensity,mu,sigma=1.8,-.13,.22
        b=BatesParams(h,intensity,mu,sigma)
        F=100.; T=.75; D=.96; jump_mean_factor=np.exp(mu+.5*sigma**2)
        n=np.arange(31);weights=poisson.pmf(n,intensity*T)
        conditional_forward=F*np.exp(n*(mu+.5*sigma**2)-intensity*T*(jump_mean_factor-1.))
        total_variance=.04*T+n*sigma*sigma
        self.assertAlmostEqual(weights@conditional_forward,F,places=10)
        for K in (70.,90.,100.,115.,140.):
            for kind in ('CE','PE'):
                expected=weights@black76(conditional_forward,K,T,np.sqrt(total_variance/T),D,kind)
                self.assertAlmostEqual(price(b,F,K,T,D,kind),expected,places=6)

    def test_put_call_parity_bounds_and_shape(self):
        F=100.; T=.35; D=.96; K=np.array([75.,85.,95.,100.,110.,130.])
        for model in (self.h,self.b):
            c=np.array([price(model,F,k,T,D,'CE') for k in K]);p=np.array([price(model,F,k,T,D,'PE') for k in K])
            np.testing.assert_allclose(c-p,D*(F-K),atol=1e-8)
            for v,kind in ((c,'CE'),(p,'PE')):
                lo,hi=price_bounds(F,K,T,D,kind)
                self.assertTrue((v>=lo-1e-8).all() and (v<=hi+1e-8).all())
            slope=np.diff(c)/np.diff(K)
            self.assertTrue((slope<=1e-8).all() and (slope>=-D-1e-8).all())
            self.assertTrue((np.diff(slope)>=-1e-8).all())

    def test_forward_delta_against_centered_difference(self):
        F=100.; T=.30; D=.965; h=1e-3
        for m in (self.h,self.b):
            for K in (80.,100.,125.):
                dc=delta(m,F,K,T,D,'CE');dp=delta(m,F,K,T,D,'PE')
                self.assertAlmostEqual(dc-dp,D,places=7)
                self.assertTrue(0.<=dc<=D and -D<=dp<=0.)
                for kind,expected in (('CE',dc),('PE',dp)):
                    bump=(price(m,F+h,K,T,D,kind)-price(m,F-h,K,T,D,kind))/(2*h)
                    self.assertAlmostEqual(expected,bump,places=6)

    def test_heterogeneous_delta_states(self):
        F=np.array([80.,100.,120.]); V=np.array([.02,.04,.08]); T=.17; K=100.; D=.99
        for model in (self.h,self.b):
            out=delta_states(model,F,K,T,V,D,cutoff=1024,batch_size=2)
            ref=[]
            for f,v in zip(F,V):
                p=HestonParams(v,self.h.kappa,self.h.theta,self.h.xi,self.h.rho)
                m=BatesParams(p,self.b.intensity,self.b.jump_mean,self.b.jump_vol) if isinstance(model,BatesParams) else p
                ref.append(delta(m,f,K,T,D,'CE',cutoff=1024))
            np.testing.assert_allclose(out,ref,atol=1e-10)

    def test_calibration_no_fit(self):
        thin=[(.1,100.,.99,(Mark(100.,'CE',2.),)),(.4,100.,.98,(Mark(100.,'CE',4.),))]
        for name in ('heston','bates'):
            fit=fit_dynamics(thin,model=name)
            self.assertIsNone(fit.model)
            self.assertEqual(fit.status,'insufficient_training_data')
            self.assertEqual(fit.attempts,0)
            with self.assertRaises(ValueError): fit.price(100.,100.,.2,.98,'CE')

    @unittest.skipUnless(oracle_available(),'Independent QuantLib dependency unavailable')
    def test_calibration_held_out_independent_oracle(self):
        F=100.; train=[]; test=[]
        for days in (36,146,438):
            T=days/365.;D=np.exp(-.05*T);K=F*np.tile(np.linspace(.83,1.17,13),2)
            kinds=['CE']*13+['PE']*13
            q=ql_prices(self.h,F,K,T,D,kinds)
            a,b=strike_split([Mark(float(k),s,float(p)) for k,s,p in zip(K,kinds,q)])
            train.append((T,F,D,a));test.append((T,F,D,b))
        fit=fit_dynamics(train,model='heston')
        self.assertIsNotNone(fit.model)
        self.assertGreaterEqual(fit.successful_starts,1)
        errors=[abs(fit.price(F,m.strike,T,D,m.kind)-m.price) for T,F,D,marks in test for m in marks]
        self.assertEqual(len(errors),24)
        self.assertLess(max(errors),1e-5)
        self.assertLess(fit.max_cutoff_error,2e-7)

    def test_fixed_quadrature_baseline(self):
        for model in (self.h,self.b):
            for T in (.06,.4,1.2):
                for K in (75.,100.,135.):
                    actual=price(model,100.,K,T,.98,'CE')
                    fixed=price_fixed(model,100.,K,T,.98,'CE')
                    self.assertAlmostEqual(fixed,actual,places=5)

    def test_invalid_domain(self):
        for x in [(-.04,2.,.04,.4,-.6),(.04,-2.,.04,.4,-.6),(.04,2.,-.04,.4,-.6),
                  (.04,2.,.04,-.4,-.6),(.04,2.,.04,.4,1.1),(.04,2.,np.nan,.4,-.6)]:
            with self.assertRaises(ValueError): HestonParams(*x)
        for args in [(-1.,-.1,.2),(1.,-.1,-.2),(1.,np.inf,.2)]:
            with self.assertRaises(ValueError): BatesParams(self.h,*args)
        for args in [(0.,100.,.4,.97,'CE'),(100.,0.,.4,.97,'CE'),(100.,100.,-.4,.97,'CE'),
                     (100.,100.,.4,0.,'CE'),(100.,100.,.4,.97,'invalid')]:
            with self.assertRaises(ValueError): price(self.h,*args)

    @unittest.skipUnless(oracle_available(),'Independent QuantLib dependency unavailable')
    def test_quantlib_independent_price_grid(self):
        cases=oracle_cases(); F=25000.; ratios=np.array([.75,1.,1.25]); Ks=F*np.tile(ratios,2)
        sides=np.array(['CE']*3+['PE']*3)
        for name in ('heston_regular','heston_feller_failure','heston_positive_leverage','bates_negative_jump','bates_stress'):
            m=cases[name]
            for days in (30,120,365):
                T=days/365.;D=np.exp(-.065*T)
                ref=ql_prices(m,F,Ks,T,D,sides)
                a=np.array([price(m,F,k,T,D,kind) for k,kind in zip(Ks,sides)])
                np.testing.assert_allclose(a,ref,rtol=0.,atol=2e-7*F,err_msg=f'{name}, days={days}')


if __name__=='__main__': unittest.main()
