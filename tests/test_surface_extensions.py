"""Synthetic contracts for exploratory surface variants."""
import sys
import unittest
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/'src'))
from nifty_derivatives import SSVI, Mark, black76, strike_split, fit_ssvi
from nifty_derivatives.surface_extensions import PowerSSVI,ExtendedSSVI,fit_power,fit_extended,fit_lattice,_decode_extended,_encode_extended,local_variance
from nifty_derivatives.diagnostics import butterfly_factor,calendar_check


class ExtensionTests(unittest.TestCase):
    def setUp(self):
        self.times=(.04,.12,.3,.6)
        self.truth=ExtendedSSVI(self.times,(.012,.03,.07,.15),(.1,.14,.18,.22),(.03,.11,.2,.36))

    def test_power_nests_original_and_constraints(self):
        t=self.times; w=(.01,.02,.04,.08); k=np.linspace(-4,4,1001)
        old=SSVI(t,w,-.5,.7); power=PowerSSVI(t,w,-.5,.7,.5)
        np.testing.assert_allclose(old.total_variance(k,.1),power.total_variance(k,.1),atol=1e-13)
        for gamma in (0.,.2,.5):
            p=PowerSSVI(t,w,-.7,1.,gamma); grid=[]
            for T in np.linspace(t[0],t[-1],31):
                v=p.derivatives(k,T); grid.append(v[0]); self.assertGreater(butterfly_factor(k,*v).min(),-1e-10)
            self.assertEqual(calendar_check(grid)['violations'],0)
        with self.assertRaises(ValueError): PowerSSVI(t,w,-.7,1.,.7)

    def test_extended_conditions_and_interpolation(self):
        s=self.truth; k=np.linspace(-8,8,1601); grid=[]
        for T in np.linspace(s.maturities[0],s.maturities[-1],41):
            w=s.derivatives(k,T); grid.append(w[0]); self.assertGreater(butterfly_factor(k,*w).min(),-1e-10)
        self.assertEqual(calendar_check(grid)['violations'],0)
        self.assertLess(s.parameters(.04)[2],0);self.assertGreater(s.parameters(.6)[2],0)
        with self.assertRaises(ValueError): ExtendedSSVI((.1,.2),(.04,.04),(.08,.1),(.02,.1))  # phi rises
        with self.assertRaises(ValueError): ExtendedSSVI((.1,.2),(.04,.3),(.08,.07),(.02,.1)) # left slope falls
        with self.assertRaises(ValueError): s.total_variance(0,.9)
        decoded=_decode_extended(_encode_extended(s),s.maturities)
        np.testing.assert_allclose(decoded.theta,s.theta,atol=1e-8)
        np.testing.assert_allclose(decoded.left,s.left,atol=1e-8)

    def test_random_constructive_constraints(self):
        rng=np.random.default_rng(5107); k=np.linspace(-10,10,501)
        for _ in range(40):
            s=_decode_extended(rng.uniform(.0001,.3,12),self.times)
            mats=[]
            for T in np.linspace(self.times[0],self.times[-1],14):
                w=s.derivatives(k,T); mats.append(w[0]);self.assertGreaterEqual(butterfly_factor(k,*w).min(),-1e-9)
            self.assertEqual(calendar_check(mats)['violations'],0)

    def test_fit_and_lattice_density(self):
        train=[]; test=[]
        for T in self.times:
            F=100.; D=.97
            marks=[Mark(F*np.exp(k),kind,black76(F,F*np.exp(k),T,np.sqrt(self.truth.total_variance(k,T)/T),D,kind)) for k in np.linspace(-.3,.3,31) for kind in ('CE','PE')]
            a,b=strike_split(marks);train.append((T,F,D,a));test.append((T,F,D,b))
        restricted=fit_ssvi(train); flex=fit_extended(train,seed=restricted.model); self.assertIsNotNone(flex.model)
        e=[abs(flex.price(F,m.strike,T,D,m.kind)-m.price) for T,F,D,marks in test for m in marks]
        self.assertLess(max(e),.001)
        p=fit_power(train,seed=restricted.model);self.assertIsNotNone(p.model)
        lattice=fit_lattice(train);self.assertIsNotNone(lattice.model)
        for T in np.linspace(self.times[0],self.times[-1],20):
            prob=lattice.model.distribution(T);self.assertGreaterEqual(prob.min(),-1e-7);self.assertAlmostEqual(prob.sum(),1.,places=7);self.assertAlmostEqual(prob@np.asarray(lattice.model.strikes),1.,places=7)
        with self.assertRaises(ValueError): lattice.price(100,200,.12,.97,'CE')

    def test_local_vol_flat_and_knot(self):
        surface=PowerSSVI(self.times,tuple(.04*t for t in self.times),0.,0.,.5)
        np.testing.assert_allclose(local_variance(surface,np.linspace(-.2,.2,11),.2),.04,atol=1e-10)
        with self.assertRaises(ValueError): local_variance(surface,0.,self.times[1])

    def test_sparse_failure(self):
        s=[(.1,100.,.99,[Mark(100.,'CE',2.)]),(.2,100.,.98,[Mark(100.,'CE',3.)])]
        for f in (fit_power,fit_extended,fit_lattice): self.assertIsNone(f(s).model)

if __name__=='__main__': unittest.main()
