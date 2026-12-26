# Epoch 1151 — Fuego network and GitHub report

- Generated: 2026-12-26T08:04:44Z
- Block range: 1,035,000–1,035,899 (900 blocks)
- Epoch window: 2026-12-20 04:54:24 UTC → 2026-12-24 16:35:41 UTC
- Node: `https://explore-xfg.loudmining.com/api` (version 1.10.03, height 1036231)

## Summary

| Metric | Value |
|---|---|
| GitHub commits | 5 across 2 of 17 active repositories |
| GitHub authors | 3 |
| XFG emitted change | +252.6461329 XFG |
| Transactions (non-coinbase) | 0 in 0 active blocks |
| Block data size | 509.83 KB (509,826 bytes) |
| CD yield (this epoch) | 0% per epoch · 0% annualized simple |

## GitHub activity

Commits on default branches of active `usexfg` repositories in the epoch time window.

| Repository | Commits | Contributors |
|---|---|---|
| [usexfg/fuego-valise](https://github.com/usexfg/fuego-valise) | 4 | ColinRitman, opencode |
| [usexfg/fyrcraft](https://github.com/usexfg/fyrcraft) | 1 | aejontargaryen |
| [usexfg/.github](https://github.com/usexfg/.github) | 0 | — |
| [usexfg/DIGM](https://github.com/usexfg/DIGM) | 0 | — |
| [usexfg/Eldernodes](https://github.com/usexfg/Eldernodes) | 0 | — |
| [usexfg/fango-rpc-wallet-api-php](https://github.com/usexfg/fango-rpc-wallet-api-php) | 0 | — |
| [usexfg/fuego-checkpoints](https://github.com/usexfg/fuego-checkpoints) | 0 | — |
| [usexfg/fuego-data](https://github.com/usexfg/fuego-data) | 0 | — |
| [usexfg/fuego-explorer](https://github.com/usexfg/fuego-explorer) | 0 | — |
| [usexfg/fuego-legacy-desktop](https://github.com/usexfg/fuego-legacy-desktop) | 0 | — |
| [usexfg/fuego-suite](https://github.com/usexfg/fuego-suite) | 0 | — |
| [usexfg/Guides](https://github.com/usexfg/Guides) | 0 | — |
| [usexfg/usexfg.org](https://github.com/usexfg/usexfg.org) | 0 | — |
| [usexfg/xfg-api](https://github.com/usexfg/xfg-api) | 0 | — |
| [usexfg/XFG-bounties](https://github.com/usexfg/XFG-bounties) | 0 | — |
| [usexfg/xfg-explorer](https://github.com/usexfg/xfg-explorer) | 0 | — |
| [usexfg/zk-fire](https://github.com/usexfg/zk-fire) | 0 | — |

Top authors: ColinRitman (2), opencode (2), aejontargaryen (1).

### Commits

#### usexfg/fuego-valise — 4 commit(s)

- [7157fade](https://github.com/usexfg/fuego-valise/commit/7157fade205677748e99eb175cb139c9a14e0e47) ci: use available macOS runner labels and stop swallowing install errors — opencode, 2026-12-19
- [6c2ea08d](https://github.com/usexfg/fuego-valise/commit/6c2ea08d7768d570d426d261aff56c3b715a2cb4) linux: ship one fuego-valise binary and a single-extraction artifact — opencode, 2026-12-20
- [a80d9d53](https://github.com/usexfg/fuego-valise/commit/a80d9d53aa053330bba9f948b46625792191ffc1) Merge branch 'master' into fix/valise-12-bug-remediation (merge) — ColinRitman, 2026-12-20
- [72d2e115](https://github.com/usexfg/fuego-valise/commit/72d2e115239f6af428763fd60822ec0b8701cd35) Merge pull request #20 from usexfg/fix/valise-12-bug-remediation (merge) — ColinRitman, 2026-12-20

#### usexfg/fyrcraft — 1 commit(s)

- [490e4a4f](https://github.com/usexfg/fyrcraft/commit/490e4a4f04862b369e6c149fe936b1ceb8d1379a) skill: point runbook at xfg-explorer stats as canonical app source — aejontargaryen, 2026-12-24

## On-chain network stats

### Supply

| Metric | Value |
|---|---|
| XFG emitted at block 1,035,000 | 7,705,201.0434056 XFG |
| XFG emitted at block 1,035,899 | 7,705,453.6895385 XFG |
| XFG emitted change in epoch | +252.6461329 XFG |
| HEAT supply (report-time snapshot) | 0 HEAT |
| CD principal locked at epoch start | 0 HEAT |
| XFG burned for HEAT minting (report-time) | n/a XFG |

### Interest and CD yield

| Metric | Value |
|---|---|
| Swap fees collected in epoch | 0 XFG |
| CD principal locked at epoch start | 0 HEAT |
| Epoch fee rate (fixed point) | 0 (1,000,000 = 100%) |
| Epoch yield | 0% |
| Simple annualized yield (73 epochs/year) | 0% |
| Estimated HEAT interest credited | 0 HEAT |
| Total fees distributed (RPC field) | 0 HEAT |
| CD yield pool balance (report-time) | 0 HEAT |
| Bonus vault balance (report-time) | n/a HEAT |

### Transactions

| Metric | Value |
|---|---|
| Blocks collected | 900 of 900 |
| Non-coinbase transactions | 0 |
| Blocks with transactions | 0 |
| Average transactions per block | 0.00 |
| Busiest block | 0 tx at height 1,035,000 |
| Total block data size | 509.83 KB (509,826 bytes) |
| Average block interval | 431.2 s |

## Notes

- Data sources: GitHub REST API for active `usexfg` repositories and the Fuego daemon RPC at `https://explore-xfg.loudmining.com/api`.
- Commits are filtered by commit date on each repository's default branch, across the epoch block time window.
- Blocks are `(epoch - 1) × 900` through `epoch × 900 - 1`; block 0 is genesis.
- `fee_rate_fixed_point` uses 1,000,000 = 100% per epoch. The annualized figure is simple (73 five-day epochs per year).
- Estimated HEAT interest is `CD principal at epoch start × fee rate`. CD yield is paid from protocol fees and is variable, not a promise.
- Older Fuego nodes may omit or zero HEAT, CD, and pool fields; those values appear as 0 or n/a.

### Warnings

- node reports zero HEAT/CD values; it may be an older daemon. Set FUEGO_RPC_URL to a current node for full HEAT and CD data.
