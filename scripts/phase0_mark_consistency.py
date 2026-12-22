"""Phase 0 market-mark consistency checks, not model backtests.

Use only positive-volume, non-expiry candidate marks. Parity-inferred forwards
here use all eligible pairs in a chain ONLY to characterize data quality.
They must NOT be reused as predictive inputs for held-out contracts.
No prices are exported to the public report.
"""
from pathlib import Path
import json

import numpy as np
import pandas as pd

from phase0_rates import maturity_zero_rate

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / "data/processed/options"
KEY = ["date", "expiry"]
TOL = 1e-7


def shape_diagnostics(strike, price, option_type):
    """Count violated monotonic adjacent steps and unequal-spacing convex triples."""
    strike = np.asarray(strike, dtype=float)
    price = np.asarray(price, dtype=float)
    if len(strike) != len(price) or not np.isfinite(strike).all() or not np.isfinite(price).all():
        raise ValueError("Invalid strike/price inputs")
    if option_type not in ("CE", "PE") or (np.diff(strike) <= 0).any():
        raise ValueError("Expected ascending unique strikes and CE/PE")
    slopes = np.diff(price) / np.diff(strike)
    violation = (slopes > TOL) if option_type == "CE" else (slopes < -TOL)
    return int(violation.sum()), len(slopes), int((np.diff(slopes) < -TOL).sum()), max(0, len(slopes) - 1)


def material_shape_counts(strike, price, option_type):
    """Absolute index-point excess above monotone/convex bounds; diagnostics only."""
    strike, price = np.asarray(strike, dtype=float), np.asarray(price, dtype=float)
    delta = np.diff(price)
    mono = delta if option_type == "CE" else -delta
    # Convexity requires middle price <= chord joining neighbors.
    weight = (strike[1:-1]-strike[:-2])/(strike[2:]-strike[:-2])
    chord = price[:-2] + weight*(price[2:]-price[:-2])
    convex = price[1:-1] - chord
    return {f"{kind}_excess_gt_{label}": int((v > eps+TOL).sum())
            for kind,v in (("mono",mono),("convex",convex))
            for label,eps in (("0_05",.05),("0_50",.5),("1_00",1.))}


def parity_forwards(strike, call, put, discount):
    if not np.isfinite(discount) or discount <= 0:
        raise ValueError("Discount must be finite and positive")
    return np.asarray(strike) + (np.asarray(call)-np.asarray(put))/discount


def quantiles(values):
    a = np.asarray(values, dtype=float)
    a = a[np.isfinite(a)]
    return {"n": len(a), **({f"p{q}": float(np.percentile(a, q)) for q in (25, 50, 75, 90, 95, 99)} if len(a) else {})}


def discount_table(path):
    rates = pd.read_csv(path, parse_dates=["date", "available_date"])
    good = rates.zero_rate_cc.notna()
    if (good & (rates.available_date.isna() | rates.available_date.gt(rates.date) | rates.age_days.gt(28))).any():
        raise ValueError("Noncausal/stale rate present")
    return rates.pivot(index="date", columns="tenor_days", values="zero_rate_cc").to_dict(orient="index")


def futures_marks(path):
    fut = pd.read_parquet(path)
    fut = fut[fut.non_expiry_mark_eligible].copy()
    fut["date"] = pd.to_datetime(fut.date)
    expiry = pd.to_datetime(fut.expiry)
    if "actual_expiry" in fut:
        expiry = pd.to_datetime(fut.actual_expiry, errors="coerce").fillna(expiry)
    fut["expiry"] = expiry
    return fut.loc[fut.expiry.gt(fut.date)].set_index(KEY, verify_integrity=True).close.to_dict()


def main():
    rates = discount_table(ROOT / "data/processed/rates/tbill_daily.csv")
    exact = futures_marks(ROOT / "data/processed/futures/nifty_futures_daily.parquet")
    files = sorted(DIR.glob("NIFTY_options_*.parquet"))
    if len(files) != 12:
        raise ValueError("Expected all twelve years of normalized option inputs")
    rows = []
    for path in files:
        opt = pd.read_parquet(path, columns=KEY+["strike", "option_type", "close", "preliminary_eligible"])
        opt = opt.loc[opt.preliminary_eligible].copy()
        for (date, expiry), chain in opt.groupby(KEY, sort=True):
            dte = (expiry-date).days
            zero = maturity_zero_rate(dte, rates.get(date, {}))
            D = np.exp(-zero*dte/365) if np.isfinite(zero) else np.nan
            row = {"year": date.year, "date": date, "expiry": expiry, "dte": dte,
                   "eligible_rows": len(chain), "rate": bool(np.isfinite(D))}
            mono = adj = conv = triple = 0
            material = {}
            for kind, side in chain.groupby("option_type"):
                side = side.sort_values("strike")
                a, b, c, d = shape_diagnostics(side.strike, side.close, kind)
                mono += a
                adj += b
                conv += c
                triple += d
                for name, count in material_shape_counts(side.strike, side.close, kind).items():
                    material[name] = material.get(name, 0) + count
            row.update(material)
            row.update(monotonic_violations=mono, adjacent_tests=adj, convex_violations=conv, triple_tests=triple)
            pairs = chain.pivot(index="strike", columns="option_type", values="close")
            if {"CE", "PE"} <= set(pairs.columns):
                pairs = pairs.dropna(subset=["CE", "PE"])
            else:
                pairs = pairs.iloc[:0]
            row["pairs"] = len(pairs)
            if len(pairs) >= 5 and np.isfinite(D):
                f = parity_forwards(pairs.index, pairs.CE, pairs.PE, D)
                center = float(np.median(f))
                row["positive_parity_forward"] = center > 0
                if center > 0:
                    row["parity_mad_bps"] = float(np.median(np.abs(f-center))/center*10000)
                    row["parity_p90_absdev_bps"] = float(np.percentile(np.abs(f-center), 90)/center*10000)
                    ext = exact.get((date, expiry))
                    if ext is not None and ext > 0:
                        row["parity_vs_exact_future_abs_bps"] = abs(center-ext)/ext*10000
                        intrinsic = D*np.where(chain.option_type.eq("CE"), np.maximum(ext-chain.strike, 0), np.maximum(chain.strike-ext, 0))
                        maximum = D*np.where(chain.option_type.eq("CE"), ext, chain.strike)
                        row["exact_future_bound_tests"] = len(chain)
                        row["exact_future_bound_violations"] = int(((chain.close < intrinsic-TOL) | (chain.close > maximum+TOL)).sum())
            rows.append(row)
        print(path.name, "checked", flush=True)
    diag = pd.DataFrame(rows)
    def summarize(x):
        def total(name):
            return int(x[name].sum()) if name in x else 0
        return {"dates": int(x.date.nunique()), "chains": len(x), "option_rows": total("eligible_rows"),
                "chains_at_least_five_pairs": int(x.pairs.ge(5).sum()),
                "chains_at_least_five_pairs_with_rate": int((x.pairs.ge(5)&x.rate).sum()),
                "monotonic_violations": total("monotonic_violations"), "adjacent_tests": total("adjacent_tests"),
                "convex_violations": total("convex_violations"), "triple_tests": total("triple_tests"),
                **{name: total(name) for name in x.columns if name.startswith(("mono_excess_gt_", "convex_excess_gt_"))},
                "exact_future_bound_violations": total("exact_future_bound_violations"), "exact_future_bound_tests": total("exact_future_bound_tests"),
                "parity_mad_bps": quantiles(x.get("parity_mad_bps", [])),
                "parity_p90_absdev_bps": quantiles(x.get("parity_p90_absdev_bps", [])),
                "parity_vs_exact_future_abs_bps": quantiles(x.get("parity_vs_exact_future_abs_bps", []))}
    report = {"method": "EOD closes; no model fit, no exclusion based on violations; all-pair median forward for diagnostic only; exact-expiry futures close only",
              "tolerance": TOL, "overall": summarize(diag),
              "annual": {str(year): summarize(x) for year,x in diag.groupby("year")},
              "maturity": {str(b): summarize(x) for b,x in diag.groupby(pd.cut(diag.dte, [0,7,30,90,180,364,np.inf]), observed=True)}}
    (ROOT / "outputs/phase0_mark_consistency.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report["overall"], indent=2), flush=True)


if __name__ == "__main__":
    main()
