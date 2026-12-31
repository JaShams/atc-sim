"""Exercise measured outcomes independently of the legacy reward function."""

import pytest

from atc_benchmark.agents.noop_agent import NoOpAgent
from atc_benchmark.evaluation import Evaluator
from atc_benchmark.simulator.engine import SimulationStepper, run
from atc_benchmark.simulator.models import Aircraft, AirportState, RulesConfig, Weather, WorldState


def arrival(cs, x=0, **kwargs):
    return Aircraft(cs, "arrival", x, 0, 200, 0, 90, **kwargs)


def departure(cs, status, x=0, **kwargs):
    return Aircraft(cs, "departure", x, 0, 0, 0, 90, status=status, **kwargs)


def world_with(*aircraft, tick=5):
    return WorldState(
        0, tick, AirportState("09", "09"), Weather(), RulesConfig(), {a.callsign: a for a in aircraft}
    )


@pytest.mark.parametrize("tick", [2, 5, 10])
def test_incidents_and_exposure_do_not_grow_with_sampling_rate(tick, tmp_path):
    world = world_with(arrival("A"), arrival("B", 1), arrival("C", 2), tick=tick)
    result = run(world, NoOpAgent(), 20 // tick, tmp_path / "trace.jsonl")
    assert result["safety"]["loss_of_separation"] == 3 * (20 // tick)
    assert result["evaluation"]["version"] == 1
    safety = result["evaluation"]["safety"]
    assert safety["separation_incidents"] == 3
    assert safety["violation_pair_seconds"] == 60
    assert safety["violation_seconds"] == 20
    assert safety["min_horizontal_nm"] == 1
    assert safety["min_vertical_ft"] == 0
    assert safety["max_horizontal_deficit_nm"] == 2
    assert safety["max_vertical_deficit_ft"] == 1000


def test_reentry_at_final_boundary_counts_without_an_extra_interval():
    b = arrival("B")
    world = world_with(arrival("A", -2), b)
    world.rules.restricted_zones = [
        {"id": "Z", "vertices": [{"x_nm": x, "y_nm": y} for x, y in [(-1, -1), (1, -1), (1, 1), (-1, 1)]]}
    ]
    evaluator = Evaluator(world)
    for x in [4, 0]:
        evaluator.sample(world, [])
        b.x_nm = x
        world.time_sec += 5
        evaluator.advance(world, [])
    safety = evaluator.result(world, "timeout", 0)["safety"]
    assert safety["restricted_zone_violations"] == 2
    assert safety["separation_incidents"] == 2
    assert safety["violation_pair_seconds"] == 5


def test_unavailable_values_and_safe_minimum():
    world = world_with(arrival("A"))
    evaluator = Evaluator(world)
    initial = evaluator.result(world, "running", 0)
    assert initial["safety"]["min_horizontal_nm"] is None
    assert initial["efficiency"]["throughput_ops_per_hour"] is None
    world.aircraft["B"] = arrival("B", 50)
    evaluator.sample(world, [])
    world.time_sec += 5
    evaluator.advance(world, [])
    snapshot = evaluator.result(world, "abandoned", 0)
    mission = snapshot["mission"]
    assert mission["eligible_at_start"] == 1
    assert mission["introduced"] == mission["eligible_introduced"] == 1
    assert mission["outstanding"] == 2
    assert not mission["timeout"]
    assert snapshot["safety"]["min_horizontal_nm"] == 50
    assert snapshot["safety"]["max_horizontal_deficit_nm"] is None
    assert snapshot["efficiency"]["throughput_ops_per_hour"] == 0
    assert initial["mission"]["outstanding"] == 1


def test_legacy_floor_hides_longer_violations(tmp_path):
    def episode(ticks):
        return run(world_with(arrival("A"), arrival("B")), NoOpAgent(), ticks, tmp_path / "trace.jsonl")

    short, long = episode(10), episode(20)
    assert short["score"] == long["score"] == 0
    assert short["evaluation"]["safety"]["violation_seconds"] == 50
    assert long["evaluation"]["safety"]["violation_seconds"] == 100


def test_passive_departures_do_not_count_as_mission_success_or_runway_throughput(tmp_path):
    world = world_with(
        departure("ROLL", "rolling"),
        departure("FLY", "airborne_departure", x=31),
        departure("GONE", "exited_airspace"),
        departure("TRANSFERRED", "airborne_departure", handed_off=True),
    )
    raw = run(world, NoOpAgent(), 1, tmp_path / "trace.jsonl")["evaluation"]
    assert raw["mission"]["eligible_at_start"] == 2
    assert raw["mission"]["missed_handoffs"] == raw["mission"]["failed"] == 1
    assert raw["mission"]["outstanding"] == 1
    assert raw["mission"]["completed"] == 0
    assert raw["mission"]["timeout"]
    assert raw["efficiency"]["completed_operations"] == 0
    assert raw["efficiency"]["passive_takeoffs"] == 1


def test_takeoff_delay_handoff_and_wait_are_distinct():
    world = world_with(departure("D", "waiting_departure", ideal_takeoff_time_sec=2))
    world.airport.departure_queue = ["D"]
    world.rules.handoff_min_distance_nm = 0
    stepper = SimulationStepper(world)
    stepper.finish_tick()
    stepper.begin_tick()
    stepper.submit_command({"type": "clear_for_takeoff", "aircraft": "D"})
    stepper.finish_tick()
    mid = stepper.build_score()["evaluation"]
    assert mid["mission"]["outstanding"] == 1
    assert mid["efficiency"]["takeoffs"] == 1
    assert mid["efficiency"]["departure_delay_seconds"] == 8
    assert mid["efficiency"]["departure_delay_samples"] == 1
    assert mid["efficiency"]["departure_wait_seconds"] == 5
    stepper.begin_tick()
    stepper.submit_command({"type": "handoff_to_center", "aircraft": "D"})
    stepper.finish_tick()
    end = stepper.build_score()["evaluation"]
    assert end["mission"]["completed"] == end["mission"]["handoffs"] == 1
    assert end["efficiency"]["completed_operations"] == 1
    assert end["efficiency"]["throughput_ops_per_hour"] == 240


def test_arrival_delays_need_completed_operations_and_explicit_references(tmp_path):
    world = world_with(
        arrival("PRE", clearance="cleared_to_land", ideal_landing_time_sec=50, emergency=True),
        arrival("OPEN", 20, ideal_landing_time_sec=0),
    )
    result = run(world, NoOpAgent(), 1, tmp_path / "trace.jsonl")["evaluation"]
    assert result["safety"]["emergencies"]["PRE"]["outcome"] == "landed"
    assert result["efficiency"]["landings_without_clearance_command"] == 1
    assert result["efficiency"]["arrival_delay_seconds"] == 0
    assert result["efficiency"]["arrival_delay_samples"] == 1
    world = world_with(arrival("PRE", clearance="cleared_to_land"))
    result = run(world, NoOpAgent(), 1, tmp_path / "trace.jsonl")["evaluation"]
    assert result["efficiency"]["arrival_delay_seconds"] is None
    assert result["efficiency"]["arrival_delay_samples"] == 0


def test_emergency_failure_is_a_failed_objective(tmp_path):
    world = world_with(arrival("A"))
    world.events = [{"type": "low_fuel_emergency", "time_sec": 0, "aircraft": "A", "remaining_endurance_sec": 5}]
    result = run(world, NoOpAgent(), 10, tmp_path / "trace.jsonl")["evaluation"]
    assert result["safety"]["emergencies"]["A"] == {"subtype": "low_fuel", "outcome": "terminal_failure"}
    assert result["mission"]["failed"] == 1
    assert not result["mission"]["timeout"]


def test_command_outcomes_reconcile_separately_from_response_errors():
    world = world_with(arrival("A"))
    evaluator = Evaluator(world)
    bad = {"type": "assign_speed", "aircraft": "A", "speed_kt": 1}
    noop = {"type": "no_op"}
    malformed = [{"reason": "malformed_action"}] * 2
    evaluator.submit([bad, bad], malformed + [{"reason": "invalid_speed"}] * 2, malformed)
    exception = [{"reason": "agent_exception"}]
    evaluator.submit([], exception, exception)
    evaluator.submit([noop], [], [])
    evaluator.sample(world, [noop])
    for heading in (45, 90):
        evaluator.submit([{"type": "assign_heading", "aircraft": "A", "heading": heading}], [], [])
    evaluator.cancel(1)
    snapshot = evaluator.result(world, "timeout", 1)
    control = snapshot["control"]
    assert snapshot["efficiency"]["repeated_instructions"] == 1
    assert control["issued"] == 5
    assert control["executed"] == control["no_ops"] == 1
    assert control["pending"] == control["cancelled"] == 1
    assert control["invalid"] == 2
    assert control["agent_exceptions"] == control["malformed_responses"] == 1
    assert control["rejection_reasons"] == {"agent_exception": 1, "malformed_action": 2, "invalid_speed": 2}
