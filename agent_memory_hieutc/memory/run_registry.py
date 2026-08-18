"""Experiment run registry for long-term robotics/UAV research memory.

Each run stores: git branch + commit, test type (UNIT/SIM/SITL/HITL/FIELD),
a hashed parameter set (to find runs with identical params across branches),
metrics, artifact paths (ulog/rosbag/csv), verdict, and links to the active
phase and optional decision entry.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..git_utils import get_repo_info, is_git_repo
from ..memory.sqlite_store import SQLiteStore
from ..research.robotics_taxonomy import normalize_test_type
from ..utils.hashing import string_hash


def compute_param_hash(params: dict[str, Any]) -> str:
    """Stable 16-char hash of a parameter set (order-independent)."""
    if not params:
        return ""
    canonical = json.dumps(params, sort_keys=True, separators=(",", ":"), default=str)
    return string_hash(canonical)


def record_run(
    store: SQLiteStore,
    repo_id: int,
    repo_root: Path,
    name: str = "",
    test_type: str = "SIM",
    params: dict[str, Any] | None = None,
    metrics: dict[str, Any] | None = None,
    artifacts: list[str] | None = None,
    status: str = "completed",
    verdict: str = "",
    notes: str = "",
    decision_id: int | None = None,
) -> dict[str, Any]:
    """Record an experiment run with git context captured automatically."""
    test_type = normalize_test_type(test_type)
    params = params or {}
    metrics = metrics or {}
    artifacts = [a.replace("\\", "/") for a in (artifacts or [])]

    git = get_repo_info(repo_root) if is_git_repo(repo_root) else None
    branch = git.branch if git else ""
    commit = git.latest_commit if git else ""
    phase = store.get_memory(repo_id, "active_phase") or ""
    param_hash = compute_param_hash(params)

    if not name:
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        name = f"run_{test_type.lower()}_{ts}"

    run_id = store.insert_run(
        repo_id=repo_id, name=name, git_branch=branch, git_commit=commit,
        test_type=test_type, param_json=params, param_hash=param_hash,
        metrics_json=metrics, artifacts_json=artifacts,
        status=status, verdict=verdict, notes=notes,
        phase=phase, decision_id=decision_id,
    )
    return {
        "run_id": run_id,
        "name": name,
        "branch": branch,
        "commit": commit[:8] if commit else "",
        "test_type": test_type,
        "param_hash": param_hash,
        "phase": phase,
    }


def query_runs(
    store: SQLiteStore,
    repo_id: int,
    branch: str | None = None,
    test_type: str | None = None,
    param_hash: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Query runs by branch / test type / param hash, newest first."""
    if test_type:
        test_type = normalize_test_type(test_type)
    rows = store.get_runs(
        repo_id, branch=branch, test_type=test_type,
        param_hash=param_hash, limit=limit,
    )
    return [_hydrate_run(r) for r in rows]


def compare_runs(store: SQLiteStore, run_id_a: int, run_id_b: int) -> dict[str, Any]:
    """Compare two runs: parameter diff + metric deltas."""
    a = store.get_run(run_id_a)
    b = store.get_run(run_id_b)
    if not a or not b:
        missing = run_id_a if not a else run_id_b
        raise ValueError(f"Run not found: {missing}")
    a, b = _hydrate_run(a), _hydrate_run(b)

    params_a, params_b = a["params"], b["params"]
    param_diff: dict[str, dict[str, Any]] = {}
    for key in sorted(set(params_a) | set(params_b)):
        va, vb = params_a.get(key), params_b.get(key)
        if va != vb:
            param_diff[key] = {"a": va, "b": vb}

    metrics_a, metrics_b = a["metrics"], b["metrics"]
    metric_diff: dict[str, dict[str, Any]] = {}
    for key in sorted(set(metrics_a) | set(metrics_b)):
        va, vb = metrics_a.get(key), metrics_b.get(key)
        entry: dict[str, Any] = {"a": va, "b": vb}
        if isinstance(va, (int, float)) and isinstance(vb, (int, float)):
            entry["delta"] = round(vb - va, 6)
        metric_diff[key] = entry

    return {
        "run_a": _run_header(a),
        "run_b": _run_header(b),
        "same_params": a["param_hash"] == b["param_hash"] and bool(a["param_hash"]),
        "param_diff": param_diff,
        "metric_diff": metric_diff,
    }


def best_run(
    store: SQLiteStore,
    repo_id: int,
    metric: str,
    mode: str = "max",
    test_type: str | None = None,
    branch: str | None = None,
) -> dict[str, Any] | None:
    """Find the run with the best numeric value for a metric."""
    if mode not in ("max", "min"):
        raise ValueError(f"mode must be 'max' or 'min', got '{mode}'")
    runs = query_runs(store, repo_id, branch=branch, test_type=test_type, limit=1000)
    candidates = [
        r for r in runs
        if isinstance(r["metrics"].get(metric), (int, float))
    ]
    if not candidates:
        return None
    reverse = mode == "max"
    return sorted(candidates, key=lambda r: r["metrics"][metric], reverse=reverse)[0]


def generate_run_ledger(
    context_dir: Path,
    store: SQLiteStore,
    repo_id: int,
    repo_name: str,
    max_rows: int = 30,
) -> str:
    """Write RUN_LEDGER.md: table of runs for agent handoff context."""
    runs = query_runs(store, repo_id, limit=max_rows)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        f"# Run Ledger: {repo_name}",
        f"Updated: {now} | Total shown: {len(runs)} (newest first)",
        "",
        "| ID | Name | Branch | Commit | Test | Param hash | Key metric | Verdict |",
        "|---|---|---|---|---|---|---|---|",
    ]
    if not runs:
        lines.append("| _none_ | - | - | - | - | - | - | - |")
    for r in runs:
        metric_str = _primary_metric_str(r["metrics"])
        lines.append(
            f"| {r['run_id']} | {r['name']} | {r['git_branch'] or '-'} | "
            f"{(r['git_commit'] or '')[:8] or '-'} | {r['test_type']} | "
            f"{r['param_hash'] or '-'} | {metric_str} | {r['verdict'] or '-'} |"
        )
    lines.extend([
        "",
        "## Rules for agents",
        "- Same `param hash` = identical parameter set (comparable runs).",
        "- Use `agentmemory run compare <id1> <id2>` before claiming improvement.",
        "- Use `agentmemory run best --metric <name>` to cite best results.",
        "- Progression: UNIT -> SIM -> SITL -> HITL -> FIELD. Do not skip stages.",
    ])
    content = "\n".join(lines)
    path = context_dir / "RUN_LEDGER.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return str(path)


# ---- Internal helpers ----

def _hydrate_run(row: dict[str, Any]) -> dict[str, Any]:
    """Decode JSON columns into python objects."""
    out = dict(row)
    out["params"] = _loads(row.get("param_json"), {})
    out["metrics"] = _loads(row.get("metrics_json"), {})
    out["artifacts"] = _loads(row.get("artifacts_json"), [])
    return out


def _loads(val: Any, default: Any) -> Any:
    if isinstance(val, (dict, list)):
        return val
    if isinstance(val, str):
        try:
            parsed = json.loads(val)
            return parsed if isinstance(parsed, type(default)) else default
        except (json.JSONDecodeError, TypeError):
            return default
    return default


def _run_header(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "run_id": r["run_id"],
        "name": r["name"],
        "branch": r["git_branch"],
        "commit": (r["git_commit"] or "")[:8],
        "test_type": r["test_type"],
        "param_hash": r["param_hash"],
        "verdict": r["verdict"],
    }


def _primary_metric_str(metrics: dict[str, Any]) -> str:
    """Pick the first metric for the ledger table (insertion order)."""
    for key, val in metrics.items():
        if isinstance(val, (int, float)):
            return f"{key}={val}"
    for key, val in metrics.items():
        return f"{key}={val}"
    return "-"
