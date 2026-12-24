"""Calibration and state-delta tests for Phase 3, synthetic data only."""
import sys,unittest
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from nifty_derivatives.dynamics import HestonParams,BatesParams,price,delta,delta_states,fit_dynamics,variance_sensitivity_states,heston_min_variance_delta
from nifty_derivatives.baseline import Mark,strike_split

class FitTests(unittest.TestCase):
    def fixture(self,model):
        training=[]; held=[]
        for T in (.05,.15,.35,.85):
            F=100.;D=np.exp(-.04*T);K=F*np.exp(np.linspace(-.28,.28,25))
            c=price(model,F,K,T,D,'CE');p=price(model,F,K,T,D,'PE')
            a,b=strike_split([Mark(float(k),s,float(v)) for k,cv,pv in zip(K,c,p) for s,v in [('CE',cv),('PE',pv)]])
            training.append((T,F,D,a));held.append((T,F,D,b))
        return training,held

    def test_exact_heston_and_bates(self):
        base=HestonParams(.05,2.,.035,.55,-.68)
        for name,p in [('heston',base),('bates',BatesParams(base,.8,-.14,.12))]:
            train,held=self.fixture(p);fit=fit_dynamics(train,name);self.assertIsNotNone(fit.model,fit.status)
            err=[abs(fit.price(F,m.strike,T,D,m.kind)-m.price) for T,F,D,marks in held for m in marks]
            self.assertLess(max(err),.001);self.assertLess(fit.max_cutoff_error,2e-7)
            if name=='heston':
                self.assertLess(fit.model.feller_ratio,1.)
                self.assertAlmostEqual(fit.model.xi,p.xi,places=4)

    def test_state_delta_matches_scalar(self):
        p=BatesParams(HestonParams(.04,1.8,.05,.5,-.6),.8,-.16,.12)
        F=np.array([85.,100.,120.]);v=np.array([.02,.04,.09]);actual=delta_states(p,F,100,.3,v,cutoff=1024)
        expected=[delta(BatesParams(HestonParams(float(vi),1.8,.05,.5,-.6),.8,-.16,.12),float(f),100,.3,1.,'CE') for f,vi in zip(F,v)]
        np.testing.assert_allclose(actual,expected,rtol=1e-9,atol=1e-10)

    def test_variance_sensitivity_and_projection(self):
        p=HestonParams(.04,2.5,.04,.3,-.65);F=np.array([90.,100.,110.]);v=np.array([.03,.04,.06]);h=1e-5
        actual=variance_sensitivity_states(p,F,100,.25,v)
        expected=[(price(HestonParams(float(vi+h),2.5,.04,.3,-.65),float(f),100,.25,1.,'CE')-price(HestonParams(float(vi-h),2.5,.04,.3,-.65),float(f),100,.25,1.,'CE'))/(2*h) for f,vi in zip(F,v)]
        np.testing.assert_allclose(actual,expected,rtol=1e-6,atol=1e-5)
        projected=heston_min_variance_delta(p,F,100,.25,v)
        np.testing.assert_allclose(projected,delta_states(p,F,100,.25,v)+p.rho*p.xi/F*actual,atol=1e-12)
        with self.assertRaises(TypeError):heston_min_variance_delta(BatesParams(p,.5,-.1,.1),F,100,.25,v)

    def test_near_zero_state_refines_or_fails_explicitly(self):
        p=HestonParams(.025,.9,.055,.75,-.6);f=np.array([90.,95.,98.,99.5,100.,100.5,102.,105.,110.])
        values,info=delta_states(p,f,100,30/365,np.zeros(len(f)),return_info=True)
        self.assertGreater(info['max_cutoff'],512);self.assertTrue(((values>=-2e-5)&(values<=1+2e-5)).all())
        with self.assertRaisesRegex(ValueError,'cutoff unresolved'):
            delta_states(p,f,100,7/365,np.zeros(len(f)),max_cutoff=512)

    def test_no_fit_and_reject_bad_warm_start(self):
        sparse=[(.1,100,1,[Mark(100,'CE',2)]),(.2,100,1,[Mark(100,'CE',3)])]
        self.assertEqual(fit_dynamics(sparse).status,'insufficient_training_data')
        train,_=self.fixture(HestonParams(.05,2,.04,.4,-.5))
        with self.assertRaises(ValueError):fit_dynamics(train,'bates',warm_start=HestonParams(.05,2,.04,.4,-.5))

    def test_holdout_mutation_does_not_change_fit(self):
        train,held=self.fixture(HestonParams(.04,1.8,.05,.5,-.6));a=fit_dynamics(train)
        new=[]
        for (T,F,D,m),(_,_,_,test) in zip(train,held):
            altered=[Mark(x.strike,x.kind,x.price+10.) for x in test];tr,_=strike_split(m+tuple(altered));new.append((T,F,D,tr))
        b=fit_dynamics(new);self.assertEqual(a.model,b.model)

if __name__=='__main__':unittest.main()
