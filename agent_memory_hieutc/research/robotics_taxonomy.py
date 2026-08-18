"""Robotics/UAV research taxonomy for concept detection.

Parallel to ml_taxonomy.py: keyword sets that let the scanner and
semantic search tag UAV/robotics files correctly (PX4, ArduPilot,
MAVLink, ROS 2, control, state estimation, simulation, swarm...).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache

# Flight stacks, ground stations, protocols, hardware
UAV_PLATFORM_KEYWORDS: set[str] = {
    "px4", "ardupilot", "arducopter", "arduplane", "mavlink", "mavros",
    "mavsdk", "pymavlink", "qgroundcontrol", "mission_planner", "pixhawk",
    "cube_orange", "flight_controller", "autopilot", "firmware", "airframe",
    "quadrotor", "quadcopter", "hexacopter", "multirotor", "fixed_wing",
    "vtol", "gimbal", "esc", "telemetry", "rc_channel", "failsafe",
    "arming", "offboard", "uorb", "dshot",
}

# Control theory and flight control tuning
CONTROL_KEYWORDS: set[str] = {
    "pid", "pid_gains", "rate_controller", "attitude_controller",
    "position_controller", "velocity_controller", "mpc", "lqr", "lqg",
    "geometric_control", "sliding_mode", "backstepping", "feedforward",
    "setpoint", "thrust", "torque", "roll", "pitch", "yaw",
    "angular_rate", "hover", "trajectory_tracking", "tracking_error",
    "settling_time", "overshoot", "control_allocation", "mixer",
    "gain_tuning", "autotune",
}

# State estimation, perception, navigation
PERCEPTION_NAV_KEYWORDS: set[str] = {
    "ekf", "ekf2", "ukf", "kalman", "complementary_filter", "slam",
    "vio", "visual_odometry", "optical_flow", "gps", "gnss", "rtk",
    "imu", "magnetometer", "barometer", "lidar", "rangefinder",
    "depth_camera", "stereo_camera", "path_planning", "rrt", "a_star",
    "obstacle_avoidance", "waypoint", "geofence", "mission", "local_position",
    "global_position", "home_position", "dead_reckoning", "sensor_fusion",
    "apriltag", "aruco",
}

# ROS / ROS 2 middleware ecosystem
ROS_KEYWORDS: set[str] = {
    "ros", "ros2", "rclpy", "rclcpp", "rosbag", "rosbag2", "colcon",
    "ament", "launch_file", "ros_node", "publisher", "subscriber",
    "topic", "service", "action_server", "qos", "dds", "fastdds",
    "cyclonedds", "tf2", "urdf", "xacro", "rviz", "nav2", "moveit",
    "gazebo_ros", "ros__parameters", "composable_node",
}

# Simulation and test pipeline (SIM -> SITL -> HITL -> FIELD)
SIMULATION_KEYWORDS: set[str] = {
    "sitl", "hitl", "gazebo", "gz_sim", "ignition", "airsim", "isaac_sim",
    "isaac_gym", "jmavsim", "flightgear", "webots", "jsbsim", "mujoco",
    "simulation", "sim_time", "real_time_factor", "physics_engine",
    "wind_model", "sensor_noise", "domain_randomization", "flight_test",
    "field_test", "bench_test", "lockstep",
}

# Multi-UAV / swarm coordination
SWARM_KEYWORDS: set[str] = {
    "swarm", "formation", "formation_control", "consensus",
    "leader_follower", "flocking", "multi_uav", "multi_drone",
    "coverage_path", "task_allocation", "collision_avoidance",
    "inter_agent", "distributed_control", "communication_range",
    "network_topology", "relative_position",
}

# Flight logs and artifacts
FLIGHT_LOG_KEYWORDS: set[str] = {
    "ulog", "ulg", "dataflash", "bin_log", "flight_log", "log_analysis",
    "flight_review", "mcap", "bag_file", "black_box", "telemetry_log",
    "crash_dump", "vibration", "battery_voltage", "battery_current",
    "rc_loss", "ekf_innovation",
}

ALL_ROBOTICS_KEYWORDS: dict[str, set[str]] = {
    "uav_platform": UAV_PLATFORM_KEYWORDS,
    "control": CONTROL_KEYWORDS,
    "perception_nav": PERCEPTION_NAV_KEYWORDS,
    "ros": ROS_KEYWORDS,
    "simulation": SIMULATION_KEYWORDS,
    "swarm": SWARM_KEYWORDS,
    "flight_log": FLIGHT_LOG_KEYWORDS,
}

# Valid test types for the run registry, ordered by realism
TEST_TYPES: list[str] = ["UNIT", "SIM", "SITL", "HITL", "FIELD"]

_TEST_TYPE_HINTS: dict[str, set[str]] = {
    "FIELD": {"field_test", "field test", "outdoor flight", "real flight", "flight_test"},
    "HITL": {"hitl", "hardware-in-the-loop", "hardware in the loop"},
    "SITL": {"sitl", "software-in-the-loop", "software in the loop", "jmavsim"},
    "SIM": {"simulation", "gazebo", "airsim", "isaac_sim", "webots", "mujoco"},
    "UNIT": {"unit test", "unittest", "pytest"},
}


@lru_cache(maxsize=512)
def _kw_pattern(keyword: str) -> re.Pattern:
    """Word-boundary pattern; '_' also matches space/hyphen.

    Unlike plain substring search this avoids false positives such as
    'pid' inside 'rapid' or 'ros' inside 'cross'.
    """
    body = re.escape(keyword).replace("_", r"[_\s\-]")
    return re.compile(rf"\b{body}\b")


def _find_keywords(text_lower: str, keywords: set[str]) -> list[str]:
    return [kw for kw in keywords if _kw_pattern(kw).search(text_lower)]


@dataclass
class RoboticsMatch:
    category: str
    keywords_found: list[str] = field(default_factory=list)
    confidence: float = 0.0

    @property
    def is_uav(self) -> bool:
        return self.category in ("uav_platform", "control", "flight_log")

    @property
    def is_swarm(self) -> bool:
        return self.category == "swarm"


def detect_robotics_domain(text: str) -> list[RoboticsMatch]:
    """Detect which robotics/UAV domains a piece of text relates to."""
    text_lower = text.lower()
    matches: list[RoboticsMatch] = []

    for category, keywords in ALL_ROBOTICS_KEYWORDS.items():
        found = _find_keywords(text_lower, keywords)
        if found:
            score = min(len(found) / 5.0, 1.0)
            matches.append(RoboticsMatch(
                category=category,
                keywords_found=found[:10],
                confidence=round(score, 2),
            ))

    return sorted(matches, key=lambda m: m.confidence, reverse=True)


def classify_robotics_content(text: str) -> dict[str, list]:
    """Classify a file's content based on robotics taxonomy keywords."""
    text_lower = text.lower()
    result: dict[str, list] = {"domains": [], "concepts": []}

    for category, keywords in ALL_ROBOTICS_KEYWORDS.items():
        found = _find_keywords(text_lower, keywords)
        if found:
            result["domains"].append(category)
            result["concepts"].extend(found)

    result["concepts"] = sorted(set(result["concepts"]))
    return result


def is_robotics_text(text: str, min_keywords: int = 2) -> bool:
    """Return True if the text mentions enough robotics/UAV concepts."""
    text_lower = text.lower()
    count = 0
    for keywords in ALL_ROBOTICS_KEYWORDS.values():
        for kw in keywords:
            if _kw_pattern(kw).search(text_lower):
                count += 1
                if count >= min_keywords:
                    return True
    return False


def infer_test_type(text: str) -> str:
    """Infer the most realistic test type mentioned in text.

    Checks FIELD > HITL > SITL > SIM > UNIT so the highest-fidelity
    stage mentioned wins. Returns '' when nothing matches.
    """
    text_lower = text.lower()
    for test_type in ("FIELD", "HITL", "SITL", "SIM", "UNIT"):
        for hint in _TEST_TYPE_HINTS[test_type]:
            if hint in text_lower:
                return test_type
    return ""


def normalize_test_type(value: str) -> str:
    """Validate/normalize a test type string. Raises ValueError if invalid."""
    v = (value or "").strip().upper()
    if v not in TEST_TYPES:
        raise ValueError(
            f"Invalid test_type '{value}'. Expected one of: {', '.join(TEST_TYPES)}"
        )
    return v
