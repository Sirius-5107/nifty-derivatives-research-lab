"""Artificial fixtures for residual chronology and held strike isolation."""
import sys,unittest
from pathlib import Path
import numpy as np
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from nifty_derivatives.black import black76
from nifty_derivatives.predict_residual import batch_iv,enrich,held_strikes,training,quadratic_fit,residual_values,endpoints,weekly_dates,analyze

class ResidualTests(unittest.TestCase):
    def test_vector_iv(self):
        K=np.array([95.,100.,105.]);side=np.array(['PE','CE','CE']);vol=np.array([.22,.2,.19]);p=black76(100.,K,.1,vol,.99,side)
        np.testing.assert_allclose(batch_iv(p,100.,K,.1,.99,side),vol,atol=1e-10)
        self.assertTrue(np.isnan(batch_iv(np.zeros(3),100.,K,.1,.99,side)).all())
    def test_group_holdout_invariant(self):
        K=np.arange(80.,123.,2.);rows=[]
        for k in K:
            for side in ('CE','PE'):
                rows.append({'strike':k,'option_type':side,'close':float(black76(100.,k,.1,.21,.99,side))})
        g=pd.DataFrame(rows); held=held_strikes(g); x=enrich(g,100.,.1,.99)
        a=quadratic_fit(training(x,100.,.1,.99,held));
        g.loc[g.strike.isin(held),'close']*=1.1
        xx=enrich(g,100.,.1,.99);b=quadratic_fit(training(xx,100.,.1,.99,held))
        np.testing.assert_allclose(a,b,atol=1e-10)
        self.assertFalse(set(training(xx,100.,.1,.99,held).K)&set(held))
    def test_boundaries(self):
        d=pd.bdate_range('2021-12-20','2022-01-10');self.assertEqual(endpoints(d,0,5),d[5]);self.assertIsNone(endpoints(d,5,5));self.assertEqual(weekly_dates(d)[1],d[5])
    def test_future_coefficients_invariant_to_validation(self):
        dates=pd.bdate_range('2021-01-04',periods=12,freq='5B').append(pd.bdate_range('2022-01-03',periods=12,freq='5B'))
        rows=[];attempts=[]
        for h in (1,5,10):
            for i,d in enumerate(dates):
                a=.01*(i%5-2);b=.5*a
                rows.append(dict(date=d,horizon=h,kind='CE',k=.01,dte=30,quadratic_t=a,quadratic_future=b,ssvi_t=a,ssvi_future=b));attempts.append(dict(date=d,horizon=h))
        x=pd.DataFrame(rows);a=analyze(x,pd.DataFrame(attempts));x.loc[x.date.dt.year==2022,'quadratic_future']+=1
        b=analyze(x,pd.DataFrame(attempts));self.assertEqual(a['quadratic/5']['coefficients_development'],b['quadratic/5']['coefficients_development'])
