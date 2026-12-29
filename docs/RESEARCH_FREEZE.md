# Research freeze — v1.0.0 (29 December 2026)

This release closes the original strategy-discovery project. **No validated executable options alpha was established.** It is a research portfolio, not a production trading system.

## What is frozen
- Original mathematical engines, synthetic validation, causal feature screens, historical option mark experiments and cross-market replication.
- The Phase 10 exploration and the Phase 11 fixed candidate set, parameters, development/evaluation splits, cost sensitivity and baseline comparisons.
- Final conclusion: no strategy met the combined evidence threshold; no further parameter search, stacking, new-market rescue, or opening of the reserved 2025 NIFTY option holdout under this project.
- Full phase histories and documented limitations, rather than deleting unsuccessful experiments.

## How to reproduce
Use Python 3.11+ and the pinned package versions in pyproject.toml and requirements.txt. The Phase 11 runner needs the market extras (pandas and pyarrow) and a working America/New_York time zone database (tzdata on Windows if needed). Reproduction is optional and is not a new strategy experiment.

From the repository root:
- Synthetic/source-only regression: python -I scripts/run_offline_tests.py (pytest required; optional QuantLib oracle).
- NIFTY Phase 10: acquire the named archives from the research record (see PHASE10_METHODS.md), then python -I -S scripts/phase10_option_minutes.py.
- US Phase 11: acquire research-use data following PHASE11_CROSS_MARKET_PROTOCOL.md, or run scripts/fetch_us_replication.ps1 on a user-local PowerShell terminal. Then python -I scripts/phase11_us_replication.py.
- Do not disable endpoint security/network controls; an earlier managed run was interrupted by unrelated telemetry. Both historical experiments subsequently completed in user-local execution and saved reports were verified.

## Evidence and publication
Code, methods, neutral conclusions and synthetic test artifacts are public. Data/external, raw, processed, intermediate, private numeric output reports and local dependency installs are excluded. The public README does not imply independently verified executable marks, real fills, verified commissions or account returns. Do not republish restricted source data or derived results without checking terms. Full local Phase 10/11 JSON and private report markdown remain in outputs.

## Verification status
Earlier synthetic tests and oracle comparisons are recorded in the applicable phase documentation. The full latest regression suite is not verified; do not promote this release as production-ready. Successful user-local historical runs are execution evidence only, not general proof of code correctness or profitable trading.

## Future work
The study may be cited or reproduced, and bugs may be corrected transparently with a new version. A materially new economic hypothesis belongs in a separate research project with a new protocol and independent evidence. No further experiment is scheduled in this release.
