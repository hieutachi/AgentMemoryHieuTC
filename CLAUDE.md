# AgentMemoryHieuTC

Local-first research memory agent for AI/ML/RL/MARL and Robotics/UAV codebases. Python 3.10+, MIT. No cloud LLM required at runtime.

Repo: https://github.com/hieutachi/AgentMemoryHieuTC

## Layout

- `agent_memory_hieutc/` — package (CLI, scanner, memory, parsers, research, graph, reports)
- `agent_memory_hieutc/cli.py` — Typer app; v2 commands registered from `cli_v2.py`
- `agent_memory_hieutc/memory/` — SQLite store, LOCK registry, run registry, context pack
- `agent_memory_hieutc/parsers/` — Python, markdown, config, UAV params, flight logs
- `agent_memory_hieutc/research/` — phase tracker, decision log, taxonomies, experiment/paper mappers
- `tests/` — pytest
- `docs/ROBOTICS_UAV_ANALYSIS.md` — UAV/robotics design notes
- Runtime index lives in `.agent_memory_hieutc/` (gitignored; do not commit)

Entry point: `agentmemory` → `agent_memory_hieutc.cli:app`. Version: `pyproject.toml` + `agent_memory_hieutc/__init__.py` (`2.1.0`).

## Commands

```bash
pip install -e ".[embeddings]"   # optional extras
pytest
python -m pytest tests/ -q
agentmemory --help
```

Do not add cloud LLM calls, telemetry, or network requirements to the core path.

## Conventions

- Python 3.10+, type hints, keep modules focused.
- Typer + Rich for CLI; persist research state in SQLite under `.agent_memory_hieutc/`.
- Compact context is a product constraint (~500 tokens): do not bloat `CONTEXT_COMPACT.md` / `AGENT_BRIEF.md` generators.
- UAV test types are `UNIT` / `SIM` / `SITL` / `HITL` / `FIELD` (validated).
- LOCK + run registry survive rescans; do not wipe `runs` / locks on `scan`.
- Never commit secrets, `.env`, API keys, or `.agent_memory_hieutc/`.

## Out of scope

This is not the ebook-robotics seminar site. Do not copy lecture/ebook content into this repo.
