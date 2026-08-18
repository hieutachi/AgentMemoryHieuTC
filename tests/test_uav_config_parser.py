"""Tests for UAV config parsers and flight log metadata extraction."""

import struct
import tempfile
from pathlib import Path

from agent_memory_hieutc.parsers.flight_log_parser import (
    ULOG_MAGIC,
    extract_log_metadata,
    is_flight_log,
    summarize_flight_log,
)
from agent_memory_hieutc.parsers.uav_config_parser import (
    parse_ardupilot_params,
    parse_px4_params,
    parse_ros2_launch,
    parse_ros2_params_yaml,
    parse_uav_config_file,
    summarize_uav_config,
)

PX4_QGC_CONTENT = """# Onboard parameters for Vehicle 1
#
# Vehicle-Id Component-Id Name Value Type
1\t1\tMC_PITCHRATE_P\t0.15\t9
1\t1\tMC_ROLLRATE_P\t0.15\t9
1\t1\tEKF2_AID_MASK\t1\t6
"""

ARDUPILOT_CONTENT = """# ArduCopter params
ATC_RAT_PIT_P,0.135
ATC_RAT_RLL_P,0.135
WPNAV_SPEED 500
"""

ROS2_YAML_CONTENT = """controller_node:
  ros__parameters:
    kp: 0.8
    ki: 0.1
    rates:
      max_pitch: 220.0
"""

ROS2_LAUNCH_CONTENT = """from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch_ros.actions import Node

def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument('use_sim_time', default_value='true'),
        DeclareLaunchArgument('world', default_value='empty.sdf'),
        Node(
            package='px4_offboard',
            executable='offboard_control',
            name='offboard',
        ),
    ])
"""


def test_parse_px4_params():
    result = parse_px4_params(PX4_QGC_CONTENT)
    assert result["format"] == "px4_params"
    assert result["param_count"] == 3
    assert result["params"]["MC_PITCHRATE_P"] == 0.15
    assert result["params"]["EKF2_AID_MASK"] == 1


def test_parse_ardupilot_params():
    result = parse_ardupilot_params(ARDUPILOT_CONTENT)
    assert result["format"] == "ardupilot_params"
    assert result["params"]["ATC_RAT_PIT_P"] == 0.135
    assert result["params"]["WPNAV_SPEED"] == 500


def test_parse_ros2_params_yaml():
    result = parse_ros2_params_yaml(ROS2_YAML_CONTENT)
    assert result["format"] == "ros2_params"
    assert result["nodes"] == ["controller_node"]
    assert result["params"]["controller_node.kp"] == 0.8
    assert result["params"]["controller_node.rates.max_pitch"] == 220.0


def test_parse_ros2_launch():
    result = parse_ros2_launch(ROS2_LAUNCH_CONTENT)
    assert result["format"] == "ros2_launch"
    assert result["params"]["use_sim_time"] == "true"
    assert result["params"]["world"] == "empty.sdf"
    assert result["nodes"][0]["package"] == "px4_offboard"
    assert result["nodes"][0]["executable"] == "offboard_control"


def test_parse_uav_config_file_dispatch():
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)

        px4 = root / "vehicle.params"
        px4.write_text(PX4_QGC_CONTENT, encoding="utf-8")
        assert parse_uav_config_file(px4)["format"] == "px4_params"

        ardu = root / "copter.param"
        ardu.write_text(ARDUPILOT_CONTENT, encoding="utf-8")
        assert parse_uav_config_file(ardu)["format"] == "ardupilot_params"

        ros_yaml = root / "controller.yaml"
        ros_yaml.write_text(ROS2_YAML_CONTENT, encoding="utf-8")
        assert parse_uav_config_file(ros_yaml)["format"] == "ros2_params"

        launch = root / "sim.launch.py"
        launch.write_text(ROS2_LAUNCH_CONTENT, encoding="utf-8")
        assert parse_uav_config_file(launch)["format"] == "ros2_launch"

        missing = root / "nope.params"
        assert parse_uav_config_file(missing)["format"] == "unknown"


def test_summarize_uav_config():
    result = parse_px4_params(PX4_QGC_CONTENT)
    summary = summarize_uav_config(result)
    assert "px4_params" in summary
    assert "3 params" in summary
    assert summarize_uav_config({"format": "unknown", "param_count": 0}) == ""


def test_extract_ulog_metadata():
    with tempfile.TemporaryDirectory() as tmpdir:
        ulg = Path(tmpdir) / "flight_001.ulg"
        # Minimal valid ULog header: magic (7B) + version (1B) + start_us (8B)
        header = ULOG_MAGIC + bytes([1]) + struct.pack("<Q", 123456789)
        ulg.write_bytes(header + b"\x00" * 64)

        assert is_flight_log(ulg) is True
        meta = extract_log_metadata(ulg)
        assert meta["log_type"] == "ulog"
        assert meta["size_bytes"] > 0
        assert meta["extra"]["valid_ulog"] is True
        assert meta["extra"]["log_start_us"] == 123456789

        summary = summarize_flight_log(meta)
        assert "ulog" in summary


def test_extract_rosbag2_dir_metadata():
    with tempfile.TemporaryDirectory() as tmpdir:
        bag_dir = Path(tmpdir) / "rosbag2_2026_01_01"
        bag_dir.mkdir()
        (bag_dir / "rosbag2_2026_01_01_0.db3").write_bytes(b"\x00" * 128)
        (bag_dir / "metadata.yaml").write_text(
            "rosbag2_bagfile_information:\n"
            "  message_count: 4200\n"
            "  duration:\n"
            "    nanoseconds: 95000000000\n"
            "  topics_with_message_count:\n"
            "    - topic_metadata:\n"
            "        name: /fmu/out/vehicle_odometry\n",
            encoding="utf-8",
        )

        meta = extract_log_metadata(bag_dir)
        assert meta["log_type"] == "rosbag2"
        assert meta["extra"]["message_count"] == 4200
        assert meta["extra"]["duration_s"] == 95.0
        assert "/fmu/out/vehicle_odometry" in meta["extra"]["topics"]


def test_extract_invalid_ulog():
    with tempfile.TemporaryDirectory() as tmpdir:
        fake = Path(tmpdir) / "bad.ulg"
        fake.write_bytes(b"not a ulog file")
        meta = extract_log_metadata(fake)
        assert meta["log_type"] == "ulog"
        assert meta["extra"]["valid_ulog"] is False
