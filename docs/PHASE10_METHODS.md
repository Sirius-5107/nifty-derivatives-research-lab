# Phase 10 — broad actual-data falsification and public intraday data

## Scope and provenance

The user requested breadth rather than another pricing model. Two files from
Bhat (2024), [NIFTY one-minute research data](https://zenodo.org/records/10899828)
were downloaded locally. The record explicitly declares CC0 1.0; the linked
[paper](https://doi.org/10.1002/fut.22512) states that its research dataset is
openly available. Both archive MD5 values match the published checksums:

| File | Bytes | MD5 |
|---|---:|---|
| Nifty spot and futures data.zip | 9,033,000 | 240aecc77a7275ec2f05a092b976bf91 |
| Nifty Options Data.zip | 311,874,449 | 717d15361af52d1d654b4909d998967e |

Archived under ignored data/external/zenodo_10899828. Do not redistribute
the source archives. A record's stated rights are not an exchange certification,
and the record is separate from the pending NSE academic data application.
No data after 2020 from this archive. Existing private feature screens use only
the prior 2014–24 cached observations. No 2025 reserved data read.

## Completed screens

- Intraday F1/spot: 2017–18 development, 2019–20 exploratory test. 739,598
  regular-hours minute bar rows, 987 observed dates. Five fixed decision
  times; entry open two minute labels later, exit 15:25, no overnight futures,
  exclude late-month and first-two-date periods to reduce roll risk. F1
  does not identify exact listed contract, and the source is a trade-bar
  archive, not executable quotes. 238 rule/time arms, including static/cash
  and oddball placebos. Cost grid 0/2/5/10/20 bps round trip not verified
  historical fees. Missing/invalid marks are not replaced and inactive
  signals are cash only on evaluable dates. Fixed development quantiles.
- Existing cached variance/ATM/skew/term: 288 arms, cross-feature momentum,
  reversion, causal rolling mean/median/EWM, extreme thresholds, risk
  conditioning, votes, placebo directions. 2022–24 reused exploratory
  observations; 2025 sealed. Variance units squared IV points, other
  features IV points; no tradable position or cash charges.
- Existing delayed residuals: 112 arms across quadratic and SSVI and
  t+1 to t+5/t+10 exact cached-contract residuals. Signal formed at t;
  strong/weak residuals, model consensus/disagreement, moneyness, vega,
  maturity, side and relative rank controls. Equal date averaging, repeated
  contract observations are not independent. Changing fitted references;
  feature units only.
- Each screen uses descriptive simultaneous one-sided centered circular
  block-bootstrap max statistic over comparisons (three block sensitivities).
  Comparison on same available dates against cash and paired static controls,
  with all-reversion additional baseline for residuals. Static arms are
  disclosed rather than declared confirmed. Data reused, many correlations,
  no claim of confirmatory significance or cross-suite p-value.

## Actual option-minute runner (user-local run completed)

Fixed 12 packages, six holding/decision modes (four intraday times, overnight,
next-day), two hedge treatments and up to 19 signal rules = up to 2,736 arms,
including controls and repeated exposures. Actual archive contracts are
identified by expiry-folder, strike and option side. Fix nearest 100-point
strike from spot at decision and wing offsets, no substitutions when a
contract has no print. Days 3–20 of month only; no expiry-date holding;
two minute-label delay, overnight and next-day legs use same chosen strike
and adjacent observed session restricted to same month/max 4 calendar days.
Exact date/time bar prints with positive volume required, not synchronous
bid/ask or assured execution. 2018 January folder missing; 2017–20 schema
changes, including 9-column late-2020 data with OI in last field. Read the
first eight fields without treating OI as volume. More than 3,000 strike files
in 47 monthly folders; choose CSV representation of duplicates. Validate
symbol and expiry label, OHLCV and duplicate keys, suppress conflicting
expiry folders. No data download by runner.

Per-package positive/negative position, underlying and basis continuation/
reversal, development-only RV/premium/absolute-return quartile gates, cash.
Single static fractional Black forward delta hedge with zero discount proxy
and archive expiry label; unlabeled development expiry approximated last
Thursday, never invent a validation expiry for hedged arm. F1 contract identity
not verified, no dynamic or integer hedge. Unhedged arm does not require
inferred expiry. Quotes, depth, actual exchange lot/tick and settlement,
actual historical fees/tax and margin remain qualifications. Costs shown
as modeled points per option leg per execution + bps of premium + bps of
futures notional. All values bps of underlying index, not return on capital.

| Case | Option points per leg/side | Premium bps per side | Futures bps per side |
|---|---:|---:|---:|
| Gross | 0 | 0 | 0 |
| Low | 0.25 | 10 | 1 |
| Base | 1 | 25 | 2 |
| Double | 2 | 50 | 4 |
| Stress | 4 | 100 | 8 |

The stdlib-only option runner uses a conservative one-sided HAC normal
approximation with Bonferroni over all baseline comparisons and three
lag lengths (5/10/20 sessions). Missing values retain no score. Short series
and sample selection make this descriptive, not confirmatory. This differs
from the previous vectorized block-bootstrap method; intentionally simpler
for a local dependency-free run. User-local report completed after the managed execution interruption. Exact empirical results are kept in ignored outputs/phase10; no strategy cleared all adjusted comparisons.

**Execution record:** repeated managed archive runs and the full regression
suite were interrupted by an unexpected unspecified telemetry connection.
The standard-library-only, isolated source-allowlisted runner was then
executed by the user locally; the saved report was verified. It completed
3,415 scheduled origins, 65,449 required unique option mark keys, 61,502
matched, 10 ambiguous/invalid keys (not used), zero mixed-expiry months,
81,960 package/hedge observations, and 2,736 evaluated arms. 2,212 arms met
the exploratory minimum 30 paired / 20 active dates. The 7,200 paired
comparisons use 21,600 comparison/lag tests in the Bonferroni adjustment.
No strategy passed every required adjusted comparison. The new regression
suite is still incomplete. No system security setting was changed.

## Reproduction

From project root, the actual option runner is ready for a user-local
execution after resolving the environment telemetry issue:

    python -I -S scripts/phase10_option_minutes.py

The two downloaded files are already copied; the successful user-local report now exists, so no rerun is required for this phase.
Successful output is outputs/phase10/option_minute_tournament.json.
The interpreter flags disable user/site package imports. The script's guard
allows only the named dataset inputs and its output within the repo;
this cannot control external operating-system telemetry. Do not disable
system security to run it. If the local environment reports a blocked
connection, stop and investigate independently.

Previous completed runs: scripts/phase10_intraday.py,
scripts/phase10_feature_tournament.py, scripts/phase10_residual_tournament.py.
The new full offline regression suite remains unverified; source-only test
does not copy any market data.

See [96-hypothesis catalog](PHASE10_HYPOTHESIS_CATALOG.md). Private quantitative
results are under outputs/phase10. Nothing establishes executable
profitability and no results should be interpreted as trading advice.


## Attribution decision after Phase 10

The stress-positive arms were all unhedged and bullish: synthetic forwards,
risk reversals, long calls, and short puts, concentrated in two fixed
absolute-return gates. No hedged stress-positive arm was found; the three
hedged base-positive arms did not persist across both years. This is strong
diagnostic evidence for directional exposure rather than established
pricing/volatility alpha, not proof of exact attribution. A synthetic
forward is call minus same-strike put; the terminal payoff is the index
minus strike. Comparing it to a directly traded futures mark is essential.

Preserve the two selected mechanisms as exploratory, not validated candidates:
(1) long next-day exposure following high absolute prior-session moves,
(2) long intraday exposure after a small opening absolute move. Test each
on identical option-eligible dates and intervals, unconditioned long and cash,
fixed dated futures contracts if available, delta-scaled matched exposures
and option-minus-futures residual. Report support, cost grid, tail risks and
matched net difference; no further searching over thresholds. Because the
winners are selected after inspecting 2019–20, that comparison is attribution,
not independent confirmation. Use an independent future sample only after
freezing the rule and establishing proper rights/metadata and execution.