"""Synthetic tests of predictive variance design, no market data."""
import sys
import unittest
from pathlib import Path
import numpy as np
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from nifty_derivatives.black import black76
from nifty_derivatives.predict_variance import (atm_variance,constant_maturity,causal_ewma,
    fit_gap,observation_grid,score,TARGET_DAYS)


class PredictVarianceTest(unittest.TestCase):
    def test_ewma_prefix_and_gap(self):
        r=np.r_[np.repeat(.01,22),np.nan,np.repeat(.02,21)]
        v=causal_ewma(r)
        self.assertTrue(np.isnan(v[18]));self.assertAlmostEqual(v[19],.0252)
        self.assertTrue(np.isnan(v[41]));self.assertAlmostEqual(v[42],.1008)
        altered=r.copy();altered[35:]=1
        np.testing.assert_allclose(v[:35],causal_ewma(altered)[:35],equal_nan=True)

    def test_constant_maturity_parity_interpolation(self):
        date=pd.Timestamp('2022-01-03');rows=[]
        for days,vol in ((20,.2),(40,.3)):
            for k in (98.,100.,102.):
                for kind in ('CE','PE'):
                    rows.append({'date':date,'expiry':date+pd.Timedelta(days=days),'strike':k,
                                 'option_type':kind,'close':black76(100,k,days/365,vol,1.,kind)})
        rates=pd.DataFrame({91:[0.]},index=[date]);futures=pd.DataFrame(columns=['close'],index=pd.MultiIndex.from_tuples([],names=['date','expiry']))
        frame=pd.DataFrame(rows)
        got=constant_maturity(frame,date,rates,futures)
        want=np.interp(TARGET_DAYS,[20,40],[.04*20,.09*40])/TARGET_DAYS
        self.assertAlmostEqual(got['iv_variance_annual'],want,places=9)
        self.assertEqual(got['lower_forward'],'parity');self.assertEqual(got['upper_forward'],'parity')
        self.assertEqual(constant_maturity(frame.loc[frame.expiry.eq(date+pd.Timedelta(days=20))],date,rates,futures)['iv_status'],'no_valid_bracket')

    def test_atm_needs_two_sides(self):
        x=pd.DataFrame([{'strike':99.,'option_type':'PE','close':black76(100,99,.1,.2,1.,'PE')}])
        self.assertIsNone(atm_variance(x,100,.1,1.))

    def test_target_split_guard_weekly_and_no_fill(self):
        dates=pd.bdate_range('2021-12-27','2022-02-28');r=np.full(len(dates),.01);r[10]=np.nan
        x=observation_grid(dates,r,h=3)
        self.assertTrue(x.loc[x.date.eq('2021-12-30'),'realized_variance_annual'].isna().all())
        self.assertTrue(x.loc[x.date.eq(dates[8]),'realized_variance_annual'].isna().all())
        self.assertTrue(x.loc[x.date.eq('2021-12-27'),'weekly_selected'].all())
        self.assertFalse(x.loc[x.date.eq('2021-12-28'),'weekly_selected'].any())
        self.assertTrue(x.iloc[-1:].realized_variance_annual.isna().all())
        with self.assertRaises(ValueError):observation_grid(pd.DatetimeIndex(['2025-01-01']),[.01])

    def test_recover_known_gap_fit(self):
        e=np.linspace(.025,.07,100);q=e*np.exp(np.linspace(-1,1,100));y=e*np.exp(.23+.8*np.log(q/e))
        fit=fit_gap(y,e,q);self.assertAlmostEqual(fit.slope,.8,places=5);self.assertAlmostEqual(fit.intercept,.23,places=5)
        b,p=fit.predict(e,q);np.testing.assert_allclose(p,y,rtol=1e-6)
        self.assertGreater(np.mean((b-y)**2),0)

    def test_score_matched_coverage_week_holes(self):
        x=pd.DataFrame({'date':pd.to_datetime(['2022-01-03','2022-01-17','2022-01-24']),
                        'weekly_selected':True,'realized_variance_annual':[.04,.08,.1],
                        'iv_variance_annual':[.06,.08,np.nan],'ewma_variance_annual':[.05,.06,.09],
                        'calibrated_ewma':[.05,.06,.09],'gap_forecast':[.04,.08,np.nan]})
        out=score(x);self.assertEqual(out['grid_slots'],4);self.assertEqual(out['common_targets'],2)
        self.assertEqual(out['availability']['ewma_variance_annual'],3)
        self.assertEqual(out['metrics']['gap_forecast']['rmse_annual_variance'],0)

if __name__=='__main__':unittest.main()
