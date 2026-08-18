"""Tests for the experiment run registry (v2.1 Robotics/UAV)."""

import tempfile
from pathlib import Path

import pytest

from agent_memory_hieutc.config import MemoryConfig, ensure_memory_dirs
from agent_memory_hieutc.memory.run_registry import (
    best_run,
    compare_runs,
    compute_param_hash,
    generate_run_ledger,
    query_runs,
    record_run,
)
from agent_memory_hieutc.memory.sqlite_store import SQLiteStore


def _make_store(repo_root: Path) -> tuple[SQLiteStore, int, MemoryConfig]:
    cfg = MemoryConfig.resolve(repo_root)
    cfg.data["repo_name"] = "uav_test"
    ensure_memory_dirs(cfg)
    store = SQLiteStore(cfg.db_path)
    store.open()
    store.initialize_schema()
    repo_id = store.upsert_repository("uav_test", str(repo_root))
    return store, repo_id, cfg


def test_param_hash_stable_and_order_independent():
    h1 = compute_param_hash({"kp": 0.8, "ki": 0.1})
    h2 = compute_param_hash({"ki": 0.1, "kp": 0.8})
    h3 = compute_param_hash({"kp": 0.9, "ki": 0.1})
    assert h1 == h2
    assert h1 != h3
    assert compute_param_hash({}) == ""


def test_record_and_query_runs():
    with tempfile.TemporaryDirectory() as tmpdir:
        store, repo_id, _ = _make_store(Path(tmpdir))

        info1 = record_run(
            store, repo_id, Path(tmpdir), name="sitl_baseline",
            test_type="SITL", params={"MC_PITCHRATE_P": 0.15},
            metrics={"rmse": 0.12}, artifacts=["logs/f1.ulg"],
            verdict="success",
        )
        record_run(
            store, repo_id, Path(tmpdir), name="field_1",
            test_type="FIELD", params={"MC_PITCHRATE_P": 0.15},
            metrics={"rmse": 0.20}, verdict="fail",
        )

        assert info1["run_id"] == 1
        assert info1["test_type"] == "SITL"
        assert info1["param_hash"] != ""

        all_runs = query_runs(store, repo_id)
        assert len(all_runs) == 2
        # Newest first
        assert all_runs[0]["name"] == "field_1"

        sitl = query_runs(store, repo_id, test_type="SITL")
        assert len(sitl) == 1
        assert sitl[0]["metrics"]["rmse"] == 0.12
        assert sitl[0]["artifacts"] == ["logs/f1.ulg"]

        # Same params on both runs -> same hash groups them
        same_params = query_runs(store, repo_id, param_hash=info1["param_hash"])
        assert len(same_params) == 2
        store.close()


def test_record_run_invalid_test_type():
    with tempfile.TemporaryDirectory() as tmpdir:
        store, repo_id, _ = _make_store(Path(tmpdir))
        with pytest.raises(ValueError):
            record_run(store, repo_id, Path(tmpdir), test_type="FLIGHT")
        store.close()


def test_compare_runs():
    with tempfile.TemporaryDirectory() as tmpdir:
        store, repo_id, _ = _make_store(Path(tmpdir))
        a = record_run(
            store, repo_id, Path(tmpdir), test_type="SIM",
            params={"kp": 0.8, "ki": 0.1}, metrics={"rmse": 0.30},
        )
        b = record_run(
            store, repo_id, Path(tmpdir), test_type="SIM",
            params={"kp": 1.0, "ki": 0.1}, metrics={"rmse": 0.22},
        )

        cmp = compare_runs(store, a["run_id"], b["run_id"])
        assert cmp["same_params"] is False
        assert cmp["param_diff"] == {"kp": {"a": 0.8, "b": 1.0}}
        assert cmp["metric_diff"]["rmse"]["delta"] == pytest.approx(-0.08)

        with pytest.raises(ValueError):
            compare_runs(store, a["run_id"], 999)
        store.close()


def test_best_run_max_and_min():
    with tempfile.TemporaryDirectory() as tmpdir:
        store, repo_id, _ = _make_store(Path(tmpdir))
        record_run(store, repo_id, Path(tmpdir), name="r1",
                   test_type="SIM", metrics={"rmse": 0.30, "coverage": 0.7})
        record_run(store, repo_id, Path(tmpdir), name="r2",
                   test_type="SIM", metrics={"rmse": 0.10, "coverage": 0.9})
        record_run(store, repo_id, Path(tmpdir), name="r3",
                   test_type="FIELD", metrics={"rmse": 0.50})

        best_cov = best_run(store, repo_id, "coverage", mode="max")
        assert best_cov["name"] == "r2"

        best_rmse = best_run(store, repo_id, "rmse", mode="min")
        assert best_rmse["name"] == "r2"

        best_field = best_run(store, repo_id, "rmse", mode="min", test_type="FIELD")
        assert best_field["name"] == "r3"

        assert best_run(store, repo_id, "nonexistent") is None
        with pytest.raises(ValueError):
            best_run(store, repo_id, "rmse", mode="median")
        store.close()


def test_run_ledger_and_context_pack():
    with tempfile.TemporaryDirectory() as tmpdir:
        store, repo_id, cfg = _make_store(Path(tmpdir))
        record_run(
            store, repo_id, Path(tmpdir), name="sitl_pid_v2",
            test_type="SITL", params={"kp": 0.8},
            metrics={"rmse": 0.12}, verdict="success",
        )

        ledger_path = generate_run_ledger(cfg.context_dir, store, repo_id, cfg.repo_name)
        content = Path(ledger_path).read_text(encoding="utf-8")
        assert "sitl_pid_v2" in content
        assert "SITL" in content
        assert "rmse=0.12" in content

        # Compact context pack must include recent runs + generate the ledger
        from agent_memory_hieutc.memory.context_pack import generate_context_pack
        files = generate_context_pack(cfg, store, repo_id)
        assert any(f.endswith("RUN_LEDGER.md") for f in files)
        compact = (cfg.context_dir / "CONTEXT_COMPACT.md").read_text(encoding="utf-8")
        assert "Recent runs" in compact
        assert "rmse=0.12" in compact
        store.close()
