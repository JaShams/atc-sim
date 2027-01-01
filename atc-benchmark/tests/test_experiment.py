import json
from pathlib import Path

import pytest

from atc_benchmark.agents.llm_agent import LLMAgent
from atc_benchmark.agents.noop_agent import NoOpAgent
from atc_benchmark.environment import standard
from atc_benchmark.paths import scenarios_dir
from atc_benchmark.runner import experiment
from atc_benchmark.runtime import run_episode
from atc_benchmark.simulator.engine import SimulationStepper, load_world

CONFIG = Path(__file__).resolve().parents[1] / "experiments/001.json"


def read(path):
    return json.loads(path.read_text())


def records(directory):
    return [json.loads(line) for line in (directory / "trace.jsonl").read_text().splitlines()]


def test_cadence_is_independent_of_alerts_and_physics():
    def simulate(interval):
        stepper = SimulationStepper(load_world(scenarios_dir() / "procedure_arrival_star_001.json"))
        if interval:
            run_episode(stepper, NoOpAgent(), 6, interval, observation_policy=standard)
        else:
            for _ in range(6):
                stepper.finish_tick()
        assert not any(row["decision_points"] for row in stepper.tick_records)
        assert [row["time"] for row in stepper.tick_records if row["observation"]] == (
            list(range(0, 30, 5 * interval)) if interval else []
        )
        return [r["state"] for r in stepper.tick_records], stepper.world.snapshot()

    assert simulate(None) == simulate(1) == simulate(3)


def test_standard_view_is_detached_and_hides_targets():
    stepper = SimulationStepper(load_world(scenarios_dir() / "procedure_arrival_star_001.json"))
    before = stepper.world.snapshot()
    view = standard(stepper.observe())
    ac = next(iter(view["snapshot"]["aircraft"].values()))
    assert "ideal_landing_time_sec" not in ac and "events" not in view
    assert "outcome_horizon_ticks" not in view["rules"]
    assert "clear_to_land" in view["available_actions"]
    ac["waypoints"].clear()
    view["rules"]["pilot_readback_delay_sec"]["min"] = 99
    assert stepper.world.snapshot() == before
    assert stepper.world.rules.pilot_readback_delay_sec["min"] != 99


@pytest.mark.parametrize(
    "agent,landed,incidents,seconds",
    [
        ("noop", 0, 1, 1085),
        ("random", 0, 3, 295),
        ("heuristic", 1, 1, 60),
        ("reference", 2, 0, 0),
        ("llm", 0, 1, 1085),
    ],
)
def test_baselines(tmp_path, monkeypatch, agent, landed, incidents, seconds):
    monkeypatch.setenv("ATC_LLM_MOCK_RESPONSE", '{"actions":[]}')
    monkeypatch.setenv("ATC_LLM_API_KEY", "secret-for-test")
    directory = experiment.run_experiment(CONFIG, agent, tmp_path)
    metrics = read(directory / "metrics.json")
    assert metrics["successful_landings"] == landed
    assert metrics["incomplete_arrivals"] == 2 - landed
    assert metrics["separation_incidents"] == incidents
    assert metrics["violation_seconds"] == seconds
    assert metrics["mission_success"] is (agent == "reference")
    assert metrics["agent_invocations"] == (126 if landed == 2 else 300)
    assert metrics["completion_seconds"] == (630 if landed == 2 else None)
    rows = records(directory)
    world = load_world(scenarios_dir() / "two_arrivals_one_runway_001.json")
    assert rows[0]["initial_state"] == world.snapshot()
    assert rows[0]["observation"] == standard(SimulationStepper(world).observe())
    if agent == "llm":
        prompt = LLMAgent.from_env()._build_prompt(rows[0]["observation"])
        assert json.dumps(rows[0]["observation"], sort_keys=True) in prompt
    assert rows[-1]["terminal"]["state"] == rows[-1]["end_state"]
    assert all(row["agent_exception"] is None for row in rows)
    assert all("secret-for-test" not in p.read_text() for p in directory.iterdir())
    repeat = experiment.run_experiment(CONFIG, agent, tmp_path)
    assert read(repeat / "metrics.json") == metrics
    monkeypatch.setattr(experiment, "build_agent", None)
    monkeypatch.setattr(experiment, "SimulationStepper", None)
    (directory / "metrics.json").unlink()
    assert experiment.reevaluate(directory) == metrics


def test_safety_and_deadline_are_independent_gates(tmp_path):
    directory = experiment.run_experiment(CONFIG, "reference", tmp_path)
    rows = records(directory)
    trace = directory / "trace.jsonl"

    def evaluate():
        trace.write_text("".join(json.dumps(row) + "\n" for row in rows))
        return experiment.reevaluate(directory)

    rows[0]["triggered_events"].append({"type": "runway_incursion"})
    assert not evaluate()["mission_success"]
    rows[0]["triggered_events"].pop()
    # An isolated initial violation counts as an incident without adding a full tick.
    initial = rows[0]["initial_state"]["aircraft"]["ARR2"]
    initial["x_nm"] = -13
    result = evaluate()
    assert result["separation_incidents"] == 1 and result["violation_seconds"] == 0
    assert not result["mission_success"]
    initial["x_nm"] = -16
    manifest = read(directory / "manifest.json")
    manifest["experiment"]["simulation"]["max_duration_seconds"] = 625
    (directory / "manifest.json").write_text(json.dumps(manifest))
    assert not evaluate()["mission_success"]
    rows.pop()
    with pytest.raises(ValueError, match="terminal"):
        evaluate()


def test_config_and_mock_submission(tmp_path, monkeypatch):
    config = read(CONFIG)
    config["scenario"] = str(scenarios_dir() / "two_arrivals_one_runway_001.json")
    path = tmp_path / "config.json"
    config["runtime"]["interval_seconds"] = 7
    path.write_text(json.dumps(config))
    with pytest.raises(ValueError, match="multiples"):
        experiment.run_experiment(path, "noop", tmp_path)
    config["runtime"]["interval_seconds"] = 10
    config["simulation"]["max_duration_seconds"] = 15
    path.write_text(json.dumps(config))
    monkeypatch.setenv("ATC_LLM_MOCK_RESPONSE", '{"actions":[{"type":"assign_speed","aircraft":"ARR2","speed_kt":1}]}')
    directory = experiment.run_experiment(path, "llm", tmp_path)
    metrics = read(directory / "metrics.json")
    assert metrics["invalid_commands"] == metrics["total_commands"] == metrics["agent_invocations"] == 2
    assert metrics["separation_incidents"] == 0 and not metrics["mission_success"]
    assert records(directory)[0]["submissions"][0]["rejected"][0]["reason"] == "invalid_speed"


def test_cadence_with_identical_executed_clearance():
    class ClearOnce:
        def act(self, observation):
            action = {"aircraft": "ARR1", "type": "clear_to_land"}
            return {"actions": [action] if observation["time_sec"] == 0 else []}

    def fly(interval):
        stepper = SimulationStepper(load_world(scenarios_dir() / "two_arrivals_one_runway_001.json"))
        run_episode(stepper, ClearOnce(), 50, interval, observation_policy=standard, record_boundaries=True)
        assert stepper.world.aircraft["ARR1"].status == "landed"
        return [(r["executed_commands"], r["end_state"]) for r in stepper.tick_records]

    assert fly(1) == fly(4)
