"""Hand-computed futures ledger tests (synthetic marks only)."""
import sys
import unittest
from pathlib import Path
from dataclasses import replace
from datetime import date, timedelta
from math import expm1

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from nifty_derivatives.futures_ledger import (FutureMark,SessionMark,HedgeDecision,
    LedgerCosts,Funding,round_lots,futures_hedge_episode)


BASE=date(2024,1,2)
EXPIRY=date(2024,2,22)

def fixture():
    sessions=[SessionMark(BASE+timedelta(days=i),i,p,{"a":FutureMark(f,5,EXPIRY)},100)
              for i,(p,f) in enumerate(zip((3.,4.,7.,8.),(99.,100.,108.,110.)))]
    decisions=[HedgeDecision(sessions[0].day,"a",.5),HedgeDecision(sessions[1].day,"a",.75)]
    return sessions,decisions

def run(s,ds,option_lots=-2,**kwargs):
    return futures_hedge_episode(s,ds,option_lots,10,EXPIRY,
                                  mark_proxy="synthetic daily mark proxy",**kwargs)


class FuturesLedgerTests(unittest.TestCase):
    def test_hand_calculated_fee_slippage_turnover(self):
        s,ds=fixture()
        costs=LedgerCosts(option_fee_per_lot=1.,futures_fee_per_lot=2.,
                          option_slippage_bps=10.,futures_slippage_bps=10.)
        r=run(s,ds,costs=costs)
        self.assertEqual(r.option_pnl,-80.)
        self.assertEqual(r.future_pnl,110.)
        self.assertEqual(r.gross_pnl,30.)
        self.assertEqual(r.fees,16.)
        self.assertEqual(r.option_turnover,240.)
        self.assertEqual(r.futures_turnover,3190.)
        self.assertAlmostEqual(r.slippage,3.43)
        self.assertAlmostEqual(r.net_pnl,10.57)
        self.assertAlmostEqual(r.reconciliation_error,0.)
        self.assertEqual([d.future_lots for d in r.timeline],[2,3,0])
        self.assertEqual([d.future_mtm for d in r.timeline],[0.,80.,30.])
        self.assertEqual([d.premium_cashflow for d in r.timeline],[80.,0.,-160.])
        self.assertAlmostEqual(r.timeline[-1].equity,r.net_pnl)
        self.assertIn("synthetic",r.mark_proxy)

    def test_signed_long_short_mirror_no_cost(self):
        s,ds=fixture();short=run(s,ds);long=run(s,ds,option_lots=2)
        self.assertEqual(short.net_pnl,-long.net_pnl)
        self.assertEqual(long.future_pnl,-110.)
        self.assertEqual([d.future_lots for d in long.timeline],[-2,-3,0])

    def test_decision_lag_and_later_mark_mutation(self):
        s,ds=fixture();r=run(s,ds)
        s[-1]=replace(s[-1],option_price=20.,futures={"a":FutureMark(300.,5,EXPIRY)})
        changed=run(s,ds)
        self.assertEqual(r.timeline[:-1],changed.timeline[:-1])
        self.assertEqual([t.lots for t in r.trades],[t.lots for t in changed.trades])
        self.assertNotEqual(r.net_pnl,changed.net_pnl)
        wrong=[replace(ds[0],as_of=s[1].day),ds[1]]
        with self.assertRaisesRegex(ValueError,"Decision date"):
            run(s,wrong)

    def test_missing_old_mark_and_execution_mark(self):
        s,ds=fixture()
        missing=s.copy();missing[-1]=replace(s[-1],futures={})
        with self.assertRaisesRegex(ValueError,"Missing explicit future mark"):
            run(missing,ds)
        missing=s.copy();missing[1]=replace(s[1],futures={})
        with self.assertRaisesRegex(ValueError,"Missing explicit future mark"):
            run(missing,ds[:1]+[HedgeDecision(s[1].day,None,0.)])

    def test_known_calendar_gap(self):
        s,ds=fixture();s[2]=replace(s[2],session=22)
        with self.assertRaisesRegex(ValueError,"Missing or unordered known"):
            run(s,ds)

    def test_roll_has_two_legs_and_no_artificial_price_jump(self):
        s,ds=fixture()
        # b quotes far above a. Roll at day 2; a enters at 100, exits at 108.
        s[1]=replace(s[1],futures={**s[1].futures,"b":FutureMark(195.,10,EXPIRY)})
        s[2]=replace(s[2],futures={**s[2].futures,"b":FutureMark(200.,10,EXPIRY)})
        s[3]=replace(s[3],futures={"b":FutureMark(203.,10,EXPIRY)})
        ds[1]=replace(ds[1],contract="b",delta=.5)
        r=run(s,ds)
        self.assertEqual(r.future_pnl,110.)
        self.assertEqual([(t.contract,t.lots,t.purpose) for t in r.trades if t.instrument=="futures"],
                         [("a",2,"open"),("a",-2,"roll_exit"),("b",1,"roll_entry"),("b",-1,"close")])
        missing=s.copy();missing[2]=replace(s[2],futures={"b":s[2].futures["b"]})
        with self.assertRaisesRegex(ValueError,"Missing explicit future mark"):
            run(missing,ds)

    def test_lot_change_and_expiry_boundary_rejected(self):
        s,ds=fixture()
        s[-1]=replace(s[-1],futures={"a":FutureMark(110.,7,EXPIRY)})
        with self.assertRaisesRegex(ValueError,"amendment"):
            run(s,ds)
        s,ds=fixture();s[0]=replace(s[0],futures={"a":FutureMark(99.,5,s[1].day)})
        with self.assertRaisesRegex(ValueError,"on/after its expiry"):
            run(s,ds)

    def test_rounding_and_unhedged_case(self):
        self.assertEqual(round_lots(7.5,5),2);self.assertEqual(round_lots(-7.5,5),-2)
        self.assertEqual(round_lots(2.499,5),0)
        s,ds=fixture();unhedged=[HedgeDecision(d.as_of,None,0.) for d in ds]
        r=run(s,unhedged)
        self.assertEqual(r.net_pnl,-80.)
        self.assertEqual(r.futures_turnover,0.)

    def test_margin_credit_and_debit_funding(self):
        s,ds=fixture()
        # Short earns 80 premium and posts 100 future + 200 option margin.
        # First overnight free cash for 500 initial cash = 280.
        f=Funding(credit_rate=.05,debit_rate=.1,future_margin_fraction=.1,
                  model_short_option_margin=True,enforce_free_cash=True)
        r=run(s,ds,funding=f,initial_cash=500.)
        self.assertAlmostEqual(r.timeline[0].margin,300.)
        self.assertAlmostEqual(r.timeline[0].free_cash,280.)
        self.assertAlmostEqual(r.timeline[1].interest,280.*expm1(.05/365.))
        self.assertAlmostEqual(r.peak_margin,362.)
        self.assertAlmostEqual(r.net_pnl,r.gross_pnl+r.funding_pnl)
        with self.assertRaisesRegex(ValueError,"Insufficient modeled free cash"):
            run(s,ds,funding=f)
        debit=run(s,ds,funding=replace(f,enforce_free_cash=False))
        self.assertAlmostEqual(debit.timeline[1].interest,-220.*expm1(.1/365.))
        self.assertLess(debit.funding_pnl,0.)
        s[1]=replace(s[1],short_option_margin_per_lot=None)
        with self.assertRaisesRegex(ValueError,"Missing explicit short-option"):
            run(s,ds,funding=f,initial_cash=500.)

    def test_explicit_proxy_and_known_lot_required(self):
        s,ds=fixture()
        with self.assertRaisesRegex(ValueError,"Explicit mark proxy"):
            futures_hedge_episode(s,ds,-2,10,EXPIRY,mark_proxy="")
        with self.assertRaisesRegex(ValueError,"documented positive lot"):
            futures_hedge_episode(s,ds,-2,0,EXPIRY,mark_proxy="synthetic")
        with self.assertRaisesRegex(ValueError,"Future lot"):
            FutureMark(100.,float("nan"),EXPIRY)

if __name__=="__main__":
    unittest.main()
