"""Phase 5 cohort and adapter checks, entirely artificial fixtures."""
import sys, unittest, tempfile, json
from dataclasses import replace
from datetime import date,timedelta
from pathlib import Path
import pandas as pd
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from phase5_synthetic import synthetic_calendar,COSTS
from nifty_derivatives.hedge_study import choose_pair,monthly_decisions,compare_episode,summarize
from nifty_derivatives.hedge_pipeline import make_pair_episodes,run_calendar
from nifty_derivatives.hedge_data import reviewed_permission,snapshots_from_frames,load_verified_inputs
from nifty_derivatives.contract_metadata import LotResolver,LotInterval,ContractKey
from nifty_derivatives.futures_ledger import FutureMark

class HedgeCohortTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.calendar,cls.snapshots=synthetic_calendar()
        cls.s=[cls.snapshots[d] for d in cls.calendar[:7]]

    def test_pair_selection_and_monthly_schedule(self):
        p=choose_pair(self.s[0].chains,self.s[0].day)
        self.assertEqual(p.expiry,self.s[0].day+timedelta(days=32));self.assertEqual(p.strike,100)
        self.assertEqual(monthly_decisions(self.calendar),(0,7,14,21))

    def test_fixed_path_and_no_lookahead(self):
        eps,fail=make_pair_episodes(self.s,models=('black_observed',),mark_proxy='fixture');self.assertEqual(len(eps),2);self.assertFalse(fail)
        # terminal option premiums change without changing prior decisions
        altered=self.s.copy(); final=altered[-1]; altered[-1]=replace(final,chains=tuple(replace(c,marks=tuple(replace(m,price=m.price+1) for m in c.marks)) for c in final.chains))
        eps2,fail2=make_pair_episodes(altered,models=('black_observed',),mark_proxy='fixture')
        self.assertFalse(fail2);self.assertEqual(eps[0].decisions,eps2[0].decisions)
        self.assertEqual(eps[0].strike,eps2[0].strike)
        self.assertNotEqual(eps[0].sessions[-1].option_price,eps2[0].sessions[-1].option_price)

    def test_missing_selected_contract_no_replacement(self):
        s=self.s.copy();p=choose_pair(s[0].chains,s[0].day);d=s[-1]
        s[-1]=replace(d,chains=tuple(replace(c,marks=tuple(m for m in c.marks if not (c.expiry==p.expiry and m.strike==p.strike and m.kind=='CE'))) for c in d.chains))
        eps,failed=make_pair_episodes(s,models=('black_observed',),mark_proxy='fixture')
        self.assertEqual([x.side for x in eps],['PE']);self.assertIn('CE',failed)

    def test_missing_month_start_not_replaced(self):
        snapshots=dict(self.snapshots);del snapshots[self.calendar[0]]
        r=run_calendar(self.calendar,snapshots,models=('black_observed',),mark_proxy='fixture',scales=(1,))
        self.assertEqual(r['attempts'][0]['status'],'missing known session snapshot');self.assertEqual(len(r['attempts']),4)
        self.assertEqual(len({x['as_of'] for x in r['rows']}),3)

    def test_future_multiplier_amendment_fails_before_simulation(self):
        s=self.s.copy();d=s[3];s[3]=replace(d,futures={k:replace(v,lot_size=v.lot_size*2) for k,v in d.futures.items()})
        eps,fail=make_pair_episodes(s,models=('black_observed',),mark_proxy='fixture')
        self.assertFalse(eps);self.assertIn('multiplier amendment',fail['CE'])

    def test_matched_coverage_and_signed_ranking(self):
        eps,_=make_pair_episodes(self.s,models=('black_observed',),mark_proxy='fixture');ep=eps[0]
        ep=replace(ep,model_failures={'challenger':'synthetic absent fit'})
        rows=compare_episode(ep,('black_observed','challenger'),scales=(1,),cost_scenarios={'zero':COSTS['zero']})
        out=summarize(rows,('black_observed','challenger'))
        g=out['CE/-1/zero'];self.assertEqual(g['planned'],1);self.assertEqual(g['common'],0);self.assertEqual(g['models']['challenger']['failed'],1)
        self.assertEqual(g['models']['black_observed']['pairwise']['n'],1)
        self.assertAlmostEqual(out['CE/1/zero']['models']['black_observed']['own']['net_mean'],-g['models']['black_observed']['own']['net_mean'])

    def test_permission_before_price_io(self):
        with tempfile.TemporaryDirectory() as d:
            nonexistent=Path(d)/'missing'
            with self.assertRaisesRegex(ValueError,'reviewed data-use record'):load_verified_inputs(nonexistent,nonexistent,nonexistent,nonexistent,nonexistent)
            p=Path(d)/'review.json';p.write_text(json.dumps(dict(source='test',permission_reference='test',reviewed_by='test',review_date='2024-01-01',calendar_reference='test',contract_reference='test',offline_historical_hedge_research_permitted=False)))
            with self.assertRaisesRegex(ValueError,'not established'):reviewed_permission(p)

    def test_verified_snapshot_uses_lot_evidence_not_default(self):
        d=date(2023,1,3);e=date(2023,2,2)
        common=dict(date=[d.isoformat()],actual_expiry=[e.isoformat()],close=[100.],eligible=[True],actual_expiry_verified=[True])
        f=pd.DataFrame(common);o=pd.DataFrame({**common,'strike':[100.],'option_type':['CE'],'close':[5.],'discount':[.99]})
        mk=lambda key:LotInterval(key,d,d,50,'dated_contract_master',d,'invented fixture')
        resolver=LotResolver([mk(ContractKey('FUTIDX',e))]);s,u=snapshots_from_frames([d],o,f,resolver)
        self.assertEqual(u['option'],1);self.assertFalse(s[d].option_lots)
        resolver=LotResolver([mk(ContractKey('FUTIDX',e)),mk(ContractKey('OPTIDX',e,100.,'CE'))]);s,u=snapshots_from_frames([d],o,f,resolver)
        self.assertEqual(s[d].option_lots[(e,100.,'CE')],50);self.assertEqual(u['option'],0)
        with self.assertRaisesRegex(ValueError,'sealed'):snapshots_from_frames([date(2025,1,1)],o,f,resolver)

if __name__=='__main__':unittest.main()
