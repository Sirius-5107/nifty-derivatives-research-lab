from pathlib import Path
import sys
import unittest
from dataclasses import replace
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from nifty_derivatives.flow_execution import Quote,FlowEpisode,fit_flow,choose_side,taker_episode,passive_episode
from nifty_derivatives.dispersion import index_variance,implied_average_correlation,realized_second_moment,dispersion_proxy

def record(i=0,imb=.2,sell=4.,buy=2.):
    return FlowEpisode(3*i,3*i+1,3*i+2,imb,Quote(99,101,3,3),
                       Quote(99,101,3,3),Quote(100,102,3,3),sell,buy)

class TestFlow(unittest.TestCase):
    def test_temporal_fit_prefix_invariance(self):
        rows=[record(i,imb=(i%10)/10) for i in range(100)]
        asof=rows[80].origin
        self.assertEqual(fit_flow(rows,asof),fit_flow(rows[:80],asof))
        modified=rows[:80]+[replace(rows[80],exit_quote=Quote(150,151))]+rows[81:]
        self.assertEqual(fit_flow(rows,asof),fit_flow(modified,asof))
        self.assertEqual(fit_flow(rows,asof)[2],80)
    def test_cross_spread_and_cost(self):
        r=record()
        self.assertAlmostEqual(taker_episode(r,1,.1)['net'],-1.2)
        self.assertAlmostEqual(taker_episode(r,-1,.1)['net'],-3.2)
        self.assertEqual(taker_episode(r,0)['net'],0.)
        self.assertIsNone(taker_episode(r,1,qty=4)['net'])
    def test_queue_volume_not_touch(self):
        self.assertEqual(passive_episode(record(sell=2.5),1)['filled'],0.)
        p=passive_episode(record(sell=3.5),1)
        self.assertAlmostEqual(p['filled'],.5)
        self.assertAlmostEqual(p['net'],.5)
        self.assertEqual(passive_episode(record(sell=4),1,queue_multiplier=2)['filled'],0.)
    def test_forecast_nonfinite_and_cost_gate(self):
        self.assertEqual(choose_side(.02,.03),0)
        self.assertEqual(choose_side(-.04,.03),-1)
        with self.assertRaises(ValueError):choose_side(float('nan'),.03)
        with self.assertRaises(ValueError):Quote(3,2)
    def test_exit_depth_unknown_reject(self):
        r=replace(record(),exit_quote=Quote(100,102,0,3))
        self.assertIsNone(passive_episode(r,1)['net'])

class TestDispersion(unittest.TestCase):
    def test_equicorrelation_oracle(self):
        w=np.array([.5,.5]);vol=np.array([.2,.2]);idx=.03
        self.assertAlmostEqual(implied_average_correlation(w,vol,idx),.5)
        self.assertAlmostEqual(index_variance(w,[[.04,.02],[.02,.04]]),idx)
        p=dispersion_proxy(w,vol,idx,[.04,.04],.024)
        self.assertAlmostEqual(p['proxy'],.006)
        self.assertAlmostEqual(p['realized_average_correlation'],.2)
    def test_synchronized_return_identity(self):
        x=np.arange(24).reshape(8,3)/10000
        w=np.array([.2,.3,.5])
        rv,iv,cov=realized_second_moment(w,x)
        self.assertAlmostEqual(iv,np.mean((x@w)**2)*252)
        np.testing.assert_allclose(rv,np.diag(cov))
    def test_infeasible_inputs(self):
        with self.assertRaises(ValueError):index_variance([.5,.5],[[1,2],[2,1]])
        with self.assertRaises(ValueError):implied_average_correlation([.9,.1],[.2,.2],.0001)
        with self.assertRaises(ValueError):realized_second_moment([.5,.5],[[.1,np.nan]])
if __name__=='__main__':
    unittest.main()
