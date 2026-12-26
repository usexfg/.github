# Epoch Epics — End-of-Epoch Reports

The active workflow is `.github/workflows/epoch-report.yml`. At each closed
Fuego epoch (~900 blocks / 5 days) it publishes a GitHub report in
`epoch-reports/epoch-<n>.md` and updates `epoch-reports/README.md` and
`epoch-epics-relay/state/report-state.json`.

Each report covers:

- GitHub commits on default branches of all active `usexfg` repositories in the
  epoch time window (taken from block timestamps), with authors and links.
- On-chain supply: XFG emitted at epoch start/end and the change, HEAT supply
  snapshot, XFG burned for HEAT minting.
- Interest: epoch swap fees, CD principal locked at epoch start, epoch fee rate,
  simple annualized yield, estimated HEAT interest, CD yield pool and bonus vault.
- Transactions: non-coinbase count, active blocks, average and peak transactions,
  total block data size, and average block interval.

## How the GitHub report runs

- Schedule: every 4 hours (`15 */4 * * *`) plus `workflow_dispatch` with an
  optional closed `epoch` input.
- The script reads the node tip; closed epoch = `(height - 1) // 900`. The first
  run reports the latest closed epoch. Later runs report pending epochs, up to 4
  per run. A rerun with no new closed epoch exits 0 without writing files.
- Blocks for epoch `N` are `(N - 1) * 900` through `N * 900 - 1`.
- `FUEGO_RPC_URL` sets the daemon RPC base URL. Default:
  `https://explore-xfg.loudmining.com/api` (the public xfg-explorer API). The
  default node runs an older 1.10.x daemon and reports zero/absent HEAT and CD
  fields; set the secret to a current mainnet daemon RPC for full data.
- `ORG_READ_TOKEN` is a read-only fine-grained PAT or GitHub App token with
  access to the `usexfg` repositories. Without it the script uses the anonymous
  GitHub API and can hit shared-runner rate limits.
- The workflow commits with `GITHUB_TOKEN` (`contents: write`). The repository
  must allow GitHub Actions to push to `main`, and branch protection must not
  block the report commit.

### Secrets for the GitHub report

| Name | Required | Value |
|------|----------|-------|
| `FUEGO_RPC_URL` | no | Fuego daemon RPC base URL, e.g. `http://node:18180` or a public `/api` base. Defaults to the explorer API above. Must be reachable from GitHub Actions. |
| `ORG_READ_TOKEN` | recommended | Fine-grained token with read-only `Contents` and `Metadata` on `usexfg` repositories. |

The legacy Discord relay secrets (`MAINNET_WEBHOOK_URL`, `REPO_WEBHOOKS`,
`DISCORD_WEBHOOK_URL`, `GEMINI_API_KEY`) are only used by the earlier relay
files described below.

### Files for the GitHub report

```
epoch-report machinery:
├── .github/workflows/epoch-report.yml   # active scheduled workflow (repo root)
├── epoch-epics-relay/scripts/epoch_report.py
├── epoch-epics-relay/state/report-state.json
└── epoch-reports/                       # epoch-<n>.md reports + README index
```

Manual run from the repository root:

```bash
FUEGO_RPC_URL=https://explore-xfg.loudmining.com/api \
  ORG_READ_TOKEN=... \
  python3 epoch-epics-relay/scripts/epoch_report.py --epoch 1151
```

## Legacy Discord relay

The files under `workflows/`, `scripts/check-epoch.sh`, and
`scripts/post-push.sh` are the earlier Discord relay. They are not active from
the repository root; the active workflow is
`.github/workflows/epoch-report.yml`.

Posts commit summaries from USEXFG GitHub repos to Discord in real time
and publishes **Epoch Epics** network reports at every Fuego epoch boundary
(~900 blocks / 5 days). Zero infrastructure — runs entirely on GitHub Actions
free tier.

## Files

```
epoch-relay/
├── workflows/
│   ├── push-notify.yml   # copy to each watched repo
│   └── epoch-watch.yml   # copy to hub repo (fuego-suite)
├── scripts/
│   ├── post-push.sh       # (unused — push-notify is self-contained)
│   └── check-epoch.sh     # epoch boundary logic for epoch-watch
├── state/
│   └── epoch-state.json   # persisted epoch cursor + repo SHAs
└── .env.example           # reference for required secrets
```

## Setup

### 1. Per-repo real-time push notifications

Copy `workflows/push-notify.yml` into each repository you want to monitor
(e.g. `usexfg/digm-platform`, `usexfg/fuego-suite`) at
`.github/workflows/push-notify.yml`.

In each repository, create **Actions secrets**:

| Name | Required | Value |
|------|----------|-------|
| `DISCORD_WEBHOOK_URL` | yes | Discord channel webhook (Channel Settings → Integrations → Webhooks) |
| `GEMINI_API_KEY` | no | Google Gemini API key (free at https://aistudio.google.com/apikey) — enables AI-generated commit summaries |

Every `git push` will now post a commit summary to that channel. If `GEMINI_API_KEY` is set, the embed description is an AI-generated summary with raw commits in a collapsed field; otherwise the raw listing is shown directly.

### 2. Epoch boundary reports (hub repo)

Copy `workflows/epoch-watch.yml` into `fuego-suite/.github/workflows/`.
Also copy the `scripts/` and `state/` directories so the workflow can
find `scripts/check-epoch.sh` and `state/epoch-state.json`.

In the hub repo, create **Actions secrets**:

| Name | Required | Value |
|------|----------|-------|
| `FUEGO_RPC_URL` | yes | Fuego daemon JSON-RPC URL (default `http://127.0.0.1:28180/json_rpc`) |
| `MAINNET_WEBHOOK_URL` | yes | Discord webhook for the network report channel |
| `REPO_WEBHOOKS` | yes | JSON map — e.g. `{"usexfg/digm-platform":"https://discord.com/api/webhooks/...","usexfg/fuego-suite":"https://discord.com/api/webhooks/..."}` |
| `GEMINI_API_KEY` | no | Google Gemini API key — enables AI summaries in per-repo epoch reports |

The workflow runs every 4 hours via `schedule` and can also be triggered
manually from the Actions tab (`workflow_dispatch`).

### 3. First run

1. Push to any watched repo — the real-time embed should appear in its channel.
2. Go to the hub repo → Actions → **Epoch Watch** → **Run workflow**.
   This primes `state/epoch-state.json` with the current epoch.
   Subsequent scheduled runs will detect the next boundary automatically.

## How it works

- **push-notify**: Inline bash reads the `push` event payload via `${{ toJSON(github.event) }}`. If `GEMINI_API_KEY` is set, commit messages are fed to Gemini 1.5 Flash for a 1-2 sentence summary; the raw listing goes into an expandable field. Without the key, the raw listing is used directly. Posts to `DISCORD_WEBHOOK_URL`.
- **epoch-watch**: Polls `FUEGO_RPC_URL` (`getblockcount`), derives epoch = `(count-1)/900`. When the epoch advances, calls the GitHub compare API for each repo to collect commits since the last known SHA. If `GEMINI_API_KEY` is set, each repo's commits are summarized by Gemini. Posts per-repo epoch summary embeds (yellow), then a network report embed (orange) titled **Epoch Epics** to the mainnet channel. State is persisted by committing `state/epoch-state.json` back to the repo.
