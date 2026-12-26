# Agent changelog

## End-of-epoch GitHub report workflow

- Start date: 2026-12-26
- Owner: Buffy (Freebuff)
- Status: DONE — workflow, script, seeded epoch 1151 report, and state added
- Scope: `.github/workflows/epoch-report.yml`, `epoch-epics-relay/scripts/epoch_report.py`, `epoch-epics-relay/state/report-state.json`, `epoch-epics-relay/README.md`, `epoch-reports/epoch-1151.md`, `epoch-reports/README.md`

Adds a GitHub-native end-of-epoch pipeline for the `usexfg` organization. Every
4 hours the workflow polls the Fuego daemon RPC and checks the latest closed
epoch (900 blocks, about 5 days). For each new closed epoch it collects commits
on default branches of all active `usexfg` repositories in the epoch time window
and reads Fuego RPC stats: XFG emitted supply change, HEAT supply snapshot, CD
fee rate and estimated interest, CD principal locked, fee pool balances, and
non-coinbase transaction counts, active blocks, data size, and block timing.
The report is written to `epoch-reports/epoch-<n>.md`, with an index in
`epoch-reports/README.md` and a cursor in
`epoch-epics-relay/state/report-state.json`. Epoch 1151 was seeded from the live
explorer API and GitHub API.

| # | Task | Owner/agent | Date | Status |
|---|------|-------------|------|--------|
| 1 | Add `epoch_report.py` with epoch detection, GitHub commit collection, Fuego RPC stats, Markdown report, index, and state cursor | Buffy (Freebuff) | 2026-12-26 | DONE |
| 2 | Add root workflow `.github/workflows/epoch-report.yml` (4-hour schedule, manual `epoch` input, report commit) | Buffy (Freebuff) | 2026-12-26 | DONE |
| 3 | Seed epoch 1151 report from live data and document the workflow and secrets in `epoch-epics-relay/README.md` | Buffy (Freebuff) | 2026-12-26 | DONE |
| 4 | Verify compile, live report generation, no-op rerun, and bad-RPC failure | Buffy (Freebuff) | 2026-12-26 | DONE |

### Assumptions

- Epoch 1 covers blocks 0–899; epoch N covers `(N - 1) * 900` through `N * 900 - 1`, matching `Blockchain::processBlockEpochWork`.
- The default `FUEGO_RPC_URL` is the public `xfg-explorer` API `https://explore-xfg.loudmining.com/api`. It runs daemon 1.10.03, so HEAT/CD fields are zero or absent; a current mainnet daemon RPC secret gives full data. This is stated in the report warning and README.
- The workflow runs on GitHub Actions and commits reports to `main` with `GITHUB_TOKEN` (`contents: write`). The repository must allow that push.
- `ORG_READ_TOKEN` is optional for the code; without it GitHub API calls are anonymous and can hit the shared-runner limit.

### Sign-off

| Gate | Result |
|------|--------|
| Build compiles | `python3 -m py_compile epoch-epics-relay/scripts/epoch_report.py` passes |
| Tests pass | Live run wrote `epoch-reports/epoch-1151.md` (900/900 blocks, 5 commits, 0 non-coinbase transactions, XFG emitted +252.6461329); rerun printed `No new closed epoch ...` and exited 0; bad RPC URL exited 1 with a connection error |
| All tasks done | YES |

Signed: Buffy (Freebuff), 2026-12-26. OKOC gates applied (GATE-1 not triggered: no secret change or production deploy; GATE-2 this entry; GATE-3 assumptions stated; GATE-4 evidence-backed verification). Note: the seeded report was generated from live data; the workflow itself has not run on GitHub Actions until this PR is merged.
