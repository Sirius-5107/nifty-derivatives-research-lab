import unittest
import sys
from pathlib import Path
from datetime import datetime,timedelta,timezone
from dataclasses import replace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from nifty_derivatives.quote_arbitrage import Quote,static_bound
from nifty_derivatives.event_variance import EventWindow,matched_event_screen
from phase8_quote_event import quote_fixtures,event_fixture


class QuoteTests(unittest.TestCase):
    def setUp(self):
        t=datetime(2020,1,6,9,30,tzinfo=timezone.utc)
        self.q=Quote('c100','TEST',t+timedelta(days=30),t,100,'CE',4,4.1,10,12,25)
        self.a=dict(as_of=t,discount_low=.99,discount_high=1.,max_age_seconds=1,
                    execution_fee_per_leg_lot=1,max_settlement_cost_per_leg_lot=2)
    def test_box_payoff_and_cost(self):
        def q(k,s,p):
            return replace(self.q,contract_id=str(k)+s,strike=k,kind=s,bid=p,ask=p)
        legs=((q(100,'CE',4),1),(q(105,'CE',2),-1),(q(105,'PE',5),1),(q(100,'PE',3),-1))
        r=static_bound(legs,**self.a)
        self.assertEqual(r.minimum_payoff,125)
        self.assertEqual(r.maximum_payoff,125)
        self.assertAlmostEqual(r.minimum_present_value_net,(125-8)*.99-100-4)
        self.assertTrue(r.candidate)
    def test_unbounded_short_call(self):
        r=static_bound(((self.q,-1),),**self.a)
        self.assertEqual(r.minimum_payoff,float('-inf'))
        self.assertFalse(r.candidate)
    def test_missing_depth_or_stale(self):
        q=replace(self.q,bid_lots=0)
        self.assertEqual(static_bound(((q,-1),),**self.a).capacity_lots,0)
        with self.assertRaisesRegex(ValueError,'stale'):
            static_bound(((replace(q,observed_at=q.observed_at-timedelta(seconds=2)),-1),),**self.a)
    def test_same_expiry_and_multiplier(self):
        q=replace(self.q,contract_id='different',strike=105,lot_size=50)
        with self.assertRaisesRegex(ValueError,'multiplier'):static_bound(((self.q,1),(q,-1)),**self.a)
    def test_synthetic_fixtures(self):
        x=quote_fixtures()
        self.assertEqual(x['coherent']['positive_bound_count'],0)
        self.assertEqual(x['mid_only']['positive_bound_count'],0)
        self.assertGreater(x['mid_only']['mid_counterfactual_count'],0)
        self.assertGreater(x['rich_center']['positive_bound_count'],0)
        self.assertEqual(x['no_depth']['positive_bound_count'],0)
        self.assertEqual(x['stale']['positive_bound_count'],0)


class EventTests(unittest.TestCase):
    def test_variance_bracket(self):
        t=datetime(2020,1,6,16,tzinfo=timezone.utc)
        w=EventWindow(t,t+timedelta(days=7),t+timedelta(days=14),.2,.2,.04)
        self.assertAlmostEqual(w.implied_variance,.04)
    def test_causal_matching(self):
        x=event_fixture(.025)
        m=matched_event_screen(x)
        self.assertGreater(m['matched_count'],40)
        by={w.origin.isoformat():w for w in x}
        self.assertTrue(all(by[r['control']].far<=by[r['origin']].origin for r in m['matches']))
        self.assertEqual(len({r['control'] for r in m['matches']}),m['matched_count'])
        self.assertGreater(m['means']['incremental_premium'],.02)
        self.assertLess(abs(matched_event_screen(x,placebo=True)['means']['incremental_premium']),.004)
    def test_event_not_known(self):
        x=event_fixture(.025)
        w=next(v for v in x if v.event_eligible)
        w=replace(w,known_at=w.origin+timedelta(days=1))
        r=matched_event_screen([w])
        self.assertEqual(r['target_count'],0)
        self.assertEqual(r['unpublished_or_off_bracket'],1)


if __name__=='__main__':unittest.main()
