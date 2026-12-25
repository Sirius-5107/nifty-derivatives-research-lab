"""Synthetic-only audit fixtures for Phase 4 adapters, split isolation and causality."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import sys

import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
sys.path.insert(0,str(ROOT/"scripts"))

from nifty_derivatives.baseline import Mark
from nifty_derivatives.black import black76
from nifty_derivatives.empirical import Chain, prep, fit_snapshot, evaluate
from nifty_derivatives.market_data import (candidate_chains, discount,
    external_forward, option_year, quarterly_dates, source_futures, source_rates)
from nifty_derivatives.variance import (Garch, LogSV, ewma, future_realized,
    kalman_logsv, particle_logsv, rolling, score_forecasts)
from phase4_pricing import known_sessions, previous_known_session, experiment


class Adapters(unittest.TestCase):
    def test_sealed_final_year_rejected_before_io(self):
        # Nonexistent root verifies rejection precedes any read.
        with self.assertRaisesRegex(ValueError, "sealed"):
            option_year(Path("nonexistent-local-path"), 2025)

    def test_duplicate_option_keys_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "data/processed/options"
            folder.mkdir(parents=True)
            pd.DataFrame(dict(date=["2024-01-01"]*2,
                              expiry=["2024-02-01"]*2,
                              strike=[100.0]*2, option_type=["CE"]*2,
                              close=[2.0]*2, preliminary_eligible=[True]*2)
                         ).to_parquet(folder/"NIFTY_options_2024.parquet")
            with self.assertRaisesRegex(ValueError, "Invalid option keys"):
                option_year(tmp, 2024)

    def test_discount_as_of_and_no_extrapolation(self):
        d = pd.Timestamp("2024-01-01")
        r = pd.DataFrame({91:[0.04], 182:[0.05], 364:[0.06]}, index=[d])
        self.assertAlmostEqual(discount(r, d, 30), np.exp(-0.04*30/365))
        self.assertAlmostEqual(discount(r, d, 91), np.exp(-0.04*91/365))
        self.assertAlmostEqual(discount(r, d, 182), np.exp(-0.05*182/365))
        interp = np.interp(100,[91,182],[-0.04*91/365,-0.05*182/365])
        self.assertAlmostEqual(discount(r, d, 100), np.exp(interp))
        self.assertIsNone(discount(r, d+pd.Timedelta(days=1), 30))
        self.assertIsNone(discount(r, d, 365))
        r.loc[d, 182] = np.nan
        self.assertIsNone(discount(r, d, 100))

    def test_rates_future_availability_and_age(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/"data/processed/rates"; folder.mkdir(parents=True)
            pd.DataFrame({"date":["2024-01-05"]*3,
                "available_date":["2024-01-04","2024-01-06","2023-12-01"],
                "tenor_days":[91,182,364],"zero_rate_cc":[0.04,0.05,0.06],
                "age_days":[1,0,35]}).to_csv(folder/"tbill_daily.csv",index=False)
            r=source_rates(tmp); d=pd.Timestamp("2024-01-05")
            self.assertIsNotNone(discount(r,d,30))
            self.assertIsNone(discount(r,d,182))
            self.assertIsNone(discount(r,d,364))

    def test_futures_anchor_exact_actual_expiry_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/"data/processed/futures"; folder.mkdir(parents=True)
            pd.DataFrame({"date":["2024-01-05"]*2,
                 "expiry":["2024-01-25","2024-02-29"],
                 "actual_expiry":["2024-01-24","2024-02-29"],
                 "close":[100.,103.],"lot_size":[50,50],
                 "non_expiry_mark_eligible":[True,False]}).to_parquet(
                    folder/"nifty_futures_daily.parquet")
            f=source_futures(tmp);d=pd.Timestamp("2024-01-05")
            self.assertEqual(external_forward(f,d,pd.Timestamp("2024-01-24")),100.0)
            self.assertIsNone(external_forward(f,d,pd.Timestamp("2024-01-25")))
            self.assertIsNone(external_forward(f,d,pd.Timestamp("2024-02-29")))

    def test_quarterly_sampling_and_chain_coverage(self):
        dates=pd.to_datetime(["2024-02-05","2024-02-01","2024-05-02","2024-08-02","2024-11-06"])
        self.assertEqual(quarterly_dates(pd.DataFrame({"date":dates})),
                         list(dates[[1,2,3,4]]))
        d=dates[1]; rows=[]
        for days,n in [(9,12),(10,12),(21,11),(27,13),(64,15)]:
            for k in range(90,90+n):
                for kind in ("CE","PE"):
                    rows.append((d,d+pd.Timedelta(days=days),float(k),kind,1.,True))
        x=pd.DataFrame(rows,columns=["date","expiry","strike","option_type","close","preliminary_eligible"])
        r=pd.DataFrame({91:[0.05],182:[0.05],364:[0.05]},index=[d])
        # 10 nearer bucket midpoint than 9; 21 fails 12-strike requirement.
        got=[z[0] for z in candidate_chains(x,d,r)]
        self.assertEqual(got,[10,27,64])


class PricingIsolation(unittest.TestCase):
    @staticmethod
    def chain(forward=None, T=30/365):
        f=100.; d=np.exp(-0.04*T); marks=[]
        for k in np.arange(80.,121.,2.):
            for kind in ("CE","PE"):
                marks.append(Mark(k,kind,float(black76(f,k,T,.25,d,kind))))
        return Chain("example",T,d,tuple(marks),forward)

    def test_strike_holdout_perturbation_does_not_change_training_forward_or_predictions(self):
        c=self.chain(); a=prep(c)
        held={m.strike for m in a.target}
        self.assertTrue(held); self.assertFalse(held & {m.strike for m in a.training})
        p=tuple(Mark(m.strike,m.kind,m.price+100.) if m.strike in held else m for m in c.marks)
        b=prep(Chain(c.expiry,c.T,c.D,p))
        self.assertEqual(a.training,b.training)
        self.assertAlmostEqual(a.F,b.F,12)
        self.assertAlmostEqual(a.F,100.,10)
        fits1,_,_=fit_snapshot([a],models=("atm","quadratic"))
        fits2,_,_=fit_snapshot([b],models=("atm","quadratic"))
        aa=evaluate(fits1,[a],models=("atm","quadratic"))
        bb=evaluate(fits2,[b],models=("atm","quadratic"))
        self.assertEqual([r["atm"] for r in aa],[r["atm"] for r in bb])
        self.assertEqual([r["quadratic"] for r in aa],[r["quadratic"] for r in bb])
        self.assertNotEqual([r["observed"] for r in aa],[r["observed"] for r in bb])

    def test_grouping_paired_sides_and_train_cap(self):
        a=prep(self.chain(),max_training_strikes=9)
        tr={m.strike for m in a.training};te={m.strike for m in a.target}
        self.assertEqual(len(tr),9);self.assertFalse(tr&te)
        for k in tr:
            self.assertEqual({m.kind for m in a.training if m.strike==k},{"CE","PE"})

    def test_target_cannot_infer_own_forward(self):
        with self.assertRaisesRegex(ValueError,"independent forward"):
            prep(self.chain(),mode="target")
        x=prep(self.chain(forward=101.),mode="target")
        self.assertEqual(x.F,101.);self.assertEqual(x.training,())
        self.assertGreater(len(x.target),0)
        self.assertEqual(x.forward_source,"external_same_expiry_close")

    def test_prediction_failure_remains_null(self):
        t=prep(self.chain(forward=100.),mode="target")
        rows=evaluate({},[t],models=("atm","heston"))
        self.assertEqual(len(rows),len(t.target))
        self.assertTrue(all(r["atm"] is None and r["heston"] is None for r in rows))


class CalendarCausality(unittest.TestCase):
    def setUp(self):
        self.prev,self.gap,self.target=pd.to_datetime(["2024-02-01","2024-02-02","2024-02-05"])
        self.expiry=pd.Timestamp("2024-02-29")
        self.frame=pd.DataFrame({"date":[self.prev,self.target]})
        self.futures=pd.DataFrame(
            {"close":[100.,101.]},
            index=pd.MultiIndex.from_tuples(
                [(self.prev,self.expiry),(self.target,self.expiry)],names=["date","expiry"]))

    def test_session_union_includes_explicit_gap(self):
        cal=known_sessions(self.frame,self.futures,[self.gap])
        self.assertEqual(list(cal),[self.prev,self.gap,self.target])
        self.assertEqual(previous_known_session(cal,self.target),self.gap)
        self.assertIsNone(previous_known_session(cal,self.prev))
        self.assertIsNone(previous_known_session(cal,pd.Timestamp("2024-02-04")))

    def test_temporal_experiment_rejects_gap_in_both_sources(self):
        cal=known_sessions(self.frame,self.futures,[self.gap])
        with patch("phase4_pricing.raw_chains",return_value=[]), patch("phase4_pricing.fit_snapshot") as fit:
            report,rows=experiment(self.frame,self.target,pd.DataFrame(),self.futures,"temporal",calendar=cal)
        self.assertIn("no adjacent",report["status"]);self.assertEqual(rows,[])
        fit.assert_not_called()

    def test_temporal_experiment_uses_only_previous_session_for_fit(self):
        # No known session between Thursday and Monday in this fixture.
        # In practice a calendar rule decides whether a missing Friday exists.
        cal=known_sessions(self.frame,self.futures)
        prior=[PricingIsolation.chain(forward=100.,T=T) for T in (.04,.16)]
        current=[PricingIsolation.chain(forward=101.,T=.07)]
        def raw(_frame,date,_rates,_futures):
            return prior if date==self.prev else current
        with patch("phase4_pricing.raw_chains",side_effect=raw), patch("phase4_pricing.fit_snapshot",return_value=({}, {}, {})) as fit, patch("phase4_pricing.evaluate",return_value=[{}]) as evaluate_mock:
            report,rows=experiment(self.frame,self.target,pd.DataFrame(),self.futures,"temporal",calendar=cal)
        train=fit.call_args.args[0]
        self.assertEqual([s.F for s in train],[100.,100.])
        self.assertTrue(all(s.training and not s.target for s in train))
        target=evaluate_mock.call_args.args[1]
        self.assertEqual(target[0].F,101.);self.assertEqual(target[0].training,())
        self.assertEqual(report["fit_date"],"2024-02-01")
        self.assertEqual(rows[0]["date"],"2024-02-05")


class VarianceCausality(unittest.TestCase):
    def setUp(self):
        self.r=np.random.default_rng(15).normal(0,.01,120)
        self.r[33]=np.nan
        self.g=Garch(.000002,.07,.9,.0001)
        self.sv=LogSV(np.log(.0001),.90,.12)

    def test_future_return_mutation_preserves_prefix_for_all_estimators(self):
        other=self.r.copy();other[82:]=9*other[82:]
        funcs=[lambda r:rolling(r,20),lambda r:ewma(r,.0001),self.g.forecast,
               lambda r:kalman_logsv(r,self.sv),
               lambda r:particle_logsv(r,self.sv,particles=128,seed=3)[0]]
        for f in funcs:
            np.testing.assert_array_equal(f(self.r)[:82],f(other)[:82])

    def test_missing_return_resets_and_rolling_gap(self):
        ew=ewma(self.r,.0001,decay=.9);ga=self.g.forecast(self.r)
        self.assertTrue(np.isnan(ew[33]) and np.isnan(ga[33]))
        self.assertAlmostEqual(ew[34],.9*.0001+.1*self.r[34]**2)
        self.assertAlmostEqual(ga[34],self.g.omega+self.g.alpha*self.r[34]**2+self.g.beta*self.g.initial)
        ro=rolling(self.r,20)
        self.assertTrue(np.isnan(ro[33:53]).all());self.assertTrue(np.isfinite(ro[53]))

    def test_forecast_and_target_alignment(self):
        r=np.array([.01,.02,np.nan,.03,.04]); t=future_realized(r)
        self.assertAlmostEqual(t[0],.0004);self.assertTrue(np.isnan(t[1]))
        self.assertAlmostEqual(t[2],.0009);self.assertAlmostEqual(t[3],.0016)
        self.assertTrue(np.isnan(t[4]));self.assertTrue(np.isnan(future_realized(r,2)[0]))

    def test_score_requires_common_finite_positive_predictions(self):
        y=np.array([.01,.04,0.,np.nan,.03]); a=np.array([.01,.05,.03,.02,.02]);b=np.array([.02,np.nan,.03,.03,0.])
        scores,mask=score_forecasts(y,{"a":a,"b":b},np.ones(5,dtype=bool))
        np.testing.assert_array_equal(mask,[True,False,True,False,False]);self.assertEqual(scores["n"],2)
        expected=np.mean(np.log(a[mask])+y[mask]/a[mask])
        self.assertAlmostEqual(scores["a"]["QLIKE"],expected)


if __name__=="__main__":
    unittest.main()
