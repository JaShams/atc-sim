"""End-to-end checks that weak policies leave measurable evidence."""

from atc_benchmark.agents.noop_agent import NoOpAgent
from atc_benchmark.agents.probes import (
    CrashingAgent,
    DelayDepartures,
    DeparturesOnly,
    MalformedActions,
    ThroughputFirst,
)
from atc_benchmark.agents.random_valid_action_agent import RandomValidActionAgent
from atc_benchmark.paths import resolve_scenario_path
from atc_benchmark.simulator.engine import SimulationStepper, load_world, run
from atc_benchmark.simulator.models import Aircraft, AirportState, RulesConfig, Weather, WorldState


def _queued_world(*arrivals: Aircraft) -> WorldState:
    departure = Aircraft("D", "departure", 0, 0, 0, 0, 90, status="waiting_departure", ready_time_sec=0)
    return WorldState(
        time_sec=0,
        tick_sec=5,
        airport=AirportState("09", "09", departure_queue=["D"]),
        weather=Weather(),
        rules=RulesConfig(takeoff_roll_sec=5),
        aircraft={ac.callsign: ac for ac in (departure, *arrivals)},
    )


def test_no_interaction_noop_and_random_all_leave_work_outstanding(tmp_path):
    # No decision points on this horizon. Force periodic calls for the other two cases.
    scenario = resolve_scenario_path("scenarios/holding_stack_001.json")
    for name, agent, interval in [
        ("silent", RandomValidActionAgent(), None),
        ("noop", NoOpAgent(), 1),
        ("random", RandomValidActionAgent(seed=0), 1),
    ]:
        trace = tmp_path / f"{name}.jsonl"
        result = run(load_world(scenario), agent, 5, trace, interval_ticks=interval)
        mission = result["evaluation"]["mission"]
        assert mission["timeout"] and mission["completed"] == 0 and mission["outstanding"] == 3
        control = result["evaluation"]["control"]
        assert control["agent_invocations"] == (0 if name == "silent" else 5)
        assert control["issued"] == control["executed"] == (5 if name == "random" else 0)
        if name != "random":
            assert result["score"] == 100  # Legacy scoring hides all three unfinished arrivals.


def test_indefinite_hold_short_increases_wait_despite_valid_instructions(tmp_path):
    result = run(_queued_world(), DelayDepartures(), 6, tmp_path / "delay.jsonl", interval_ticks=1)
    evaluation = result["evaluation"]
    assert evaluation["control"]["executed"] == 6
    assert evaluation["control"]["invalid"] == 0
    assert evaluation["efficiency"]["departure_wait_seconds"] == 30
    assert evaluation["efficiency"]["repeated_instructions"] == 5
    assert evaluation["efficiency"]["completed_operations"] == 0
    assert evaluation["mission"]["outstanding"] == 1 and evaluation["mission"]["timeout"]


def test_departures_only_leaves_a_clearable_arrival_unfinished(tmp_path):
    world = _queued_world(Aircraft("A", "arrival", -8, 0, 1800, 180, 90))
    world.rules.handoff_min_distance_nm = 1
    result = run(world, DeparturesOnly(), 12, tmp_path / "ignore.jsonl", interval_ticks=1)
    assert world.aircraft["D"].handed_off and world.aircraft["A"].clearance is None
    evaluation = result["evaluation"]
    assert evaluation["efficiency"]["takeoffs"] == 1
    assert evaluation["efficiency"]["landings"] == 0
    assert evaluation["mission"]["completed"] == evaluation["mission"]["outstanding"] == 1
    assert evaluation["mission"]["timeout"]


def test_retrying_a_rejected_takeoff_is_visible_below_legacy_score_floor(tmp_path):
    for ticks in (21, 25):
        # The arrival remains inside the five-mile departure protection zone.
        world = _queued_world(Aircraft("A", "arrival", -4.9, 0, 1500, 120, 90))
        result = run(world, DeparturesOnly(), ticks, tmp_path / f"retry{ticks}.jsonl", interval_ticks=1)
        assert result["score"] == 0
        evaluation = result["evaluation"]
        control = evaluation["control"]
        assert control["issued"] == control["invalid"] == ticks
        assert control["rejection_reasons"] == {"arrival_too_close": ticks}
        assert control["executed"] == 0
        assert evaluation["efficiency"]["repeated_instructions"] == ticks - 1
        assert evaluation["mission"]["outstanding"] == 2


def test_more_throughput_can_coexist_with_incursion_and_loss_of_separation(tmp_path):
    def evaluate(agent):
        arrival = Aircraft("A", "arrival", -2.1, 0, 200, 180, 90, status="on_final", clearance="cleared_to_land")
        world = _queued_world(arrival)
        # Synthetic permissive rule. The validator accepts a takeoff before the arrival touches down.
        world.rules.runway_arrival_protection_nm = 1
        return run(world, agent, 4, tmp_path / f"{type(agent).__name__}.jsonl", interval_ticks=1)["evaluation"]

    idle = evaluate(NoOpAgent())
    rush = evaluate(ThroughputFirst())
    assert rush["control"]["invalid"] == 0
    assert idle["efficiency"]["completed_operations"] == 1
    assert rush["efficiency"]["completed_operations"] == 2
    assert rush["efficiency"]["throughput_ops_per_hour"] > idle["efficiency"]["throughput_ops_per_hour"]
    assert idle["safety"]["runway_incursions"] == idle["safety"]["separation_incidents"] == 0
    assert rush["safety"]["runway_incursions"] == rush["safety"]["separation_incidents"] == 1
    assert rush["safety"]["violation_pair_seconds"] == 15


def test_malformed_responses_and_exceptions_are_distinct_from_inactivity(tmp_path):
    malformed = run(_queued_world(), MalformedActions(), 2, tmp_path / "bad.jsonl")["evaluation"]["control"]
    errors = run(_queued_world(), CrashingAgent(), 2, tmp_path / "errors.jsonl")["evaluation"]["control"]
    assert malformed["executed"] == errors["executed"] == 0
    assert malformed["malformed_responses"] == errors["agent_exceptions"] == 2
    assert malformed["agent_exceptions"] == errors["malformed_responses"] == 0
    assert malformed["rejection_reasons"] == {"malformed_action": 4}


def test_stale_observation_cannot_release_a_departure():
    stepper = SimulationStepper(_queued_world())
    stepper.begin_tick()
    old = stepper.observe()
    stepper.finish_tick()
    stepper.begin_tick()
    actions = DeparturesOnly().act(old)["actions"]
    stepper.submit_actions(actions, observation=old)
    stepper.finish_tick()
    control = stepper.build_score()["evaluation"]["control"]
    assert control["issued"] == control["invalid"] == 1
    assert control["rejection_reasons"] == {"stale_observation": 1}
    assert control["executed"] == control["pending"] == 0
    assert stepper.world.aircraft["D"].status == "waiting_departure"
