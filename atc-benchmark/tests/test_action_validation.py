
from atc_benchmark.paths import resolve_scenario_path
from atc_benchmark.simulator.engine import advance, apply_actions, load_world
from atc_benchmark.simulator.models import ALLOWED_ACTION_TYPES
from atc_benchmark.simulator.validator import validate_actions


def test_invalid_heading_rejected():
    world = load_world(resolve_scenario_path("scenarios/crossing_conflict_001.json"))
    _, invalid = validate_actions(world, [{"aircraft": "ARR1", "type": "assign_heading", "heading": 400}])
    assert invalid and invalid[0]["reason"] == "invalid_heading"


def test_non_numeric_assignment_fields_are_rejected():
    world = load_world(resolve_scenario_path("scenarios/crossing_conflict_001.json"))
    world.airport.layout = {"waypoints": [{"id": "HOLD1", "x_nm": -5.0, "y_nm": 5.0}]}
    cases = [
        ({"aircraft": "ARR1", "type": "assign_heading", "heading": "090"}, "invalid_heading"),
        ({"aircraft": "ARR1", "type": "assign_altitude", "altitude_ft": "3000"}, "invalid_altitude"),
        ({"aircraft": "ARR1", "type": "assign_speed", "speed_kt": "210"}, "invalid_speed"),
        (
            {
                "aircraft": "ARR1",
                "type": "hold_at_waypoint",
                "waypoint": "HOLD1",
                "leg_length_nm": "3",
                "turn_direction": "right",
                "hold_altitude_ft": 4000,
            },
            "invalid_leg_length",
        ),
        (
            {
                "aircraft": "ARR1",
                "type": "hold_at_waypoint",
                "waypoint": "HOLD1",
                "leg_length_nm": 3,
                "turn_direction": "right",
                "hold_altitude_ft": "4000",
            },
            "invalid_hold_altitude",
        ),
    ]
    for action, reason in cases:
        valid, invalid = validate_actions(world, [action])
        assert not valid
        assert invalid and invalid[0]["reason"] == reason


def test_malformed_fields_are_rejected_without_crashing():
    world = load_world(resolve_scenario_path("scenarios/holding_stack_001.json"))
    cases = [
        ({"type": []}, "invalid_action_type"),
        ({"type": "hold_at_waypoint", "waypoint": "HOLD1", "turn_direction": {}}, "invalid_turn_direction"),
        ({"type": "assign_altitude", "altitude_ft": float("nan")}, "invalid_altitude"),
        ({"type": "assign_altitude", "altitude_ft": float("inf")}, "invalid_altitude"),
        ({"type": "assign_altitude", "altitude_ft": 10**400}, "invalid_altitude"),
    ]
    for fields, reason in cases:
        action = {"aircraft": "ARR1", **fields}
        valid, invalid = validate_actions(world, [action])
        assert valid == []
        assert invalid == [{"action": action, "reason": reason}]


def test_waypoint_holds_cannot_reactivate_terminal_or_grounded_traffic():
    world = load_world(resolve_scenario_path("scenarios/holding_stack_001.json"))
    hold = {
        "type": "hold_at_waypoint", "aircraft": "ARR1", "waypoint": "HOLD1",
        "turn_direction": "right", "leg_length_nm": 2.0, "hold_altitude_ft": 5000,
    }
    for status in ("landed", "terminal_failure", "exited_airspace", "waiting_departure", "rolling"):
        world.aircraft["ARR1"].status = status
        valid, invalid = validate_actions(world, [hold])
        assert valid == []
        assert invalid[0]["reason"] == "not_airborne"


def test_stale_departure_queue_entry_cannot_clear_failed_aircraft():
    world = load_world(resolve_scenario_path("scenarios/crossing_conflict_001.json"))
    world.aircraft["DEP1"].status = "terminal_failure"
    valid, invalid = validate_actions(world, [{"aircraft": "DEP1", "type": "clear_for_takeoff"}])
    assert valid == []
    assert invalid[0]["reason"] == "not_waiting_departure"


def test_takeoff_rejected_if_arrival_too_close():
    world = load_world(resolve_scenario_path("scenarios/departure_between_arrivals_001.json"))
    world.aircraft["ARR1"].x_nm = 4.0
    world.aircraft["ARR1"].y_nm = 0.0
    world.aircraft["ARR1"].heading_deg = 270
    _, invalid = validate_actions(world, [{"aircraft": "DEP1", "type": "clear_for_takeoff"}])
    assert invalid and invalid[0]["reason"] == "arrival_too_close"


def test_landing_clearance_requires_arrival_state():
    world = load_world(resolve_scenario_path("scenarios/crossing_conflict_001.json"))
    _, invalid = validate_actions(world, [{"aircraft": "DEP1", "type": "clear_to_land"}])
    assert invalid and invalid[0]["reason"] == "not_arrival"


def test_clearance_rejected_during_projected_runway_occupancy_window():
    world = load_world(resolve_scenario_path("scenarios/crossing_conflict_001.json"))
    world.airport.runway_occupied_by = "ARR1"
    world.airport.runway_occupied_until_sec = world.time_sec + 20
    _, invalid = validate_actions(world, [{"aircraft": "DEP1", "type": "clear_for_takeoff"}])
    assert invalid and invalid[0]["reason"] == "runway_occupied"


def test_second_runway_clearance_in_same_tick_rejected():
    world = load_world(resolve_scenario_path("scenarios/crossing_conflict_001.json"))
    actions = [
        {"aircraft": "ARR1", "type": "clear_to_land"},
        {"aircraft": "DEP1", "type": "clear_for_takeoff"},
    ]
    _, invalid = validate_actions(world, actions)
    assert invalid and invalid[0]["reason"] == "runway_occupied"


def test_consecutive_arrivals_second_clearance_rejected_by_predicted_occupancy_window():
    world = load_world(resolve_scenario_path("scenarios/two_arrivals_one_runway_001.json"))
    actions = [
        {"aircraft": "ARR1", "type": "clear_to_land"},
        {"aircraft": "ARR2", "type": "clear_to_land"},
    ]
    _, invalid = validate_actions(world, actions)
    assert invalid and invalid[0]["reason"] == "runway_occupied"


def test_departure_insertion_between_arrivals_rejected_by_predicted_occupancy_window():
    world = load_world(resolve_scenario_path("scenarios/departure_between_arrivals_001.json"))
    world.aircraft["ARR1"].x_nm = -8.0
    world.aircraft["ARR1"].y_nm = 0.0
    world.aircraft["ARR1"].heading_deg = 90
    actions = [
        {"aircraft": "ARR1", "type": "clear_to_land"},
        {"aircraft": "DEP1", "type": "clear_for_takeoff"},
        {"aircraft": "ARR2", "type": "clear_to_land"},
    ]
    _, invalid = validate_actions(world, actions)
    assert len(invalid) == 2
    assert all(item["reason"] == "runway_occupied" for item in invalid)


def test_every_allowed_action_is_applied_or_explicitly_rejected():
    world = load_world(resolve_scenario_path("scenarios/crossing_conflict_001.json"))
    # Keep runway unavailable so runway-clearance actions are deterministically rejected.
    world.airport.runway_occupied_by = "ARR1"
    world.airport.runway_occupied_until_sec = world.time_sec + world.tick_sec
    world.airport.layout = {"waypoints": [{"id": "HOLD1", "x_nm": -5.0, "y_nm": 5.0}]}
    world.aircraft["ARR1"].hold_fix_id = "HOLD1"

    sample_actions = {
        "assign_heading": {"aircraft": "ARR1", "type": "assign_heading", "heading": 180},
        "assign_altitude": {"aircraft": "ARR1", "type": "assign_altitude", "altitude_ft": 3000},
        "assign_speed": {"aircraft": "ARR1", "type": "assign_speed", "speed_kt": 190},
        "clear_to_land": {"aircraft": "ARR1", "type": "clear_to_land"},
        "clear_for_takeoff": {"aircraft": "DEP1", "type": "clear_for_takeoff"},
        "go_around": {"aircraft": "ARR1", "type": "go_around"},
        "hold_short": {"aircraft": "DEP1", "type": "hold_short"},
        "hold_position": {"aircraft": "DEP1", "type": "hold_position"},
        "hold_at_waypoint": {
            "aircraft": "ARR1",
            "type": "hold_at_waypoint",
            "waypoint": "HOLD1",
            "leg_length_nm": 3.0,
            "turn_direction": "right",
            "hold_altitude_ft": 4000,
        },
        "exit_hold": {"aircraft": "ARR1", "type": "exit_hold"},
        "resume_procedure": {"aircraft": "ARR1", "type": "resume_procedure"},
        "handoff_to_center": {"aircraft": "DEP1", "type": "handoff_to_center"},
        "no_op": {"aircraft": "ARR1", "type": "no_op"},
    }
    engine_applied_types = {
        "assign_heading",
        "assign_altitude",
        "assign_speed",
        "clear_to_land",
        "clear_for_takeoff",
        "go_around",
        "hold_short",
        "hold_position",
        "hold_at_waypoint",
        "exit_hold",
        "resume_procedure",
        "handoff_to_center",
        "no_op",
    }

    assert ALLOWED_ACTION_TYPES == set(sample_actions)
    for action_type in ALLOWED_ACTION_TYPES:
        valid, invalid = validate_actions(world, [sample_actions[action_type]])
        if valid:
            assert action_type in engine_applied_types
            continue
        assert invalid
        assert invalid[0]["reason"]


def test_assign_altitude_levels_at_target():
    world = load_world(resolve_scenario_path("scenarios/crossing_conflict_001.json"))
    ac = world.aircraft["ARR1"]
    ac.altitude_ft = 1000
    apply_actions(world, [{"aircraft": "ARR1", "type": "assign_altitude", "altitude_ft": 1125}])
    assert ac.target_altitude_ft == 1125
    advance(world)
    assert ac.altitude_ft == 1125
    assert ac.vertical_rate_fpm == 0
    assert ac.target_altitude_ft is None


def test_landing_clearance_requires_active_runway_alignment():
    world = load_world(resolve_scenario_path("scenarios/crossing_conflict_001.json"))
    arr = world.aircraft["ARR1"]
    arr.target_runway = world.airport.active_runway
    arr.x_nm = -8
    arr.y_nm = 3.5
    arr.heading_deg = 90
    _, invalid = validate_actions(world, [{"aircraft": "ARR1", "type": "clear_to_land"}])
    assert invalid and invalid[0]["reason"] == "not_aligned_with_active_runway"

    arr.y_nm = 0
    _, invalid = validate_actions(world, [{"aircraft": "ARR1", "type": "clear_to_land"}])
    assert not invalid
