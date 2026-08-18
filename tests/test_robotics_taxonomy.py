"""Tests for the Robotics/UAV taxonomy."""

import pytest

from agent_memory_hieutc.research.robotics_taxonomy import (
    classify_robotics_content,
    detect_robotics_domain,
    infer_test_type,
    is_robotics_text,
    normalize_test_type,
)


def test_detect_px4_control_text():
    text = (
        "Tuning PX4 rate_controller PID gains via MAVLink; "
        "attitude_controller setpoint tracking with EKF2 fusion."
    )
    matches = detect_robotics_domain(text)
    categories = {m.category for m in matches}
    assert "uav_platform" in categories
    assert "control" in categories
    top = matches[0]
    assert top.confidence > 0
    assert top.keywords_found


def test_detect_ros2_simulation_text():
    text = "Launch gazebo SITL with ros2 rosbag2 recording, qos best_effort topic."
    categories = {m.category for m in detect_robotics_domain(text)}
    assert "ros" in categories
    assert "simulation" in categories


def test_classify_robotics_content():
    text = "swarm formation_control with consensus over multi_uav network"
    result = classify_robotics_content(text)
    assert "swarm" in result["domains"]
    assert "formation_control" in result["concepts"]
    # Concepts are deduplicated and sorted
    assert result["concepts"] == sorted(set(result["concepts"]))


def test_non_robotics_text_not_matched():
    text = "We train a transformer with cross-entropy loss on ImageNet."
    assert detect_robotics_domain(text) == []
    assert is_robotics_text(text) is False


def test_is_robotics_text_threshold():
    assert is_robotics_text("px4 mavlink offboard control") is True
    assert is_robotics_text("just one keyword: px4", min_keywords=2) is False


def test_infer_test_type_highest_fidelity_wins():
    assert infer_test_type("ran SITL in gazebo simulation") == "SITL"
    assert infer_test_type("HITL bench then field test outdoors") == "FIELD"
    assert infer_test_type("gazebo simulation only") == "SIM"
    assert infer_test_type("pytest unit test for mixer") == "UNIT"
    assert infer_test_type("nothing relevant here") == ""


def test_normalize_test_type():
    assert normalize_test_type("sitl") == "SITL"
    assert normalize_test_type(" Field ") == "FIELD"
    with pytest.raises(ValueError):
        normalize_test_type("REAL_WORLD")
