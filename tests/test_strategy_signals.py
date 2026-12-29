"""Synthetic tests for origin-only Phase 9A shape signals."""
import sys
from datetime import date, timedelta
from pathlib import Path
from dataclasses import replace
import unittest
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from nifty_derivatives.baseline import Mark
from nifty_derivatives.black import black76
from nifty_derivatives.empirical import Chain
from nifty_derivatives.futures_ledger import FutureMark
from nifty_derivatives.hedge_pipeline import DailySnapshot
from nifty_derivatives.strategy_signals import origin_shape, generate_origin_signals


def snapshot(day, session, skew=.04, term=.03, dtes=(30, 60)):
    chains, futures, option_lots, expiry_future = [], {}, {}, {}
    F = 100.
    for dte in dtes:
        expiry = day + timedelta(days=dte)
        T = dte/365
        D = .99
        level = .22 + (term if dte > 30 else 0.)
        k = np.round(np.arange(-.12, .121, .01), 10)
        strikes = F*np.exp(k)
        iv = level - 10 * skew * k
        marks = tuple(Mark(float(K), side, float(black76(F, K, T, v, D, side)))
                      for K, v in zip(strikes, iv) for side in ("CE", "PE"))
        key = "SYN-" + expiry.isoformat()
        futures[key] = FutureMark(F, 50, expiry)
        expiry_future[expiry] = key
        option_lots.update({(expiry, m.strike, m.kind): 50 for m in marks})
        chains.append(Chain(expiry, T, D, marks, F))
    return DailySnapshot(day, session, tuple(chains), futures, option_lots, expiry_future)


class StrategySignalsTests(unittest.TestCase):
    def test_exact_shape_orientation_and_units(self):
        s = snapshot(date(2022, 1, 3), 0, skew=.04, term=.03)
        result = origin_shape(s)
        self.assertAlmostEqual(result["skew"], .04, places=9)
        self.assertAlmostEqual(result["term"], .03, places=9)
        self.assertAlmostEqual(result["atm30"], .22, places=9)
        self.assertAlmostEqual(result["atm60"], .25, places=9)

    def test_no_extrapolation_no_unverified_forward(self):
        s = snapshot(date(2022, 1, 3), 0, dtes=(30, 50))
        self.assertIsNone(origin_shape(s)["term"])
        broken = tuple(replace(c, independent_forward=101.) for c in s.chains)
        result = origin_shape(replace(s, chains=broken))
        self.assertIsNone(result["skew"])
        self.assertIsNone(result["term"])
        self.assertEqual(result["support"]["usable_slices"], 0)
        self.assertIsNone(origin_shape(replace(s, option_lots={}))["skew"])
        self.assertIsNone(origin_shape(replace(s, chains=(s.chains[0], s.chains[0])))["skew"])

    def test_strictly_prior_history_no_future_leakage(self):
        dates = [date(2022, 1, 3) + timedelta(weeks=i) for i in range(4)]
        values = ((.06, .02), (.04, .06), (.02, .02), (.03, .04))
        samples = {d: snapshot(d, i, skew=sk, term=tm) for i, (d, (sk, tm)) in enumerate(zip(dates, values))}
        sig, audit = generate_origin_signals(dates, samples, lookback_weeks=52, min_history=2)
        self.assertNotIn("skew", sig[dates[0]])
        self.assertNotIn("term", sig[dates[1]])
        self.assertAlmostEqual(sig[dates[2]]["skew"], .03, places=9)
        self.assertAlmostEqual(sig[dates[2]]["term"], .02, places=9)
        self.assertTrue(all(v["variance"] == 1 for v in sig.values()))
        self.assertEqual(audit["attempts"][2]["skew"]["prior_end"], dates[1].isoformat())
        altered = dict(samples)
        altered[dates[3]] = snapshot(dates[3], 3, skew=.01, term=-.03)
        sig2, audit2 = generate_origin_signals(dates, altered, lookback_weeks=52, min_history=2)
        for d in dates[:3]:
            self.assertEqual(sig[d], sig2[d])
        self.assertEqual(audit["attempts"][:3], audit2["attempts"][:3])
        short_sig, short_audit = generate_origin_signals(dates[:3], {d: samples[d] for d in dates[:3]},
                                                         lookback_weeks=52, min_history=2)
        self.assertEqual(short_sig, {d: sig[d] for d in dates[:3]})
        self.assertEqual(short_audit["attempts"], audit["attempts"][:3])

    def test_missing_first_session_never_replaced(self):
        dates = [date(2022, 1, 3), date(2022, 1, 4), date(2022, 1, 10), date(2022, 1, 17)]
        samples = {d: snapshot(d, i) for i, d in enumerate(dates) if i}
        sig, audit = generate_origin_signals(dates, samples, min_history=1)
        self.assertNotIn(dates[1], sig)
        self.assertEqual(audit["attempts"][0]["skew"]["status"], "missing_current_feature")
        self.assertEqual(audit["attempts"][1]["skew"]["status"], "insufficient_prior_history")
        self.assertAlmostEqual(sig[dates[-1]]["skew"], 0.)

    def test_history_window_expiry(self):
        dates = [date(2022, 1, 3), date(2022, 1, 10), date(2022, 2, 7)]
        samples = {d: snapshot(d, i) for i, d in enumerate(dates)}
        sig, audit = generate_origin_signals(dates, samples, lookback_weeks=2, min_history=1)
        self.assertIn("skew", sig[dates[1]])
        self.assertNotIn("skew", sig[dates[2]])
        self.assertEqual(audit["attempts"][2]["skew"]["prior_count"], 0)

    def test_calendar_firewall(self):
        d = date(2022, 1, 3)
        with self.assertRaises(ValueError):
            generate_origin_signals([d, date(2025, 1, 1)], {})
        with self.assertRaises(ValueError):
            generate_origin_signals([d], {date(2025, 1, 1): None})
        with self.assertRaises(ValueError):
            generate_origin_signals([d, d], {})
        with self.assertRaises(ValueError):
            generate_origin_signals([d], {d: snapshot(d, 3)})
        with self.assertRaises(ValueError):
            generate_origin_signals([d], {}, min_history=0)


if __name__ == "__main__":
    unittest.main()
