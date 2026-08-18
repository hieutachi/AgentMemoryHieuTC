"""Parser for common UAV configuration/parameter file formats.

Supported formats (all text-based, no heavy dependencies):
- PX4 / QGroundControl `.params` export (tab-separated, 5 columns)
- ArduPilot param files (`NAME,VALUE` or `NAME VALUE` per line)
- ROS 2 YAML parameter files (`node -> ros__parameters -> ...`)
- ROS 2 Python launch files (best-effort regex extraction)

All parsers return a normalized dict ready for the run registry:
    {"format": str, "params": {name: value}, "param_count": int, ...}
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

# PX4 param names: uppercase with underscores/digits, e.g. MC_PITCHRATE_P
_PX4_NAME_RE = re.compile(r"^[A-Z][A-Z0-9_]{1,16}$")


def _to_number(value: str) -> Any:
    value = value.strip()
    try:
        if re.fullmatch(r"[+-]?\d+", value):
            return int(value)
        return float(value)
    except ValueError:
        return value


def parse_px4_params(content: str) -> dict[str, Any]:
    """Parse a PX4 / QGroundControl .params export.

    QGC format: `# comments` then lines of
    `vehicle_id<TAB>component_id<TAB>NAME<TAB>VALUE<TAB>TYPE`.
    Also accepts a bare 2-column `NAME VALUE` fallback.
    """
    params: dict[str, Any] = {}
    for line in content.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = re.split(r"[\t ]+", line)
        if len(parts) >= 4 and _PX4_NAME_RE.match(parts[2]):
            params[parts[2]] = _to_number(parts[3])
        elif len(parts) == 2 and _PX4_NAME_RE.match(parts[0]):
            params[parts[0]] = _to_number(parts[1])
    return {"format": "px4_params", "params": params, "param_count": len(params)}


def parse_ardupilot_params(content: str) -> dict[str, Any]:
    """Parse an ArduPilot param file: `NAME,VALUE` or `NAME VALUE` per line."""
    params: dict[str, Any] = {}
    for line in content.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("//"):
            continue
        if "," in line:
            name, _, value = line.partition(",")
        else:
            parts = re.split(r"[\t ]+", line, maxsplit=1)
            if len(parts) != 2:
                continue
            name, value = parts
        name = name.strip()
        if _PX4_NAME_RE.match(name):
            params[name] = _to_number(value)
    return {"format": "ardupilot_params", "params": params, "param_count": len(params)}


def parse_ros2_params_yaml(content: str) -> dict[str, Any]:
    """Parse a ROS 2 YAML parameter file.

    Flattens `node_name: ros__parameters: {...}` into
    `node_name.param.subparam` keys. Non-ROS YAML falls back to plain
    flattened keys.
    """
    try:
        import yaml
        data = yaml.safe_load(content)
    except Exception:
        return {"format": "ros2_params", "params": {}, "param_count": 0}
    if not isinstance(data, dict):
        return {"format": "ros2_params", "params": {}, "param_count": 0}

    params: dict[str, Any] = {}
    nodes: list[str] = []

    def flatten(d: dict, prefix: str) -> None:
        for k, v in d.items():
            key = f"{prefix}.{k}" if prefix else str(k)
            if isinstance(v, dict):
                flatten(v, key)
            else:
                params[key] = v

    found_ros = False
    for node_name, node_val in data.items():
        if isinstance(node_val, dict) and "ros__parameters" in node_val:
            found_ros = True
            nodes.append(str(node_name))
            inner = node_val["ros__parameters"]
            if isinstance(inner, dict):
                flatten(inner, str(node_name))
    if not found_ros:
        flatten(data, "")

    return {
        "format": "ros2_params",
        "params": params,
        "param_count": len(params),
        "nodes": nodes,
    }


def parse_ros2_launch(content: str) -> dict[str, Any]:
    """Best-effort extraction from a ROS 2 Python launch file.

    Extracts Node(package=..., executable=...) declarations and
    DeclareLaunchArgument names with default values.
    """
    nodes: list[dict[str, str]] = []
    for m in re.finditer(
        r"Node\s*\(([^)]*)\)", content, flags=re.DOTALL
    ):
        body = m.group(1)
        pkg = re.search(r"package\s*=\s*['\"]([^'\"]+)['\"]", body)
        exe = re.search(r"executable\s*=\s*['\"]([^'\"]+)['\"]", body)
        name = re.search(r"name\s*=\s*['\"]([^'\"]+)['\"]", body)
        if pkg or exe:
            nodes.append({
                "package": pkg.group(1) if pkg else "",
                "executable": exe.group(1) if exe else "",
                "name": name.group(1) if name else "",
            })

    params: dict[str, Any] = {}
    for m in re.finditer(
        r"DeclareLaunchArgument\s*\(\s*['\"]([^'\"]+)['\"]"
        r"(?:[^)]*default_value\s*=\s*['\"]([^'\"]*)['\"])?",
        content, flags=re.DOTALL,
    ):
        params[m.group(1)] = _to_number(m.group(2)) if m.group(2) else ""

    return {
        "format": "ros2_launch",
        "params": params,
        "param_count": len(params),
        "nodes": nodes,
    }


def parse_uav_config_file(filepath: Path) -> dict[str, Any]:
    """Dispatch to the right UAV config parser based on filename/content.

    Returns a normalized dict; `params` is ready for
    run_registry.compute_param_hash / record_run.
    """
    try:
        content = filepath.read_text(encoding="utf-8", errors="replace")
    except (OSError, PermissionError):
        return {"format": "unknown", "params": {}, "param_count": 0}

    name = filepath.name.lower()
    suffix = filepath.suffix.lower()

    if suffix == ".params" or "qgc" in content[:200].lower():
        return parse_px4_params(content)
    if suffix == ".param" or suffix == ".parm":
        return parse_ardupilot_params(content)
    if name.endswith(("launch.py", ".launch.py")):
        return parse_ros2_launch(content)
    if suffix in (".yaml", ".yml"):
        return parse_ros2_params_yaml(content)

    # Content-based fallback for extensionless / .txt param dumps
    if re.search(r"^[A-Z][A-Z0-9_]+[,\t ][+-]?[\d.]", content, flags=re.MULTILINE):
        result = parse_ardupilot_params(content)
        if result["param_count"]:
            return result
    return {"format": "unknown", "params": {}, "param_count": 0}


def summarize_uav_config(parsed: dict[str, Any]) -> str:
    """One-line summary for the scanner's file index."""
    fmt = parsed.get("format", "unknown")
    count = parsed.get("param_count", 0)
    if fmt == "unknown" or not count:
        return ""
    extra = ""
    nodes = parsed.get("nodes")
    if nodes:
        node_names = [n["executable"] or n["package"] if isinstance(n, dict) else str(n)
                      for n in nodes[:3]]
        node_names = [n for n in node_names if n]
        if node_names:
            extra = f"; nodes: {', '.join(node_names)}"
    return f"UAV config [{fmt}] {count} params{extra}"
