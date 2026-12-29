"""Synthetic contracts and outcomes only; no private cache reads."""
import sys
from pathlib import Path
import unittest
import numpy as np
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from phase8_extra_features import guard, delayed_rows, logistic, ridge, scored

class ExtraFeatureTests(unittest.TestCase):
    def test_no_cross_split_or_sealed_targets(self):
        f = pd.DataFrame({'date':pd.to_datetime(['2021-12-31']), 'target_date':pd.to_datetime(['2022-01-03']),
                          'y':[.1]})
        with self.assertRaises(ValueError): guard(f, ['y'])
        f.y=np.nan; guard(f,['y'])
        f.target_date=pd.to_datetime(['2025-01-01'])
        with self.assertRaises(ValueError): guard(f,['y'])
    def test_train_only_not_affected_by_validation_target(self):
        x=np.arange(10.).reshape(-1,1)
        m=np.arange(10)<6; y=np.array([0.,0,0,1,1,1,1,1,1,1])
        p=logistic(x,y,m); r=ridge(x,y,m)
        y[~m]=99.
        np.testing.assert_allclose(logistic(x,y,m),p)
        np.testing.assert_allclose(ridge(x,y,m),r)
        self.assertLess(p[0],p[-1])
    def test_exact_contract_join_and_missing_endpoints(self):
        f=pd.DataFrame({'date':pd.to_datetime(['2022-01-03']*3),
                        'target_date':pd.to_datetime(['2022-01-04','2022-01-10','2022-01-10']),
                        'expiry':pd.to_datetime(['2022-02-24']*3),'strike':[100,100,110],
                        'kind':['CE']*3,'horizon':[1,5,5],
                        'quadratic_t':[.01,.01,.03],'quadratic_future':[.004,.002,.01]})
        a=delayed_rows(f,5,'quadratic')
        self.assertEqual(len(a),2)
        self.assertEqual(a.entry.notna().sum(),1)
        self.assertAlmostEqual(a.loc[a.entry.notna(),'entry'].iloc[0],.4)
        with self.assertRaises(ValueError):
            f.loc[1,'quadratic_t']=.02; delayed_rows(f,5,'quadratic')
    def test_proper_scores_common_support(self):
        d=pd.date_range('2022-01-03',periods=20,freq='W-MON'); y=np.array([0.,1.]*10)
        a=.1+.8*y; a[0]=np.nan
        q=scored(d,y,{'baseline':np.repeat(.5,20),'candidate':a},'baseline',d,binary=True)
        self.assertEqual(q['paired_dates'],19)
        self.assertAlmostEqual(q['models']['candidate']['brier'],.01)
        self.assertLess(q['models']['candidate']['brier'],q['models']['baseline']['brier'])

if __name__=='__main__':unittest.main()
