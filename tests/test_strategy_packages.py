import sys
from pathlib import Path
import unittest
from dataclasses import replace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from phase5_synthetic import synthetic_calendar,COSTS
from nifty_derivatives.strategy_packages import select_package,run_package,fixed_direction
from nifty_derivatives.strategy_study import run_study
from nifty_derivatives.futures_ledger import Funding

class PackageTests(unittest.TestCase):
    def setUp(self):
        c,s=synthetic_calendar()
        self.path=[s[d] for d in c[:6]]
        self.origin=self.path[0]
    def test_exact_legs_and_signs(self):
        a=select_package(self.origin,'variance')
        self.assertEqual([l.lots for l in a],[1,-1,-1,1])
        self.assertEqual([l.lots for l in select_package(self.origin,'variance',-1)],[-1,1,1,-1])
        self.assertEqual(len({l.expiry for l in select_package(self.origin,'term')}),2)
        self.assertEqual(len(select_package(self.origin,'skew')),4)
        expiry=self.origin.chains[1].expiry
        b=select_package(self.origin,'residual',residual=(expiry,100.,'CE'))
        self.assertEqual([l.strike for l in b],[98.,100.,102.])
        self.assertEqual([l.lots for l in b],[1,-2,1])
    def test_roundtrip_net_and_delay(self):
        a=select_package(self.origin,'skew')
        r=run_package(self.path,a,hedge=False,costs=COSTS['illustrative'],mark_proxy='synthetic')
        self.assertTrue(all(t.day>self.path[0].day for t in r.trades))
        self.assertTrue(all(t.day==self.path[1].day or t.day==self.path[-1].day for t in r.trades))
        self.assertAlmostEqual(r.net_pnl,r.gross_pnl-r.fees-r.slippage)
        self.assertAlmostEqual(r.reconciliation_error,0)
        self.assertEqual(len(r.timeline[-1].positions),0)
    def test_failed_mark_no_replacement(self):
        a=select_package(self.origin,'variance')
        s=self.path[2]
        s=replace(s,chains=())
        with self.assertRaises(ValueError):
            run_package(self.path[:2]+[s]+self.path[3:],a,mark_proxy='synthetic')
    def test_cash_control_and_fixed_threshold(self):
        self.assertEqual(fixed_direction(.001,'variance'),0)
        r=run_package(self.path,(),mark_proxy='synthetic')
        self.assertEqual(r.net_pnl,0)
        self.assertFalse(r.trades)
    def test_paired_comparison(self):
        c=[s.day for s in self.path]
        d=self.origin.day
        sig={d:{'variance':.02,'skew':.01,'term':-.01,'residual':.01,
                'residual_contract':(self.origin.chains[1].expiry,100.,'CE')}}
        r=run_study(c,{s.day:s for s in self.path},sig,cost_scenarios={'zero':COSTS['zero']},
                   mark_proxy='synthetic',funding=Funding(),initial_cash=10000,short_margin_fraction=.2)
        self.assertTrue(all(x['status']=='ok' for x in r['rows']))
        self.assertEqual(len(r['rows']),28)
        self.assertTrue(all(x['common_dates']==1 for x in r['summary']))
if __name__=='__main__':unittest.main()
