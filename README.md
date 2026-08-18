# AgentMemoryHieuTC v2.1

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![GitHub](https://img.shields.io/badge/github-hieutachi%2FAgentMemoryHieuTC-181717?logo=github)](https://github.com/hieutachi/AgentMemoryHieuTC)

Local research memory agent for AI/ML/RL/MARL **and Robotics/UAV** codebases — **compact context**, **phase tracking**, **metric LOCK**, **decision log**, and **experiment run registry** for long research projects.

**Source:** [github.com/hieutachi/AgentMemoryHieuTC](https://github.com/hieutachi/AgentMemoryHieuTC) — MIT, public, local-first.

## Installation

```bash
pip install -e .
# Optional semantic search:
pip install -e ".[embeddings]"
```

## Quick Start

```bash
cd /path/to/your/research_repo
agentmemory init --name "My MARL Project"
agentmemory scan -v
agentmemory phase set baseline
agentmemory context
# Hand off: .agent_memory_hieutc/context/NEXT_AGENT_PROMPT.md
```

## Core Commands

| Command | Description |
|---|---|
| `agentmemory init` | Initialize memory in repo |
| `agentmemory scan` | Full scan + graph + context |
| `agentmemory update` | Incremental git diff update |
| `agentmemory context` | Export compact context (~500 tokens) |
| `agentmemory ask "..."` | Keyword search (no LLM) |
| `agentmemory diff` | Changes since last scan |
| `agentmemory health` | Repository health report |
| `agentmemory verify` | Verify LOCKs + paper claims |
| `agentmemory matrix` | Experiment matrix export |

## v2.0: LOCK (freeze numbers & files)

```bash
agentmemory lock result results/table2.json --label table2
agentmemory lock config configs/mappo_train.yaml --label main_config
agentmemory lock metric table2_reward "reward=0.847,seed=3"
agentmemory lock list
agentmemory lock verify    # fails if locked file changed
agentmemory lock unlock table2
```

## v2.0: Phase tracking

```bash
agentmemory phase set baseline
agentmemory phase task "MAPPO 5 seeds on map A done"
agentmemory phase done baseline
agentmemory phase set ablation
agentmemory phase status
```

Phases: `baseline`, `ablation`, `unseen_map`, `sensitivity`, `camera_ready`, `revision`

## v2.0: Decision log

```bash
agentmemory note "Tried entropy coef 0.01 — coverage dropped" --outcome fail
agentmemory note "Best config: lr=3e-4, clip=0.2" --outcome success
```

## v2.1: Robotics/UAV extension (tiếng Việt)

Mở rộng cho nghiên cứu robotics/UAV dài hạn — lưu **run thí nghiệm** gắn với nhánh git, bộ tham số (có hash), loại kiểm thử và kết quả. Phân tích chi tiết: `docs/ROBOTICS_UAV_ANALYSIS.md`.

### Run registry — sổ cái thí nghiệm

```bash
# Ghi một run (branch/commit git được bắt tự động)
agentmemory run record -t SITL --params-file config/px4_tune.params \
    -m "rmse=0.12,settling_time=2.4" -a logs/flight_003.ulg --verdict success

# Ghi run với tham số trực tiếp
agentmemory run record -t FIELD --params "MC_PITCHRATE_P=0.15,wind_mps=4.2" \
    -m "rmse=0.31" --verdict fail --notes "GPS yếu, gió giật"

# Truy vấn
agentmemory run list --branch feature/mpc --test-type SITL
agentmemory run list --param-hash a1b2c3d4e5f6a7b8   # các run cùng bộ tham số
agentmemory run compare 3 7                          # diff tham số + delta metric
agentmemory run best --metric rmse --min             # best run (rmse thấp nhất)
```

- **Loại kiểm thử**: `UNIT` / `SIM` / `SITL` / `HITL` / `FIELD` (bắt buộc, có validate).
- **Param hash**: hai run cùng bộ tham số có cùng hash — so sánh được giữa các nhánh.
- **Long-term**: bảng `runs` không bị xóa khi rescan; lịch sử sống lâu hơn code.

### Parser UAV

- `*.params` (PX4/QGroundControl), `*.param`/`*.parm` (ArduPilot) — trích bộ tham số FC.
- ROS 2 param YAML (`ros__parameters`) và launch file (`*.launch.py`).
- Flight log: ULog (`.ulg`), rosbag2 (`.db3`/`.mcap` + `metadata.yaml`), `.tlog` — chỉ đọc metadata nhẹ, `pyulog` là optional.
- Scanner tự phân loại các file trên (`uav_param_file`, `ros_launch_file`, `flight_log`) và gắn tag domain robotics (PX4, ROS2, control, SLAM, swarm...) qua `robotics_taxonomy`.

### Context cho agent

Mỗi `run record` tái sinh:

- `RUN_LEDGER.md` — bảng run: branch | commit | test type | param hash | metric | verdict.
- Mục **Recent runs** trong `CONTEXT_COMPACT.md` / `AGENT_BRIEF.md` — agent phiên sau đọc ~500 token là biết run mới nhất và best run, không cần đọc lại repo.

## v2.0: Integrations

```bash
# Auto-sync wandb/ and mlruns/ on scan (configurable)
agentmemory scan -v

# Git hooks (auto update + lock verify on commit)
agentmemory hooks install

# Semantic search (optional)
agentmemory embed index
agentmemory embed search "reward shaping function"
```

## Key Output Files

| File | Purpose |
|---|---|
| `CONTEXT_COMPACT.md` | Primary agent handoff (~500 tokens) |
| `NEXT_AGENT_PROMPT.md` | Copy-paste prompt for new session |
| `PHASE_STATUS.md` | Current phase + rules |
| `EXPERIMENT_MATRIX.md` | Algo × env × seeds table |
| `DECISION_LOG.md` | What was tried (via `note`) |
| `RUN_LEDGER.md` | Experiment runs: branch, commit, test type, params, verdict |

## Config (`.agent_memory_hieutc/config.yaml`)

```yaml
version: "2.1.0"
context_mode: compact
context_max_files: 12
context_max_runs: 5
context_importance_min: 5.0
wandb_sync_enabled: true
mlflow_sync_enabled: true
embeddings_enabled: false
```

## Research Workflow Example

```bash
agentmemory init --name "VD-MAPPO Coverage"
agentmemory phase set baseline
agentmemory scan -v

# After training
agentmemory lock result outputs/baseline_mappo.json --label table1
agentmemory lock config configs/mappo.yaml --label baseline_cfg
agentmemory note "Baseline MAPPO 5 seeds — coverage 0.82±0.03" -o success
agentmemory phase done baseline

agentmemory context          # ~500 tokens for next agent
agentmemory hooks install    # auto-update on commit
```

## Requirements

- Python 3.10+
- Works offline (embeddings/wandb/mlflow optional)
- No cloud LLM required

## License

MIT — see [LICENSE](LICENSE).
