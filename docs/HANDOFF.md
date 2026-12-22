# Decisions and immediate next work

22 December 2026: user approved the public portfolio repository and NIFTY 50 European options daily-data first scope. This study is research-in-progress. Core objective: arbitrage-aware pricing plus cost-adjusted hedging, with residual strategy conditional. No model fitting, data download or backtesting yet. All quantitative thresholds, date ranges, estimates and methodology choices in this draft are proposals pending data feasibility and user review, except confirmed scope and repo visibility.

**Repository status:** The public repository was created on 22 December 2026. This initial documentation commit establishes the research charter and knowledge base. No empirical results or code are represented as completed. Public content must contain no restricted raw data or credentials.

**First collaborative session:** inspect sample authorized NSE historical option/futures reports, identify actual mark types and coverage; audit contracts and dates before downloading everything. User questions at the gate: which data source and budget (no paid purchase by default); can we establish synchronized historical quotes; what evaluation date range and economic claims are actually supported? Then freeze the baseline split and acceptance criteria. User should be able to explain Black pricing, IV inversion versus prediction, arbitrage-free surface, Heston dynamics and hedge error before the next phase.

Maintain the decision log after every phase: decision ID; hypothesis and rationale; alternatives considered; user approval; affected configs; consequences; evidence; result status. Keep unsuccessful experiments and no-fit counts. Never silently change the frozen protocol after seeing final-test results.
