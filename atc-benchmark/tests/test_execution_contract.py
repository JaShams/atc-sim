import json

import pytest

from atc_benchmark.agents.noop_agent import NoOpAgent
from atc_benchmark.paths import scenarios_dir
from atc_benchmark.simulator.engine import SimulationStepper, load_world, run
from atc_benchmark.simulator.models import Aircraft
from atc_benchmark.simulator.scenario_validation import ScenarioValidationError


def test_observe_is_idempotent_and_agent_cannot_mutate_truth_or_trace(tmp_path):
    world = load_world(scenarios_dir() / "procedure_arrival_star_001.json")
    stepper = SimulationStepper(world)
    before = stepper.observe()
    assert not before["decision_points"]
    assert stepper.observe() == before
    assert "command_delay_seed" not in before["rules"]
    assert "events" not in before

    class Mutator:
        def act(self, obs):
            next(iter(obs["snapshot"]["aircraft"].values()))["waypoints"].clear()
            obs["rules"]["min_speed_kt"] = -1
            obs["trigger_context"].clear()
            obs["observation_id"] = "changed"
            return {"actions": [{"type": "no_op"}]}

    trace = tmp_path / "trial.jsonl"
    result = run(world, Mutator(), 5, trace, interval_ticks=2)
    records = [json.loads(row) for row in trace.read_text().splitlines()]
    assert records[0]["observation"] == before
    assert [r["time"] for r in records if r["observation"]] == [0, 10, 20]
    assert [r["tick_explanation"]["call_reason"]["type"] for r in records] == ["periodic", "none"] * 2 + ["periodic"]
    assert next(iter(world.aircraft.values())).waypoints
    assert result["evaluation"]["control"]["no_ops"] == 3
    assert records[-1]["terminal"]["state"] == world.snapshot()
    assert result["terminal"] == records[-1]["terminal"]


def test_observing_twice_does_not_count_conflict_or_event_twice():
    world = load_world(scenarios_dir() / "emergency_and_conflict_simultaneous_001.json")
    stepper = SimulationStepper(world)
    obs = stepper.observe()
    assert obs["trigger_context"]["triggered_event_count"] == 1
    assert stepper.observe() == obs
    stepper.finish_tick()
    assert stepper.loss_sep_count == 1


def test_submission_lifetime_and_pending_cancellation():
    world = load_world(scenarios_dir() / "crossing_conflict_001.json")
    world.rules.pilot_readback_delay_sec = {"min": 6, "max": 6}
    stepper = SimulationStepper(world)
    action = {"type": "assign_speed", "aircraft": "ARR1", "speed_kt": 210}
    queued, _ = stepper.submit_actions([action], observation=stepper.observe())
    queued[0]["action"]["speed_kt"] = 10
    action.clear()
    first = stepper.finish_tick()
    entry = first["submissions"][0]["enqueued"][0]
    assert entry["scheduled_execution_time_sec"] == 6
    assert entry["action"]["speed_kt"] == 210
    assert entry["observation_id"] == "obs-0"
    assert stepper.build_score()["evaluation"]["control"]["pending"] == 1
    assert not stepper.finish_tick()["executed_commands"]
    world.aircraft["ARR1"].status = "landed"
    last = stepper.finish_tick()
    assert last["cancelled_commands"] == [{**entry, "cancelled_at_sec": 10, "reason": "terminal_aircraft"}]
    assert stepper.build_score()["evaluation"]["control"]["cancelled"] == 1


def test_terminated_traffic_rejects_assignments_and_stops_route_progress():
    world = load_world(scenarios_dir() / "procedure_arrival_star_001.json")
    aircraft = next(iter(world.aircraft.values()))
    aircraft.status = "terminal_failure"
    stepper = SimulationStepper(world)
    before = world.snapshot()["aircraft"]
    _, invalid = stepper.submit_command({"type": "assign_speed", "aircraft": aircraft.callsign, "speed_kt": 215})
    assert invalid["reason"] == "terminal_aircraft"
    stepper.finish_tick()
    assert before == world.snapshot()["aircraft"]


def test_split_submission_cannot_double_book_a_runway():
    world = load_world(scenarios_dir() / "procedure_departure_sid_001.json")
    world.aircraft["NEW"] = Aircraft("NEW", "departure", 0, 0, 0, 0, 270, status="waiting_departure")
    world.airport.departure_queue.append("NEW")
    stepper = SimulationStepper(world)
    first, second = [stepper.submit_command({"type": "clear_for_takeoff", "aircraft": cs})
                     for cs in world.airport.departure_queue]
    assert first[0]["command_id"] == "cmd-0"
    assert second[1]["reason"] == "runway_occupied"
    assert second[1]["command_id"] == "cmd-1"
    assert len(stepper.finish_tick()["executed_commands"]) == 1


@pytest.mark.parametrize("seed,override,effective", [(None, None, 0), (42, None, 42), (42, 0, 0), (42, 99, 99)])
def test_seed_priority_and_repeatability(tmp_path, seed, override, effective):
    data = json.loads((scenarios_dir() / "crossing_conflict_001.json").read_text())
    if seed is not None:
        data["seed"] = seed
    data["rules"].update(command_delay_seed=override, pilot_readback_delay_sec={"min": 1, "max": 30})
    path = tmp_path / "case.json"
    path.write_text(json.dumps(data))

    class Agent:
        def act(self, obs):
            return {"actions": [{"type": "assign_heading", "aircraft": "ARR1", "heading": 45}]}

    def trial():
        world = load_world(path)
        assert world.command_delay_seed == effective
        trace = tmp_path / "trace.jsonl"
        score = run(world, Agent(), 20, trace, interval_ticks=1)
        return score, trace.read_bytes()

    assert trial() == trial()
    data["rules"]["command_delay_seed"] = True
    path.write_text(json.dumps(data))
    with pytest.raises(ScenarioValidationError):
        load_world(path)


def test_zero_budget_records_initial_state_and_bad_cadence_fails(tmp_path):
    world = load_world(scenarios_dir() / "crossing_conflict_001.json")
    with pytest.raises(ValueError, match="interval_ticks"):
        run(world, NoOpAgent(), 10, tmp_path / "trace", interval_ticks=0)
    result = run(world, NoOpAgent(), 0, tmp_path / "trace")
    assert result["terminal"]["state"] == world.snapshot()
    assert result["evaluation"]["mission"]["timeout"]
    assert result["evaluation"]["efficiency"]["throughput_ops_per_hour"] is None


@pytest.mark.parametrize("response", [{}, {"actions": [object()]}, {"actions": [{"heading": float("nan")}]}])
def test_unserializable_or_missing_response_is_counted(tmp_path, response):
    class Broken:
        def act(self, obs):
            return response

    world = load_world(scenarios_dir() / "crossing_conflict_001.json")
    score = run(world, Broken(), 1, tmp_path / "trace")
    assert score["evaluation"]["control"]["malformed_responses"] == 1
    json.dumps(score, allow_nan=False)
