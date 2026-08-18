"""Lightweight metadata extraction for UAV flight logs and rosbags.

No mandatory heavy dependencies: pyulog is used when installed
(optional import); otherwise only the file header/size/timestamps
are read so the artifact is still registered in memory.

Supported artifacts:
- PX4 ULog (`.ulg` / `.ulog`) — magic header check, pyulog if available
- ArduPilot dataflash (`.bin`) and telemetry (`.tlog`) — size/mtime only
- rosbag2 directory or files (`.db3`, `.mcap`, metadata.yaml)
"""

from __future__ import annotations

import struct
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ULOG_MAGIC = b"ULog\x01\x12\x35"

FLIGHT_LOG_EXTENSIONS = {
    ".ulg": "ulog",
    ".ulog": "ulog",
    ".bin": "ardupilot_dataflash",
    ".tlog": "telemetry_log",
    ".db3": "rosbag2",
    ".mcap": "rosbag2",
}


def is_flight_log(filepath: Path) -> bool:
    return filepath.suffix.lower() in FLIGHT_LOG_EXTENSIONS


def extract_log_metadata(filepath: Path) -> dict[str, Any]:
    """Extract lightweight metadata from a flight log / rosbag artifact.

    Always safe to call: returns at least path/size/modified even when
    the format is unrecognized or the file cannot be parsed deeply.
    """
    meta: dict[str, Any] = {
        "path": str(filepath).replace("\\", "/"),
        "log_type": "unknown",
        "size_bytes": 0,
        "modified_at": "",
        "extra": {},
    }
    try:
        stat = filepath.stat()
        meta["size_bytes"] = stat.st_size
        meta["modified_at"] = datetime.fromtimestamp(
            stat.st_mtime, tz=timezone.utc
        ).isoformat()
    except OSError:
        return meta

    if filepath.is_dir():
        return _extract_rosbag2_dir(filepath, meta)

    log_type = FLIGHT_LOG_EXTENSIONS.get(filepath.suffix.lower(), "unknown")
    meta["log_type"] = log_type

    if log_type == "ulog":
        meta["extra"] = _extract_ulog(filepath)
    elif log_type == "rosbag2" and filepath.suffix.lower() == ".mcap":
        meta["extra"] = {"container": "mcap"}
    return meta


def _extract_ulog(filepath: Path) -> dict[str, Any]:
    """Read ULog header; use pyulog for message/param counts if installed."""
    extra: dict[str, Any] = {}
    try:
        with open(filepath, "rb") as f:
            header = f.read(16)
    except OSError:
        return extra

    if not header.startswith(ULOG_MAGIC):
        extra["valid_ulog"] = False
        return extra
    extra["valid_ulog"] = True
    if len(header) >= 16:
        extra["ulog_version"] = header[7]
        # Logging start time in microseconds at offset 8
        (start_us,) = struct.unpack("<Q", header[8:16])
        extra["log_start_us"] = start_us

    try:
        from pyulog import ULog  # optional dependency
        ulog = ULog(str(filepath), parse_header_only=False)
        extra["message_count"] = sum(len(d.data.get("timestamp", []))
                                     for d in ulog.data_list)
        extra["dataset_names"] = sorted({d.name for d in ulog.data_list})[:20]
        extra["param_count"] = len(ulog.initial_parameters)
        if ulog.last_timestamp and ulog.start_timestamp:
            extra["duration_s"] = round(
                (ulog.last_timestamp - ulog.start_timestamp) / 1e6, 1
            )
    except ImportError:
        extra["pyulog_available"] = False
    except Exception:
        # Corrupt log: keep header-level metadata only
        pass
    return extra


def _extract_rosbag2_dir(dirpath: Path, meta: dict[str, Any]) -> dict[str, Any]:
    """Extract metadata from a rosbag2 directory (metadata.yaml + .db3/.mcap)."""
    meta["log_type"] = "rosbag2"
    extra: dict[str, Any] = {}

    bag_files = list(dirpath.glob("*.db3")) + list(dirpath.glob("*.mcap"))
    extra["bag_files"] = [f.name for f in bag_files]
    meta["size_bytes"] = sum(f.stat().st_size for f in bag_files if f.exists())

    metadata_yaml = dirpath / "metadata.yaml"
    if metadata_yaml.exists():
        try:
            import yaml
            data = yaml.safe_load(metadata_yaml.read_text(encoding="utf-8")) or {}
            info = data.get("rosbag2_bagfile_information", {})
            extra["message_count"] = info.get("message_count")
            duration = info.get("duration", {})
            if isinstance(duration, dict) and "nanoseconds" in duration:
                extra["duration_s"] = round(duration["nanoseconds"] / 1e9, 1)
            topics = info.get("topics_with_message_count", [])
            extra["topics"] = [
                t.get("topic_metadata", {}).get("name", "")
                for t in topics[:20]
            ]
        except Exception:
            pass

    meta["extra"] = extra
    return meta


def summarize_flight_log(meta: dict[str, Any]) -> str:
    """One-line summary for the scanner's file index."""
    log_type = meta.get("log_type", "unknown")
    size_mb = round(meta.get("size_bytes", 0) / (1024 * 1024), 2)
    parts = [f"Flight log [{log_type}] {size_mb} MB"]
    extra = meta.get("extra", {})
    if extra.get("duration_s") is not None:
        parts.append(f"{extra['duration_s']}s")
    if extra.get("message_count") is not None:
        parts.append(f"{extra['message_count']} msgs")
    return " | ".join(parts)
