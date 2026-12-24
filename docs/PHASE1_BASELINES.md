# Phase 1 — Mathematical baseline engines

**24 December 2026 | Synthetic numerical gate passed. Empirical gate remains open pending NSE authorization.** All prices and calibration targets in this phase are generated in code. No local historical candidate data were read by the Phase 1 validation program, no portfolio was simulated, and there is no historical performance claim.

## 1. The common problem

Given strike K, maturity T, a discount factor D (the present value of one unit payable at expiry), and a forward F, estimate the current value of a European call or put **without knowing its own market price**. A single observable option price alone does not reveal expected returns or an edge. The model's inputs may be inferred from other training marks, but held-out prices cannot be used for their own implied volatility or forward.

The call payoff is max(S_T-K,0); the put payoff is max(K-S_T,0). With deterministic discounting, value equals discounted risk-neutral expected payoff. Under the Black model, the terminal index follows a lognormal distribution with mean F and log variance sigma squared times T:

```text
S_T = F exp(-0.5 sigma^2 T + sigma sqrt(T) Z), Z ~ N(0,1)
```

The drift correction makes E[S_T]=F because E[exp(aZ)]=exp(a^2/2). This is risk-neutral valuation, not a physical probability forecast.

## 2. Black-76 and Black-Scholes-Merton (BSM)

Black-76 prices a European option in forward coordinates:

$$ d_1=\frac{\ln(F/K)+\tfrac12\sigma^2 T}{\sigma\sqrt{T}},\quad d_2=d_1-\sigma\sqrt{T} $$

$$ C=D[F\Phi(d_1)-K\Phi(d_2)],\qquad P=D[K\Phi(-d_2)-F\Phi(-d_1)] $$

Phi is the standard-normal CDF. d2 gives the risk-neutral probability of a call finishing ITM under the assumed distribution (not a real-world win rate). The F*Phi(d1) term arises from integrating the asset payoff above K. A larger sigma or T generally adds time value at fixed F and D; discount/carry changes complicate that comparison.

BSM with continuous dividend yield q and rate r is the same mathematical kernel with F=S exp((r-q)T), D=exp(-rT). It is not a second independent benchmark when F and D agree. Forward coordinates avoid guessing a dividend yield for NIFTY when a legitimate independent forward can be obtained.

Example, **synthetic**: F=25,000, K=25,000, T=30/365, sigma=20%, r=6%. Call price=568.974824 index points per underlying unit. At the money the put price equals the call. Actual rupees per contract would require the verified lot.

Implementation in `src/nifty_derivatives/black.py` is broadcastable with NumPy; the out-of-the-money leg uses log-normal CDFs and stable log differences to reduce cancellation. The in-the-money leg follows parity. T=0 yields the payoff with D=1, sigma=0 yields discounted intrinsic. Bad inputs raise rather than silently clip. ACT/365F takes dates, not intraday times; Greeks at degenerate limits are deliberately not returned.

![Synthetic Black-76 prices and flat versus practitioner volatility curves](figures/phase1_baselines.png)

## 3. Implied volatility (IV)

There is generally no elementary closed-form inverse for sigma. Instead solve Black(F,K,T,sigma,D)-observed_price=0. Vega is positive for ordinary positive-maturity inputs, so the price increases strictly with sigma until numerical limits. Brent's bracketed method finds the root using total volatility w=sigma sqrt(T), with a dynamically expanded upper bracket. Subtract intrinsic and invert the OTM leg to avoid deep ITM cancellation.

No-arbitrage price bounds: call [D max(F-K,0), DF], put [D max(K-F,0), DK]. The bounds collapse at expiry. At the lower or upper numerical boundary IV is unidentifiable; prices outside bounds are rejected, not projected. An expired payoff does not identify IV. The solver returns a volatility *only* for status ok, alongside repricing error. A tiny price perturbation can cause huge IV changes when vega is tiny; price accuracy and implied-volatility accuracy are separate.

**Leakage warning:** inverting a target price and then repricing that target with its IV is a circular identity, not prediction. Use IV of independent training marks to estimate a curve, then price held-out contracts.

## 4. Greeks and hedging target

The baseline implementation uses analytic sensitivities. In forward coordinates (F,K,T,sigma,r), D=exp(-rT):

| Greek | Definition | Synthetic 30-day ATM call example |
|---|---|---:|
| Delta | partial V / partial F, fixed remaining inputs | 0.508920 |
| Gamma | partial squared V / partial F squared | 0.000276825 per point |
| Vega | partial V / partial sigma | 28.44095 points per one volatility percentage point |
| Theta | -partial V / partial T, fixed F,r | -9.38679 points per calendar day (local approximation) |
| Rho | partial V / partial r, fixed F | -0.46765 points per one rate percentage point |

Forward call delta is D Phi(d1); put delta is -D Phi(-d1). Gamma is D phi(d1)/(F sigma sqrt(T)); vega is D F phi(d1) sqrt(T). Theta is rV - D F phi(d1) sigma/(2 sqrt(T)); forward rho=-TV. In spot coordinates the chain rule includes carry: F varies with S,T,r, so spot delta, gamma, theta and rho differ. Code reports vega/rho per unit decimal and theta per year by default; table converts to operational units. These are local sensitivities, not actual hedge costs or a trading instruction. Futures hedge quantity later requires conventions for variation margin, multiplier, rounding, basis and execution lag.

All current Greeks hold volatility fixed. A curve's delta can also incorporate movement of log-moneyness (sticky-moneyness rather than sticky-strike). Those are different hypotheses; no surface-aware hedge is claimed yet.

## 5. Estimating the inputs without leaking held-out prices

European put-call parity with the common F,T,D gives C-P=D(F-K). Thus each matched training call/put strike implies F_i=K+(C-P)/D. With a separately supplied discount factor, use a robust median of F_i. In ideal synchronized data all paired strikes agree; observed dispersion can reflect noise or bad marks. The code requires at least three training pairs and reports the median absolute deviation. No same-target mark enters forward estimation.

Deterministic synthetic split: sort unique strikes and assign rank modulo 3. Fold 1 is held out. BOTH CE and PE at a strike go to the same fold, preventing direct parity leakage. 49 strikes x 2 option types = 98 marks, 66 train marks, 32 held-out marks per scenario. Each fitted curve chooses an OTM side per training strike, screening IV failures separately; fit statuses/counts are returned. All four scenarios have 32 common-support held-out marks. This synthetic test setting is not a frozen empirical split.

## 6. Two competing benchmarks

**Flat ATM Black (minimum-complexity control):** take the nearest-to-forward training strike with an identifiable OTM IV (deterministic tie-break). Use that same volatility for all strikes at that expiry. If the true world follows constant-volatility Black, this is the correct parsimonious model. It cannot describe skew or smile.

**Practitioner quadratic log-vol (stronger control):** k=ln(K/F), sigma(k)=exp(a+b k+c k^2). Positive volatility by construction; a controls level, b local skew, c curvature. Calibrate 3 coefficients on training OTM prices using SciPy bounded least squares and a soft-L1 robust loss on price errors divided by D F; equal weight and fixed loss scale 0.001 of DF are provisional synthetic choices. Bounds on log-vol coefficients are broad numerical guards; capture no-fit or boundary outcomes, no silent fallback. Do not extrapolate the curve outside its training strike support. Positive IV is not a no-arbitrage guarantee.

For strictly bracketed **whole-expiry** interpolation, linearly interpolate total variance w(T)=T sigma(k,T)^2 at fixed forward log-moneyness using only neighboring training expiries. A held-out expiry requires an independently available F and D; never infer its F from its test marks. No maturity extrapolation, and interpolation is not an enforced calendar-arbitrage constraint.

## 7. Numerical and synthetic results

| Verification | Result |
|---|---:|
| QuantLib 1.44.1 Black formula comparisons | 2,700 |
| Max absolute difference vs QuantLib | 2.46e-11 index points |
| Direct numerical integration of risk-neutral payoff comparisons | 108 |
| Max absolute quadrature difference | 1.82e-11 index points |
| IV inversions successful / numerical lower bound unidentifiable | 1,740 / 960 |
| Well-conditioned IV comparisons (vega/(DF) > 1e-5) | 1,572 |
| Maximum well-conditioned volatility error (decimal) | 1.66e-11 |
| Maximum IV repricing error | 2.23e-10 points |
| Unit tests, Phase 0 and Phase 1 | 20 passed (12 new) |

The QuantLib grid spans two forward scales (100 and 25,000), nine strike/forward ratios (0.2 to 5), five maturities (one day to three years), five annual volatilities (1% to 200%), three rates (-2%,0%,8%), and both option sides. Separate quadrature numerically integrates the terminal payoff against the assumed distribution; analytic Greeks verified via central finite differences across normal/stressed fixtures, including negative rates. The 960 lower-bound cases are expected when deep OTM premiums or ITM time value fall below floating-point price resolution; no IV invented.

| Synthetic truth (held-out MAE in index points) | Flat ATM | Quadratic log-vol |
|---|---:|---:|
| Flat volatility | ~0 | ~0 |
| Exact quadratic log-vol | 33.2161 | ~0 |
| Two-lognormal mixture with consistent forward | 67.3240 | 7.7087 |
| Noisy mixture, observed target | 66.3110 | 8.6600 |
| Noisy mixture, latent clean target | 67.6935 | 7.6566 |

The mixture has weights 0.7 and 0.3, component forwards 0.97F and 1.07F, volatilities 18% and 38%; weighted forward equals F. This is an arbitrage-consistent terminal distribution for one maturity, not a dynamic or empirical model. Noisy fixture uses seed 5107, normal 3-point disturbances and +25-point outliers at every 19th mark, floored at zero only in fixture generation. The whole-expiry interpolation check deliberately uses truth linear in total variance on 0.25 to 0.75 years, and predicts eight marks at 0.5 years with MAE below 5e-11. These controlled simulations verify function and expected comparative behavior; they CANNOT establish historical or general out-of-sample superiority.

A deliberately steep but positive quadratic sigma=0.2 exp(10 k^2) on F=100, T=0.5, D=0.97, K=50..150 gave 156 call monotonicity violations, 143 excessive vertical-spread slopes and 44 convexity violations over a 501-strike grid (zero pointwise price-bound violations). This is a counterexample to "positive IV means no arbitrage". All four fitted illustrative scenarios passed dense within-support strike checks, which does not guarantee validity elsewhere. This motivates Phase 2 (SSVI). The diagnostics count convexity on irregular strike spacing and report violations rather than deleting targets.

## 8. How to run and inspect

```powershell
# From repo root in VS Code
python -m pip install -r requirements.txt
python -m pip install -e ".[oracle]"
python -m unittest discover -s tests -v
python scripts/phase1_validate.py
```

During development QuantLib was installed into ignored `.phase1_deps/` instead of modifying global environment; the script and tests detect this directory. Full acceptance requires QuantLib (test suite otherwise explicitly skips that oracle). The validator writes aggregate synthetic JSON in docs and the PNG figure; both can be committed. No actual market files needed. Validator acceptance thresholds are maximum scaled QuantLib error 1e-10, maximum quadrature price error 1e-7 points, maximum well-conditioned IV error 1e-6 (decimal) and maximum IV repricing error 1e-7 points. The program fails on any breach; these are numerical tolerances, not economic filters.

| File | Responsibility |
|---|---|
| src/nifty_derivatives/black.py | Black formulas, date convention, Greeks, bounds |
| src/nifty_derivatives/implied.py | Robust IV inversion, return statuses |
| src/nifty_derivatives/baseline.py | Paired holdout, independent forward, ATM/practitioner calibration, interpolation |
| src/nifty_derivatives/diagnostics.py | Strike-shape and bound checks |
| tests/test_phase1.py | Numerical, independent oracle, fit and leakage checks |
| scripts/phase1_validate.py | Deterministic synthetic validation and plots |
| docs/phase1_synthetic_results.json | Machine-readable exact results |

## 9. Gate, unapproved decisions and next steps

The original Phase 1 mathematical numerical checks pass on synthetic inputs. No historical baseline fitting, real Greeks validation, P&L or predictive result. The objective scale, min-pairs, fold assignment, fit guardrails and interpolation convention above were chosen for engineering fixtures, not approved as final empirical hyperparameters. They need preregistration/review before any market calibration, alongside causal rate/forward timing, date cuts, quality screen and data-use authorization. Exact expiry and integer lots are still needed for executable hedge accounting.

NSE academic form was submitted by the user on 24 December 2026; external approval remains pending. Keep candidate market data untouched for subsequent phases until the rights issue is resolved. Phase 2 may be developed using synthetic fixtures after user review; SSVI and Heston are NOT implemented here. Nothing in the baseline tests is a claim of a tradable edge.
