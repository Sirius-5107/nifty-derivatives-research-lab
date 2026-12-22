# Collaborative research workflow

Use this repository as the source of truth. Open its local checkout in VS Code and review source, tests and diffs as they change. Keep research decisions and experiment results in Markdown; read them with Markdown Preview (`Ctrl+Shift+V`).

- Diagrams: store Mermaid source in Markdown and use a compatible preview, or export a PNG for a standard image viewer.
- Numerical exploration: use Jupyter notebooks sparingly, with plots inline, and export reproducible scripts for final experiments.
- Figures: save report-ready PNG/SVG plots to `reports/figures/` when publication rights allow; use VS Code's image preview or an ordinary web browser for interactive HTML plots.
- Maintain phase-specific branches for empirical work, small commits after tests, and a decision log before modifying frozen protocols. Keep raw market data out of Git.
- ChatGPT can work against the local checkout when the Windows execution environment is connected, while VS Code displays files. Do not edit the same file simultaneously; agree on ownership during active edits. If working remotely, pull the verified commit before reviewing it locally.

## Research pipeline

```mermaid
flowchart TD
    A[Phase 0: data audit] --> B{Feasible?}
    B -->|Yes| C[Black-76 and numerical checks]
    B -->|No| X[Narrow scope or stop]
    C --> D[SSVI and Heston]
    D --> E[Out-of-sample pricing]
    E --> F[Matched hedge simulation]
    F --> G{Data and economic evidence sufficient?}
    G -->|Yes| H[Conditional residual study]
    G -->|No| I[Report model-risk findings]
    H --> J[Final report]
    I --> J
```
