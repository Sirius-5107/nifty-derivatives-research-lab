import sys
import unittest
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from nifty_derivatives.minimum_variance import (
    HedgeObservation, fit_correction, walk_forward, episode_pnl,
    RoundTripCosts, MIN_OBS, LOOKBACK_OBS, SHRINKAGE_OBS, MAX_CORRECTION,
)


def observations(n=300, slope=-.2, flat=False):
    rows=[]
    start=date(2020,1,1)
    for i in range(n):
        d=start+timedelta(days=i)
        x=0. if flat else ((i%17)-8)*.001
        delta=.4
        rows.append(HedgeObservation(d,d+timedelta(days=1),d+timedelta(days=2),
            "O","F",10.,10+(delta+slope)*x*100,100.,100*(1+x),delta))
    return rows


class MinimumVarianceTests(unittest.TestCase):
    def test_recovers_slope_then_shrinks(self):
        rows=observations()
        fit=fit_correction(rows,rows[-1].exit_on)
        self.assertEqual(fit.status,"ok")
        self.assertEqual(fit.n,LOOKBACK_OBS)
        self.assertAlmostEqual(fit.unshrunk,-.2,places=10)
        self.assertAlmostEqual(fit.correction, -.2*LOOKBACK_OBS/(LOOKBACK_OBS+SHRINKAGE_OBS), places=10)

    def test_high_slope_capped(self):
        rows=observations(slope=3.)
        fit=fit_correction(rows,rows[-1].exit_on)
        self.assertEqual(fit.correction,MAX_CORRECTION)

    def test_cold_and_flat_fallback(self):
        rows=observations(MIN_OBS-1)
        self.assertEqual(fit_correction(rows,rows[-1].exit_on).status,"insufficient_history")
        rows=observations(flat=True)
        fit=fit_correction(rows,rows[-1].exit_on)
        self.assertEqual(fit.status,"degenerate_forward_variance")
        self.assertEqual(fit.correction,0.)

    def test_prefix_invariance(self):
        rows=observations(100); cut=rows[80].decision_on
        prefix=[r for r in rows if r.exit_on<=cut]
        self.assertEqual(fit_correction(rows,cut),fit_correction(prefix,cut))
        changed=prefix+[replace(r,option_exit=20.) for r in rows if r.exit_on>cut]
        self.assertEqual(fit_correction(changed,cut),fit_correction(prefix,cut))
        self.assertLessEqual(fit_correction(rows,cut).latest_exit,cut)

    def test_walk_forward_no_target_outcomes(self):
        rows=observations(100)
        costs=RoundTripCosts()
        start=rows[80].decision_on
        full=walk_forward(rows,start,option_side=1,costs=costs)
        first=walk_forward(rows[:81],start,option_side=1,costs=costs)
        self.assertEqual(full[0],first[0])
        self.assertEqual(len(full),20)
        self.assertEqual(full[0]["training_n"],79)
        self.assertTrue(all(p["latest_training_exit"]<=p["decision_on"] for p in full))
        # First target is changed, but its hedge must be identical.
        modified=rows[:80]+[replace(rows[80],option_exit=19.)]+rows[81:]
        changed=walk_forward(modified,start,option_side=1,costs=costs)
        self.assertEqual(changed[0]["corrected_delta"],full[0]["corrected_delta"])
        self.assertNotEqual(changed[0]["corrected"],full[0]["corrected"])

    def test_rejects_overlap_and_bad_dates(self):
        r=observations(3)[0]
        with self.assertRaises(ValueError):
            replace(r,entry_on=r.decision_on)
        with self.assertRaises(ValueError):
            replace(r,option_exit=-1)
        with self.assertRaises(ValueError):
            fit_correction([r,r],r.exit_on)

    def test_pnl_sign_and_costs(self):
        r=observations(2)[0]
        cost=RoundTripCosts(15,1)
        long=episode_pnl(r,.4,option_side=1,costs=cost)
        short=episode_pnl(r,.4,option_side=-1,costs=cost)
        self.assertAlmostEqual(long["gross"],-short["gross"])
        self.assertAlmostEqual(long["cost"],(15*(r.option_entry+r.option_exit)+abs(.4)*(r.future_entry+r.future_exit))*1e-4)
        self.assertAlmostEqual(long["net"]+short["net"],-2*long["cost"])
        self.assertAlmostEqual(long["net_normalized"],long["net"]/r.future_entry)
        with self.assertRaises(ValueError):
            RoundTripCosts(-1,0)


if __name__ == "__main__":
    unittest.main()
