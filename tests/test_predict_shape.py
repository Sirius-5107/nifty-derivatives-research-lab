"""Synthetic-only tests of shape observation construction and chronology."""
import sys, unittest
from pathlib import Path
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from nifty_derivatives.black import black76
from nifty_derivatives.predict_shape import (weekly_windows,interpolated_iv,maturity_nodes,expiry_nodes,
                                                frozen_ar_forecast,shape_comparison)

class ShapeTests(unittest.TestCase):
    def test_calendar_exact_and_firewall(self):
        dates=pd.bdate_range('2021-12-20','2022-01-10')
        t=weekly_windows(dates)
        self.assertEqual(t.date.iloc[0],pd.Timestamp('2021-12-20'))
        self.assertEqual(t.target_date.iloc[0],pd.Timestamp('2021-12-27'))
        self.assertTrue(pd.isna(t.target_date.iloc[1])) # crosses split
        self.assertEqual(t.target_date.iloc[2],pd.Timestamp('2022-01-10'))
        with self.assertRaises(ValueError):weekly_windows(pd.bdate_range('2024-12-30','2025-01-10'))

    def test_strike_no_extrapolation_or_bad_gap(self):
        self.assertAlmostEqual(interpolated_iv([-.02,.02],[.25,.15],0),.20)
        self.assertTrue(np.isnan(interpolated_iv([-.03,.03],[.25,.15],0)))
        self.assertTrue(np.isnan(interpolated_iv([-.02,.02],[.25,.15],.03)))
        self.assertTrue(np.isnan(interpolated_iv([-.02,.02],[np.nan,.15],0)))

    def test_maturity_variance_not_iv_interpolation(self):
        s=[(20,{0.:.2},'future'),(40,{0.:.3},'parity')]
        v,b=maturity_nodes(s,30,(0.,));self.assertAlmostEqual(v[0.],np.sqrt((.5*20*.04+.5*40*.09)/30));self.assertEqual(b,'mixed')
        self.assertIsNone(maturity_nodes(s,50,(0.,))[0]);self.assertIsNone(maturity_nodes(s,30,(0.,),max_gap=10)[0])

    def test_maturity_wings_joint_support(self):
        s=[(20,{-.05:.3,.05:np.nan},'future'),(40,{-.05:.3,.05:.2},'parity')]
        self.assertIsNone(maturity_nodes(s,30,(-.05,.05))[0])

    def test_otm_IV_nodes(self):
        F=100;T=30/365;D=.99
        k=np.array([-.06,-.04,-.01,.01,.04,.06]); strikes=F*np.exp(k); vols=.2-.5*k
        kinds=np.where(k<0,'PE','CE');prices=black76(F,strikes,T,vols,D,kinds)
        frame=pd.DataFrame({'strike':strikes,'option_type':kinds,'close':prices})
        n=expiry_nodes(frame,F,T,D)
        for target in (-.05,0.,.05):self.assertAlmostEqual(n[target],.2-.5*target,places=8)

    def test_fit_never_uses_validation_outcomes(self):
        n=45;x=np.linspace(.01,.1,n);y=.02+.5*x
        f=pd.DataFrame({'period':['development']*40+['validation']*5,'term':x,'term_target':y})
        fit,preds=frozen_ar_forecast(f,'term'); f.loc[f.period=='validation','term_target']=100
        changed,preds2=frozen_ar_forecast(f,'term')
        self.assertEqual(fit,changed);self.assertAlmostEqual(fit['slope'],.5);np.testing.assert_allclose(preds['ar1'],preds2['ar1'])

    def test_eval_keeps_missing_slots(self):
        dates=pd.date_range('2021-01-04',periods=65,freq='W-MON');x=np.linspace(.02,.08,len(dates))
        f=pd.DataFrame({'date':dates,'period':np.where(dates.year<=2021,'development','validation'),'skew':x,'skew_target':.03+.2*x})
        f.loc[53,'skew_target']=np.nan
        summary=shape_comparison(f,'skew');n=int(f.period.eq('validation').sum())
        self.assertEqual(summary['attempted_validation'],n);self.assertEqual(summary['paired_validation'],n-1)
        self.assertEqual(summary['paired']['persistence']['mae_delta_blocks']['2']['grid_length'],n)
        self.assertLess(summary['metrics']['ar1']['mae_iv_points'],1e-10)
        self.assertEqual(summary['metrics']['persistence']['directional_predictions'],0)
        self.assertIsNone(summary['metrics']['persistence']['directional_accuracy_on_predictions'])

if __name__=='__main__':unittest.main()
