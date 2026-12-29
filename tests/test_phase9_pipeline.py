"""Synthetic end-to-end Phase 9A contracts, charges, gates and attrition."""
import unittest
import runpy
from datetime import date,timedelta
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
import pandas as pd
from nifty_derivatives.historical_costs import HistoricalCosts
from nifty_derivatives.portfolio_ledger import ContractMark,PortfolioSession,PortfolioDecision,portfolio_episode
from nifty_derivatives.futures_ledger import Funding
from nifty_derivatives.verified_metadata import VerifiedCalendar,CalendarEvidence,VerifiedContractMaster,ContractEvidence
from nifty_derivatives.phase9_inputs import normalize_source,load_authorized_source
from nifty_derivatives.economic_study import _stats,run_economic_study

class Phase9Tests(unittest.TestCase):
    def test_ledger_charges_at_execution_not_signal_date(self):
        dates=[date(2024,9,30),date(2024,10,1),date(2024,10,3)]
        expiry=date(2024,10,31);cost=HistoricalCosts(option_slippage_bps=15)
        sessions=[PortfolioSession(d,i,{"o":ContractMark("option",p,25,expiry)}) for i,(d,p) in enumerate(zip(dates,[120.,100.,80.]))]
        one=portfolio_episode(sessions,[PortfolioDecision(dates[0],{"o":-1})],
                              mark_proxy="synthetic",costs=cost,initial_cash=100000)
        sell=cost.breakdown(dates[1],"option",-1,25,100.)
        buy=cost.breakdown(dates[2],"option",1,25,80.)
        self.assertEqual(one.gross_pnl,500.)
        self.assertAlmostEqual(one.fees,sell.fee+buy.fee)
        self.assertAlmostEqual(sell.stt,2.5)
        self.assertEqual(sell.stamp_duty,0.)
        self.assertEqual(buy.stt,0.)
        self.assertGreater(buy.stamp_duty,0.)
        self.assertAlmostEqual(one.net_pnl,500-sell.total-buy.total)
        self.assertAlmostEqual(one.reconciliation_error,0.)
    def test_exact_metadata_matches_and_preserves_rejection(self):
        d=date(2024,10,1);expiry=date(2024,10,31)
        cal=VerifiedCalendar([CalendarEvidence(d,True,"artificial")])
        meta=VerifiedContractMaster([ContractEvidence("id","OPTIDX",expiry,expiry,20000,"CE",
                                    d,d,25,.05,"dated_contract_master",d,"artificial")])
        good=dict(date=d,source_id="id",listed_expiry=expiry,strike=20000.,option_type="CE",
                  close=150.,eligible=True,discount=.99)
        missing=dict(good,source_id="different")
        x,a=normalize_source(pd.DataFrame([good,missing]),meta,cal,option=True)
        self.assertEqual(len(x),1)
        self.assertEqual(a["counts"]["metadata_unresolved_or_conflicting"],1)
        self.assertTrue(x.iloc[0].actual_expiry_verified)
    def test_authorization_before_market_data_io(self):
        with TemporaryDirectory() as tmp:
            missing=Path(tmp)/"missing.json"
            with patch("nifty_derivatives.phase9_inputs.pd.read_parquet") as read:
                with self.assertRaisesRegex(ValueError,"reviewed"):
                    load_authorized_source("missing","missing","missing","missing",missing)
                read.assert_not_called()
    def test_candidate_calendar_cannot_be_used_as_verified(self):
        script=Path(__file__).resolve().parents[1]/"scripts"/"phase9_calendar_candidate.py"
        rows=list(runpy.run_path(str(script))["rows"]())
        self.assertEqual(len(rows),1096)
        self.assertEqual(sum(row[1] for row in rows),743)
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/"candidate.csv"
            pd.DataFrame(rows,columns=["date","candidate_is_open","reason","source_ref","review_status"]).to_csv(p,index=False)
            with self.assertRaises(ValueError):
                VerifiedCalendar.from_csv(p)
    def test_partial_historical_calendar_is_not_accepted(self):
        cal=VerifiedCalendar([CalendarEvidence(date(2024,10,1),True,"artificial")])
        with patch("nifty_derivatives.phase9_inputs.reviewed_permission",return_value={"offline_strategy_mark_research_permitted":True,"signal_provenance_reference":"test"}), patch("nifty_derivatives.phase9_inputs.VerifiedCalendar.from_csv",return_value=cal), patch("nifty_derivatives.phase9_inputs.pd.read_parquet") as read:
            with self.assertRaisesRegex(ValueError,"Full 2022-24"):
                load_authorized_source("calendar","master","options","futures","review")
            read.assert_not_called()
    def test_break_even_and_missing(self):
        row=dict(excess_cash=60.,gross=100.,funding_pnl=0.,fees=20.,cash_net=0.,slippage=20.,
                 turnover=10000.,traded=True,drawdown=10.,margin=100.,min_free_cash=500.)
        x=_stats([row])
        self.assertAlmostEqual(x["signed_break_even_total_friction_bps"],80.)
        self.assertAlmostEqual(x["signed_remaining_friction_bps"],60.)
        self.assertEqual(_stats([]),{"n":0})
    def test_holdout_gate(self):
        with self.assertRaisesRegex(ValueError,"sealed"):
            run_economic_study([date(2025,1,1)],{}, {},mark_proxy="synthetic")
if __name__=="__main__":unittest.main()
