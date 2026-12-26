#!/usr/bin/env python3
"""Publish an end-of-epoch report: GitHub commits plus Fuego on-chain stats."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ORG = "usexfg"
DEFAULT_RPC_URL = "https://explore-xfg.loudmining.com/api"
ATOMIC = 10_000_000
RATE_SCALE = 1_000_000
EPOCHS_PER_YEAR = 73
MAX_EPOCHS_PER_RUN = 4
MAX_COMMIT_PAGES = 10
HTTP_TIMEOUT = 30
USER_AGENT = "usexfg-epoch-report/1.0"

REPO_ROOT = Path(__file__).resolve().parents[2]
STATE_PATH = REPO_ROOT / "epoch-epics-relay" / "state" / "report-state.json"
REPORTS_DIR = REPO_ROOT / "epoch-reports"


class RpcError(Exception):
    pass


class ApiError(Exception):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def iso_from_ts(ts: int) -> str:
    return datetime.fromtimestamp(int(ts), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def display_time(iso: str) -> str:
    return iso.replace("T", " ").replace("Z", " UTC")


def clean_text(value, limit: int = 240) -> str:
    text = re.sub(r"[\x00-\x1f\x7f]+", " ", str(value or ""))
    text = re.sub(r"\s+", " ", text).strip()
    text = text.replace("<", "&lt;").replace(">", "&gt;")
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "..."
    return text


def as_int(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def format_amount(value, decimals: int = 7) -> str:
    if value is None:
        return "n/a"
    whole, fraction = divmod(int(value), ATOMIC)
    fraction_text = f"{fraction:0{decimals}d}".rstrip("0")
    return f"{whole:,}" + (f".{fraction_text}" if fraction_text else "")


def format_signed_amount(value) -> str:
    if value is None:
        return "n/a"
    sign = "+" if value >= 0 else "-"
    return sign + format_amount(abs(int(value)))


def format_percent(rate_fixed) -> str:
    if rate_fixed is None:
        return "n/a"
    percent = rate_fixed / (RATE_SCALE / 100)
    text = f"{percent:.4f}".rstrip("0").rstrip(".")
    return f"{text}%"


def format_annualized(rate_fixed) -> str:
    if rate_fixed is None:
        return "n/a"
    percent = (rate_fixed / (RATE_SCALE / 100)) * EPOCHS_PER_YEAR
    text = f"{percent:.2f}".rstrip("0").rstrip(".")
    return f"{text}%"


def format_bytes(value) -> str:
    if value is None:
        return "n/a"
    if value >= 1_000_000:
        return f"{value / 1_000_000:.2f} MB ({value:,} bytes)"
    if value >= 1_000:
        return f"{value / 1_000:.2f} KB ({value:,} bytes)"
    return f"{value:,} bytes"


def escape_cell(value) -> str:
    return str(value).replace("|", "\\|")


def safe_url(url: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    host = parsed.hostname or ""
    if parsed.port:
        host = f"{host}:{parsed.port}"
    return f"{parsed.scheme}://{host}{parsed.path}"


def normalize_base(url: str | None) -> str:
    base = (url or DEFAULT_RPC_URL).strip().rstrip("/")
    if base.endswith("/json_rpc"):
        base = base[: -len("/json_rpc")]
    return base


def post_json(url: str, payload=None) -> dict:
    body = json.dumps(payload if payload is not None else {}).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT) as response:
            raw = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", "replace").strip()[:200]
        except Exception:
            pass
        message = f"HTTP {exc.code} from {safe_url(url)}"
        if detail:
            message += f": {detail}"
        raise RpcError(message)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RpcError(f"request to {safe_url(url)} failed: {exc}")
    try:
        data = json.loads(raw)
    except ValueError:
        raise RpcError(f"non-JSON response from {safe_url(url)}")
    if not isinstance(data, dict):
        raise RpcError(f"unexpected response shape from {safe_url(url)}")
    return data


def rpc_call(base: str, method: str, params: dict) -> dict:
    data = post_json(
        base + "/json_rpc",
        {"jsonrpc": "2.0", "id": "epoch-report", "method": method, "params": params},
    )
    error = data.get("error")
    if error:
        message = error.get("message", error) if isinstance(error, dict) else error
        raise RpcError(f"{method}: {message}")
    result = data.get("result")
    if not isinstance(result, dict):
        raise RpcError(f"{method}: missing result")
    status = result.get("status")
    if status not in (None, "OK"):
        raise RpcError(f"{method}: {status}")
    return result


def rpc_retry(base: str, method: str, params: dict, attempts: int = 3) -> dict:
    last_error = None
    for attempt in range(attempts):
        try:
            return rpc_call(base, method, params)
        except RpcError as exc:
            last_error = exc
            if attempt + 1 < attempts:
                time.sleep(0.5 * (attempt + 1))
    raise last_error


def endpoint(base: str, path: str, payload=None) -> dict:
    data = post_json(base + path, payload if payload is not None else {})
    status = data.get("status")
    if status not in (None, "OK"):
        raise RpcError(f"{path}: {status}")
    return data


def optional_endpoint(base: str, path: str, payload, label: str, warnings: list):
    try:
        return endpoint(base, path, payload)
    except RpcError as exc:
        warnings.append(f"{label} unavailable: {exc}")
        return None


def fetch_chain_state(base: str) -> dict:
    info = None
    try:
        info = endpoint(base, "/getinfo", {})
    except RpcError:
        info = None
    count = as_int((info or {}).get("height"))
    if not count or count < 1:
        result = rpc_retry(base, "getblockcount", {})
        count = as_int(result.get("count"))
    if not count or count < 1:
        raise RpcError("node returned no block height")
    return {"count": count, "tip": count - 1, "info": info or {}}


def fetch_header(base: str, height: int) -> dict:
    result = rpc_retry(base, "getblockheaderbyheight", {"height": height})
    header = result.get("block_header") or {}
    timestamp = as_int(header.get("timestamp"))
    block_hash = header.get("hash")
    if timestamp is None or not block_hash:
        raise RpcError(f"block header {height} is missing timestamp or hash")
    return {
        "height": as_int(header.get("height")) or height,
        "timestamp": timestamp,
        "hash": block_hash,
        "reward": as_int(header.get("reward")),
    }


def fetch_block_supply(base: str, height: int, block_hash: str) -> dict:
    result = rpc_call(base, "f_block_json", {"hash": block_hash})
    block = result.get("block") or {}
    coins = as_int(block.get("alreadyGeneratedCoins"))
    if coins is None:
        raise RpcError(f"block {height} has no alreadyGeneratedCoins")
    return {
        "height": height,
        "emitted_xfg_atomic": coins,
        "generated_transactions": as_int(block.get("alreadyGeneratedTransactions")),
    }


def collect_block_stats(base: str, start_height: int, end_height: int) -> dict:
    blocks = {}
    height = end_height
    while height >= start_height:
        result = rpc_retry(base, "f_blocks_list_json", {"height": height})
        for raw in result.get("blocks") or []:
            block_height = as_int(raw.get("height"))
            if block_height is None:
                continue
            if start_height <= block_height <= end_height:
                blocks[block_height] = raw
        height -= 30
    expected = end_height - start_height + 1
    missing = expected - len(blocks)
    if not blocks:
        raise RpcError("f_blocks_list_json returned no blocks")
    tx_counts = {}
    total_bytes = 0
    for block_height, raw in blocks.items():
        tx_count = as_int(raw.get("tx_count"))
        tx_counts[block_height] = max((tx_count or 1) - 1, 0)
        total_bytes += as_int(raw.get("cumul_size")) or 0
    total_tx = sum(tx_counts.values())
    active_blocks = sum(1 for count in tx_counts.values() if count > 0)
    busiest_height = max(tx_counts, key=lambda item: (tx_counts[item], -item))
    return {
        "blocks_expected": expected,
        "blocks_collected": len(blocks),
        "missing_blocks": missing,
        "transactions": total_tx,
        "active_blocks": active_blocks,
        "avg_tx_per_block": total_tx / len(blocks),
        "max_tx": tx_counts[busiest_height],
        "max_tx_height": busiest_height,
        "total_bytes": total_bytes,
    }


def github_get(path: str, token: str | None, params: dict | None = None):
    url = "https://api.github.com" + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": USER_AGENT,
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if token and exc.code in (401, 403, 404):
            return github_get(path, None, params)
        detail = ""
        try:
            payload = json.loads(exc.read().decode("utf-8", "replace"))
            detail = payload.get("message", "")
        except Exception:
            pass
        message = f"HTTP {exc.code} from GitHub {path}"
        if detail:
            message += f": {detail}"
        hdrs = exc.headers or {}
        if hdrs.get("x-ratelimit-remaining") == "0" and hdrs.get("x-ratelimit-reset"):
            try:
                reset = datetime.fromtimestamp(int(hdrs["x-ratelimit-reset"]), timezone.utc)
                message += f" (rate limit resets {reset.strftime('%Y-%m-%dT%H:%M:%SZ')})"
            except ValueError:
                pass
        raise ApiError(message)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise ApiError(f"GitHub request {path} failed: {exc}")


def fetch_active_repos(token: str | None) -> list[dict]:
    repos = []
    page = 1
    while page <= 10:
        batch = github_get(
            f"/orgs/{ORG}/repos",
            token,
            {"type": "all", "per_page": 100, "page": page},
        )
        if not isinstance(batch, list):
            raise ApiError("unexpected organization repositories response")
        for raw in batch:
            if raw.get("archived"):
                continue
            repos.append(
                {
                    "full_name": raw.get("full_name") or "",
                    "name": raw.get("name") or "",
                    "default_branch": raw.get("default_branch") or "main",
                }
            )
        if len(batch) < 100:
            break
        page += 1
    repos = [repo for repo in repos if repo["full_name"]]
    repos.sort(key=lambda repo: repo["full_name"].lower())
    if not repos:
        raise ApiError(f"no active repositories found for {ORG}")
    return repos


def normalize_commit(raw: dict) -> dict:
    commit = raw.get("commit") or {}
    message = (commit.get("message") or "").strip()
    title = message.splitlines()[0] if message else "(no commit message)"
    author = (
        (raw.get("author") or {}).get("login")
        or (commit.get("author") or {}).get("name")
        or "unknown"
    )
    date = (
        (commit.get("author") or {}).get("date")
        or (commit.get("committer") or {}).get("date")
        or ""
    )
    return {
        "sha": raw.get("sha") or "",
        "short": (raw.get("sha") or "")[:8],
        "title": clean_text(title, 220),
        "author": clean_text(author, 60),
        "date": date,
        "url": raw.get("html_url") or "",
        "merge": len(raw.get("parents") or []) > 1,
    }


def fetch_repo_commits(
    repo: dict, since_iso: str, until_iso: str, token: str | None
) -> tuple[list[dict], bool]:
    commits = []
    truncated = False
    for page in range(1, MAX_COMMIT_PAGES + 1):
        batch = github_get(
            f"/repos/{repo['full_name']}/commits",
            token,
            {
                "sha": repo["default_branch"],
                "since": since_iso,
                "until": until_iso,
                "per_page": 100,
                "page": page,
            },
        )
        if not isinstance(batch, list):
            raise ApiError(f"unexpected commits response for {repo['full_name']}")
        commits.extend(normalize_commit(raw) for raw in batch)
        if len(batch) < 100:
            break
        if page == MAX_COMMIT_PAGES:
            truncated = True
    commits.sort(key=lambda item: (item["date"], item["short"]))
    return commits, truncated


def collect_github_activity(
    start_iso: str, end_iso: str, token: str | None, warnings: list
) -> dict:
    try:
        repos = fetch_active_repos(token)
    except ApiError as exc:
        raise ApiError(f"active repository list failed: {exc}")
    results = []
    for repo in repos:
        entry = {
            "full_name": repo["full_name"],
            "default_branch": repo["default_branch"],
            "commits": [],
            "error": None,
            "truncated": False,
        }
        try:
            commits, truncated = fetch_repo_commits(repo, start_iso, end_iso, token)
            entry["commits"] = commits
            entry["truncated"] = truncated
            if truncated:
                warnings.append(
                    f"{repo['full_name']}: more than {MAX_COMMIT_PAGES * 100} commits; list was capped"
                )
        except ApiError as exc:
            entry["error"] = str(exc)
            warnings.append(f"{repo['full_name']} commits unavailable: {exc}")
        results.append(entry)
    total_commits = sum(len(entry["commits"]) for entry in results)
    author_counts = {}
    for entry in results:
        for commit in entry["commits"]:
            author_counts[commit["author"]] = author_counts.get(commit["author"], 0) + 1
    top_authors = sorted(author_counts.items(), key=lambda item: (-item[1], item[0]))
    return {
        "repos": results,
        "total_repos": len(results),
        "repos_with_commits": sum(1 for entry in results if entry["commits"]),
        "commits": total_commits,
        "authors": len(author_counts),
        "top_authors": top_authors,
    }


def build_report(
    base: str,
    epoch: int,
    epoch_blocks: int,
    chain: dict,
    gh_token: str | None,
) -> dict:
    warnings = []
    start_height = (epoch - 1) * epoch_blocks
    end_height = epoch * epoch_blocks - 1
    start_header = fetch_header(base, start_height)
    end_header = fetch_header(base, end_height)
    start_ts = start_header["timestamp"]
    end_ts = end_header["timestamp"]
    if end_ts < start_ts:
        raise RpcError("epoch end timestamp is earlier than start timestamp")
    start_iso = iso_from_ts(start_ts)
    end_iso = iso_from_ts(end_ts)

    try:
        tx_stats = collect_block_stats(base, start_height, end_height)
        if tx_stats["missing_blocks"]:
            warnings.append(
                f"{tx_stats['missing_blocks']} of {tx_stats['blocks_expected']} blocks were not returned by f_blocks_list_json"
            )
    except RpcError as exc:
        tx_stats = None
        warnings.append(f"transaction stats unavailable: {exc}")

    supply_start = None
    supply_end = None
    try:
        supply_start = fetch_block_supply(base, start_height, start_header["hash"])
    except RpcError as exc:
        warnings.append(f"start-of-epoch supply unavailable: {exc}")
    try:
        supply_end = fetch_block_supply(base, end_height, end_header["hash"])
    except RpcError as exc:
        warnings.append(f"end-of-epoch supply unavailable: {exc}")
    xfg_delta = None
    if supply_start and supply_end:
        xfg_delta = supply_end["emitted_xfg_atomic"] - supply_start["emitted_xfg_atomic"]

    history = optional_endpoint(
        base, "/get_epoch_history", {"count": 100}, "epoch history", warnings
    )
    history_entry = None
    if history:
        for entry in history.get("epochs") or []:
            if as_int(entry.get("epoch_number")) == epoch:
                history_entry = entry
                break
        if history_entry is None:
            warnings.append(
                f"epoch {epoch} is not present in the node's last 100 epoch reports"
            )
    fee_pool = optional_endpoint(
        base, "/get_fee_pool_info", {}, "fee pool info", warnings
    )
    heat_metrics = optional_endpoint(
        base, "/heat_metrics", {}, "HEAT metrics", warnings
    )

    locked = as_int((history_entry or {}).get("total_cd_locked_at_start"))
    rate = as_int((history_entry or {}).get("fee_rate_fixed_point"))
    swap_fees = as_int((history_entry or {}).get("swap_fees_collected"))
    distributed = as_int((history_entry or {}).get("total_fees_distributed"))
    estimated_interest = (
        locked * rate // RATE_SCALE if locked is not None and rate is not None else None
    )
    if (
        history_entry
        and as_int(history_entry.get("fee_rate_fixed_point")) == 0
        and as_int(history_entry.get("total_cd_locked_at_start")) == 0
        and (as_int((heat_metrics or {}).get("heat_supply")) or 0) == 0
    ):
        warnings.append(
            "node reports zero HEAT/CD values; it may be an older daemon. Set FUEGO_RPC_URL to a current node for full HEAT and CD data."
        )

    github = collect_github_activity(start_iso, end_iso, gh_token, warnings)
    info = chain.get("info") or {}
    return {
        "epoch": epoch,
        "epoch_blocks": epoch_blocks,
        "start_block": start_height,
        "end_block": end_height,
        "start_iso": start_iso,
        "end_iso": end_iso,
        "generated_at": utc_now(),
        "node": {
            "url": safe_url(base),
            "version": info.get("version"),
            "network": info.get("network"),
            "height": chain.get("count"),
            "tip_height": chain.get("tip"),
        },
        "supply": {
            "start": supply_start,
            "end": supply_end,
            "delta_atomic": xfg_delta,
            "heat_supply_atomic": as_int((heat_metrics or {}).get("heat_supply")),
            "total_burned_xfg_atomic": as_int((heat_metrics or {}).get("total_burned_xfg")),
        },
        "interest": {
            "swap_fees_atomic": swap_fees,
            "cd_locked_atomic": locked,
            "fee_rate_fixed_point": rate,
            "total_fees_distributed_atomic": distributed,
            "estimated_interest_atomic": estimated_interest,
            "fee_pool_balance_atomic": as_int((fee_pool or {}).get("fee_pool_balance")),
            "bonus_vault_balance_atomic": as_int((fee_pool or {}).get("bonus_vault_balance")),
            "current_epoch_number_node": as_int((fee_pool or {}).get("current_epoch_number")),
        },
        "transactions": tx_stats,
        "github": github,
        "warnings": warnings,
    }


def render_report(data: dict) -> str:
    epoch = data["epoch"]
    supply = data["supply"]
    interest = data["interest"]
    tx_stats = data["transactions"]
    github = data["github"]
    node = data["node"]
    lines = [
        f"# Epoch {epoch} — Fuego network and GitHub report",
        "",
        f"- Generated: {data['generated_at']}",
        f"- Block range: {data['start_block']:,}–{data['end_block']:,} ({data['epoch_blocks']:,} blocks)",
        f"- Epoch window: {display_time(data['start_iso'])} → {display_time(data['end_iso'])}",
        f"- Node: `{node['url']}` (version {node.get('version') or 'unknown'}, height {node.get('height')})",
        "",
        "## Summary",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| GitHub commits | {github['commits']:,} across {github['repos_with_commits']:,} of {github['total_repos']:,} active repositories |",
        f"| GitHub authors | {github['authors']:,} |",
        f"| XFG emitted change | {format_signed_amount(supply['delta_atomic'])} XFG |",
    ]
    if tx_stats:
        lines.append(
            f"| Transactions (non-coinbase) | {tx_stats['transactions']:,} in {tx_stats['active_blocks']:,} active blocks |"
        )
        lines.append(f"| Block data size | {format_bytes(tx_stats['total_bytes'])} |")
    else:
        lines.append("| Transactions (non-coinbase) | n/a |")
    if interest["fee_rate_fixed_point"] is not None:
        lines.append(
            f"| CD yield (this epoch) | {format_percent(interest['fee_rate_fixed_point'])} per epoch · {format_annualized(interest['fee_rate_fixed_point'])} annualized simple |"
        )
    else:
        lines.append("| CD yield (this epoch) | n/a |")
    lines += [
        "",
        "## GitHub activity",
        "",
        f"Commits on default branches of active `{ORG}` repositories in the epoch time window.",
        "",
        "| Repository | Commits | Contributors |",
        "|---|---|---|",
    ]
    repo_rows = sorted(
        github["repos"],
        key=lambda entry: (-len(entry["commits"]), entry["full_name"].lower()),
    )
    for entry in repo_rows:
        if entry["error"]:
            lines.append(f"| {entry['full_name']} | n/a | n/a |")
            continue
        contributors = sorted({commit["author"] for commit in entry["commits"]})
        contributor_text = ", ".join(contributors) if contributors else "—"
        lines.append(
            f"| [{entry['full_name']}](https://github.com/{entry['full_name']}) | {len(entry['commits']):,} | {escape_cell(contributor_text)} |"
        )
    if github["top_authors"]:
        top_text = ", ".join(f"{name} ({count})" for name, count in github["top_authors"][:8])
        lines += ["", f"Top authors: {top_text}."]
    lines += ["", "### Commits", ""]
    any_commits = False
    for entry in github["repos"]:
        if not entry["commits"]:
            continue
        any_commits = True
        lines.append(f"#### {entry['full_name']} — {len(entry['commits']):,} commit(s)")
        lines.append("")
        for commit in entry["commits"]:
            date = commit["date"][:10] if commit["date"] else "unknown date"
            merge = " (merge)" if commit["merge"] else ""
            lines.append(
                f"- [{commit['short']}]({commit['url']}) {commit['title']}{merge} — {commit['author']}, {date}"
            )
        lines.append("")
    if not any_commits:
        lines += ["No commits on default branches in this epoch window.", ""]

    lines += [
        "## On-chain network stats",
        "",
        "### Supply",
        "",
        "| Metric | Value |",
        "|---|---|",
    ]
    start_supply = supply.get("start") or {}
    end_supply = supply.get("end") or {}
    lines.append(
        f"| XFG emitted at block {data['start_block']:,} | {format_amount(start_supply.get('emitted_xfg_atomic'))} XFG |"
    )
    lines.append(
        f"| XFG emitted at block {data['end_block']:,} | {format_amount(end_supply.get('emitted_xfg_atomic'))} XFG |"
    )
    lines.append(f"| XFG emitted change in epoch | {format_signed_amount(supply['delta_atomic'])} XFG |")
    lines.append(
        f"| HEAT supply (report-time snapshot) | {format_amount(supply.get('heat_supply_atomic'))} HEAT |"
    )
    lines.append(
        f"| CD principal locked at epoch start | {format_amount(interest.get('cd_locked_atomic'))} HEAT |"
    )
    lines.append(
        f"| XFG burned for HEAT minting (report-time) | {format_amount(supply.get('total_burned_xfg_atomic'))} XFG |"
    )
    lines += [
        "",
        "### Interest and CD yield",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Swap fees collected in epoch | {format_amount(interest.get('swap_fees_atomic'))} XFG |",
        f"| CD principal locked at epoch start | {format_amount(interest.get('cd_locked_atomic'))} HEAT |",
        f"| Epoch fee rate (fixed point) | {interest.get('fee_rate_fixed_point') if interest.get('fee_rate_fixed_point') is not None else 'n/a'} (1,000,000 = 100%) |",
        f"| Epoch yield | {format_percent(interest.get('fee_rate_fixed_point'))} |",
        f"| Simple annualized yield ({EPOCHS_PER_YEAR} epochs/year) | {format_annualized(interest.get('fee_rate_fixed_point'))} |",
        f"| Estimated HEAT interest credited | {format_amount(interest.get('estimated_interest_atomic'))} HEAT |",
        f"| Total fees distributed (RPC field) | {format_amount(interest.get('total_fees_distributed_atomic'))} HEAT |",
        f"| CD yield pool balance (report-time) | {format_amount(interest.get('fee_pool_balance_atomic'))} HEAT |",
        f"| Bonus vault balance (report-time) | {format_amount(interest.get('bonus_vault_balance_atomic'))} HEAT |",
        "",
        "### Transactions",
        "",
    ]
    if tx_stats:
        avg_interval = None
        if tx_stats["blocks_collected"] > 1:
            start_ts = int(datetime.fromisoformat(data["start_iso"].replace("Z", "+00:00")).timestamp())
            end_ts = int(datetime.fromisoformat(data["end_iso"].replace("Z", "+00:00")).timestamp())
            avg_interval = (end_ts - start_ts) / (tx_stats["blocks_collected"] - 1)
        lines += [
            "| Metric | Value |",
            "|---|---|",
            f"| Blocks collected | {tx_stats['blocks_collected']:,} of {tx_stats['blocks_expected']:,} |",
            f"| Non-coinbase transactions | {tx_stats['transactions']:,} |",
            f"| Blocks with transactions | {tx_stats['active_blocks']:,} |",
            f"| Average transactions per block | {tx_stats['avg_tx_per_block']:.2f} |",
            f"| Busiest block | {tx_stats['max_tx']:,} tx at height {tx_stats['max_tx_height']:,} |",
            f"| Total block data size | {format_bytes(tx_stats['total_bytes'])} |",
            f"| Average block interval | {f'{avg_interval:.1f} s' if avg_interval is not None else 'n/a'} |",
        ]
    else:
        lines += ["Transaction stats are not available for this report. See warnings below."]
    lines += [
        "",
        "## Notes",
        "",
        f"- Data sources: GitHub REST API for active `{ORG}` repositories and the Fuego daemon RPC at `{node['url']}`.",
        "- Commits are filtered by commit date on each repository's default branch, across the epoch block time window.",
        "- Blocks are `(epoch - 1) × 900` through `epoch × 900 - 1`; block 0 is genesis.",
        "- `fee_rate_fixed_point` uses 1,000,000 = 100% per epoch. The annualized figure is simple (73 five-day epochs per year).",
        "- Estimated HEAT interest is `CD principal at epoch start × fee rate`. CD yield is paid from protocol fees and is variable, not a promise.",
        "- Older Fuego nodes may omit or zero HEAT, CD, and pool fields; those values appear as 0 or n/a.",
    ]
    if data["warnings"]:
        lines += ["", "### Warnings", ""]
        lines += [f"- {warning}" for warning in data["warnings"]]
    lines.append("")
    return "\n".join(lines)


def load_json(path: Path, default):
    if not path.exists():
        return default
    try:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    tmp.replace(path)


def write_index(reports_dir: Path, state: dict) -> None:
    reports = state.get("reports") or {}
    files = sorted(
        reports_dir.glob("epoch-*.md"),
        key=lambda path: int(re.search(r"(\d+)", path.stem).group(1)),
        reverse=True,
    )
    lines = [
        "# Epoch reports",
        "",
        "End-of-epoch reports for Fuego: GitHub commits across active `usexfg` repositories plus on-chain supply, interest, and transaction stats. Newest first.",
        "",
        "| Epoch | Blocks | Window (UTC) | GitHub commits | Transactions | XFG supply change | Report |",
        "|---|---|---|---|---|---|---|",
    ]
    for path in files:
        match = re.search(r"(\d+)", path.stem)
        if not match:
            continue
        epoch = match.group(1)
        meta = reports.get(epoch) or {}
        blocks = (
            f"{meta.get('start_block'):,}–{meta.get('end_block'):,}"
            if meta.get("start_block") is not None and meta.get("end_block") is not None
            else "n/a"
        )
        window = (
            f"{display_time(meta['window_start'])} → {display_time(meta['window_end'])}"
            if meta.get("window_start") and meta.get("window_end")
            else "n/a"
        )
        commits = f"{meta['commits']:,}" if meta.get("commits") is not None else "n/a"
        txs = (
            f"{meta['transactions']:,}"
            if meta.get("transactions") is not None
            else "n/a"
        )
        delta = meta.get("xfg_delta") or "n/a"
        lines.append(
            f"| {epoch} | {blocks} | {window} | {commits} | {txs} | {delta} | [epoch-{epoch}.md](epoch-{epoch}.md) |"
        )
    if not files:
        lines.append("| — | — | — | — | — | — | — |")
    lines.append("")
    (reports_dir / "README.md").write_text("\n".join(lines), encoding="utf-8")


def determine_pending_epochs(state: dict, closed_epoch: int, forced_epoch: int | None):
    if forced_epoch is not None:
        if forced_epoch < 1 or forced_epoch > closed_epoch:
            raise ValueError(
                f"epoch {forced_epoch} is not closed; latest closed epoch is {closed_epoch}"
            )
        return [forced_epoch], []
    last_reported = int(state.get("last_reported_epoch") or 0)
    if closed_epoch < 1 or closed_epoch <= last_reported:
        return [], []
    if last_reported == 0:
        return [closed_epoch], []
    pending = list(range(last_reported + 1, closed_epoch + 1))
    skipped = []
    if len(pending) > MAX_EPOCHS_PER_RUN:
        skipped = pending[:-MAX_EPOCHS_PER_RUN]
        pending = pending[-MAX_EPOCHS_PER_RUN:]
    return pending, skipped


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Write an epoch report for commits and on-chain network stats."
    )
    parser.add_argument("--epoch", type=int, default=None, help="Closed epoch to report.")
    args = parser.parse_args(argv)

    forced_epoch = args.epoch
    env_epoch = (os.environ.get("REPORT_EPOCH") or "").strip()
    if forced_epoch is None and env_epoch:
        try:
            forced_epoch = int(env_epoch)
        except ValueError:
            print(f"error: REPORT_EPOCH must be an integer, got {env_epoch!r}", file=sys.stderr)
            return 2

    try:
        epoch_blocks = int(os.environ.get("EPOCH_BLOCKS", "900"))
    except ValueError:
        print("error: EPOCH_BLOCKS must be an integer", file=sys.stderr)
        return 2
    if epoch_blocks < 1:
        print("error: EPOCH_BLOCKS must be positive", file=sys.stderr)
        return 2

    base = normalize_base(os.environ.get("FUEGO_RPC_URL"))
    token = (os.environ.get("ORG_READ_TOKEN") or "").strip() or None
    state = load_json(STATE_PATH, {"last_reported_epoch": 0, "reports": {}})
    state.setdefault("reports", {})

    try:
        chain = fetch_chain_state(base)
    except RpcError as exc:
        print(f"error: cannot read Fuego RPC {safe_url(base)}: {exc}", file=sys.stderr)
        return 1
    closed_epoch = chain["tip"] // epoch_blocks
    try:
        pending, skipped = determine_pending_epochs(state, closed_epoch, forced_epoch)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not pending:
        print(
            f"No new closed epoch: node tip {chain['tip']} is in epoch {closed_epoch}; "
            f"last reported epoch is {state.get('last_reported_epoch', 0)}."
        )
        return 0

    skipped_note = []
    if skipped:
        skipped_note.append(
            f"Epochs {skipped[0]}–{skipped[-1]} were skipped because {len(skipped) + len(pending)} epochs were pending in one run (limit {MAX_EPOCHS_PER_RUN})."
        )

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    for epoch in pending:
        try:
            data = build_report(base, epoch, epoch_blocks, chain, token)
        except (RpcError, ApiError) as exc:
            print(f"error: epoch {epoch} report failed: {exc}", file=sys.stderr)
            return 1
        if skipped_note and epoch == pending[0]:
            data["warnings"].extend(skipped_note)
        path = REPORTS_DIR / f"epoch-{epoch}.md"
        path.write_text(render_report(data), encoding="utf-8")
        state["reports"][str(epoch)] = {
            "start_block": data["start_block"],
            "end_block": data["end_block"],
            "window_start": data["start_iso"],
            "window_end": data["end_iso"],
            "commits": data["github"]["commits"],
            "transactions": (
                data["transactions"]["transactions"] if data["transactions"] else None
            ),
            "xfg_delta": (
                format_signed_amount(data["supply"]["delta_atomic"])
                if data["supply"]["delta_atomic"] is not None
                else None
            ),
        }
        previous = int(state.get("last_reported_epoch") or 0)
        if epoch > previous:
            state["last_reported_epoch"] = epoch
        state["network"] = data["node"].get("network")
        state["epoch_blocks"] = epoch_blocks
        state["updated_at"] = utc_now()
        save_json(STATE_PATH, state)
        write_index(REPORTS_DIR, state)
        print(
            f"Wrote {path}: {data['github']['commits']} commits, "
            f"{data['transactions']['transactions'] if data['transactions'] else 'n/a'} transactions, "
            f"{len(data['warnings'])} warning(s)."
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
