# Phase 10 — hypothesis expansion catalog (29 December 2026)

This is an idea inventory, NOT a list of proven edges. Variants and repeated
cost scenarios are not independent discoveries. Each family has an economic
mechanism, controls and data requirements. "Screened" means an exploratory
proxy or actual trade-bar sensitivity, not executable trading. Earlier Phases
6–9 remain exploratory. 2025 remains sealed.

| Family | Eight distinct hypotheses to investigate | Current evidence / requirement |
|---|---|---|
| V — variance premium | V01 unconditional short variance; V02 positive IV−EWMA gap; V03 calibrated IV vs physical variance; V04 high historical volatility regime gating; V05 low-premium long variance; V06 jump-robust realized-volatility forecast; V07 downside vs upside semivariance premium; V08 realized quarticity/vol-of-vol conditioned carry | V01–V05 cached proxy screened; V06–V08 need granular underlying path, qualified option package and separate variance/jump targets. |
| S — surface dynamics | S01 ATM mean reversion; S02 skew mean reversion; S03 term mean reversion; S04 ATM momentum; S05 skew momentum; S06 term momentum; S07 joint surface voting/anti-vote; S08 curvature and higher PCA modes | S01–S07 broad cached screen; S08 needs dense coherent surface and fixed eigenvectors. Constant-maturity IV changes are not trading returns. |
| R — cross-strike value | R01 quadratic residual reversal; R02 SSVI residual reversal; R03 consensus residual; R04 disagreement residual; R05 extreme residual percentile; R06 call-vs-put selectivity; R07 vega and maturity gating; R08 held-out strike rank and relative value | All screened as exact-key delayed residual-feature diagnostics on prior cache; no same-contract cash return. |
| I — direction & intraday | I01 opening continuation; I02 opening reversal; I03 gap continuation; I04 gap fade; I05 futures/spot lead-lag; I06 basis change fade; I07 range/VWAP trend; I08 volume or realized-volatility conditioned continuation | Screened on real F1/spot minute bars with predefined times, mark sensitivity and cost grid. F1 isn't verified exact contract. |
| D — day/night | D01 daytime long straddle; D02 overnight short straddle; D03 matched same-strike day/night; D04 overnight downside insurance premium; D05 overnight call vs put asymmetry; D06 overnight delta-hedged vs unhedged; D07 weekend vs weekday premium; D08 overnight jump and pre-open gap protection | D01–D06 implemented in minute option runner; run incomplete. D07–D08 need matched weekend/holiday and precise settlement/expiry checks. |
| P — static multi-leg | P01 call vertical; P02 put vertical; P03 wing-capped straddle; P04 wing-capped strangle; P05 call butterfly; P06 put butterfly; P07 risk reversal; P08 synthetic forward overlay | All coded, actual market bar run incomplete. Cost/margin and exact IDs required for economic claims. Reverse arms include substantial risk; not trade recommendations. |
| T — expiry/term | T01 near-vs-far variance carry; T02 vega-matched calendar; T03 double-calendar bend; T04 forward variance spread; T05 early roll vs late roll; T06 weekly vs monthly mismatch; T07 expiry-day pinning; T08 holiday-adjusted theta | Earlier term proxy only; new minute archive monthly scope. Needs coherent multi-expiry data, exact dated expiry, actual margin/fills. |
| E — events | E01 RBI announcement straddle; E02 Union Budget variance; E03 election results window; E04 macro surprise asymmetry; E05 scheduled-event IV crush; E06 event-bucket horizon isolation; E07 adjacent non-event placebo; E08 US close-to-India open spillover | E01–E07 conceptual / earlier synthetic mechanics, actual point-in-time calendar and precise event timestamps required. E08 requires synchronized external markets. |
| Q — no-arbitrage/quotes | Q01 put-call conversion; Q02 reversal; Q03 vertical monotonicity; Q04 butterfly convexity; Q05 calendar total-variance consistency; Q06 box-implied financing; Q07 parity synthetic-futures basis; Q08 executable bounded package with depth | Previous synthetic mechanics and pricing diagnostics; bid/ask, synchronized quotes, legging, expiry settlement and all charges needed. Mid/trade bar cannot prove arbitrage. |
| M — microstructure | M01 signed open-buy put/call imbalance; M02 volume surprise; M03 order-flow persistence; M04 quoted spread compression; M05 passive market making; M06 inventory/Greek-control market making; M07 volatility-surface liquidity pressure; M08 dealer gamma interaction | Only unsigned volume proxy screened (I08); signed flow, depth, quotes, actual position data and fill model required. Do not infer dealer inventory from total OI. |
| C — cross-sectional & cross-market | C01 index-vs-stock implied correlation; C02 dispersion variance basket; C03 Bank NIFTY relative variance; C04 sector-tail premium; C05 stock option momentum; C06 idiosyncratic-volatility sorting; C07 liquidity sorting; C08 global volatility transmission | Outside original one-index scope; licensed point-in-time constituent/sector options, index weights, corporate actions, synchronized market data required. |
| X — weird falsification | X01 round-number price phase; X02 odd-day placebo; X03 alternating-week placebo; X04 Monday-vs-other; X05 Friday-vs-other; X06 modulo-three month placebo; X07 odd-strike placebo; X08 model-anti-vote | Screened across futures and cached features. Nonsensical rules are negative controls, never evidence of mechanism; if they win, be skeptical of search. |

**96 named ideas in 12 families**; many are variants of shared mechanisms. A
large search is useful only if everything is recorded, controls are matched,
correlated observations are not counted as independent trades, and the best
result is not promoted after looking at validation.

## Literature anchors and economic mechanisms

- Bhat, Pandey & Nageswara Rao (2024), [The asymmetry in day and night option
  returns](https://doi.org/10.1002/fut.22512): NIFTY option short-side overnight
  and daytime results differ; test D01–D06. The associated [public research
  dataset](https://zenodo.org/records/10899828) is directly relevant. It is a
  separate 2017–20 experiment, not the pending NSE academic application.
- Bakshi & Kapadia (2003), [Delta-Hedged Gains and the Negative Market
  Volatility Risk Premium](https://doi.org/10.1093/rfs/hhg002): risk premium,
  not guaranteed alpha; supports V01 and matched hedge controls.
- Goyal & Saretto (2009), [Cross-section of option returns and
  volatility](https://doi.org/10.1016/j.jfineco.2009.01.001): realized/implied
  volatility differentials in stock option portfolios, motivates V02/C05
  but cross-sectional results do not transfer automatically to one index.
- Cao & Han (2013), [Cross section of option returns and idiosyncratic stock
  volatility](https://doi.org/10.1016/j.jfineco.2012.11.010): limited risk
  bearing and idiosyncratic risk; relevant to C06.
- [Option Momentum](https://doi.org/10.1111/jofi.13279) (2023): stock-option
  return continuation, not identical to time-series IV momentum.
- [Option Return Predictability with Machine Learning and Big
  Data](https://doi.org/10.1093/rfs/hhad017) (2023): nonlinear stock and option
  characteristics in much larger universe; not justification for fitting a
  high-dimensional model to our 157 weekly observations.
- Pan & Poteshman (2006), [The Information of Option Volume for Future Stock
  Prices](https://www.nber.org/papers/w10925): specifically buyer-initiated
  opening volume, not unsigned aggregate volume.
- Gârleanu, Pedersen & Poteshman (2009), [Demand-Based Option
  Pricing](https://www.nber.org/papers/w11843): demand and unhedgeable risk
  influence relative prices; M07 and skew hypotheses.
- Driessen, Maenhout & Vilkov (2009), [The Price of Correlation
  Risk](https://doi.org/10.1111/j.1540-6261.2009.01467.x): dispersion economics
  can be defeated by realistic frictions, motivates C01/C02.
- [FOMC Event Risk](https://papers.ssrn.com/sol3/papers.cfm?abstractid=4484011):
  separating scheduled-event variance from ordinary variance; analogous
  question for RBI and Budget, not evidence for India.

## Priority following the search

1. Complete actual same-strike day/night option mark screen on licensed
   research archive with fixed arms and no 2025 access.
2. Reconcile candidate opportunities with dated exact expiry/lot and actual
   historical charges. Test integer lots, hedging, risk limits, capital,
   spread sensitivity and continuity. Never call a mark sensitivity a return.
3. Only if evidence survives both cost and dependence-aware comparisons
   investigate a new, independently reserved sample and portfolio stacking.
4. Reject or archive negative results; do not optimize times, multipliers,
   dates, or thresholds based on this exploratory tournament.
