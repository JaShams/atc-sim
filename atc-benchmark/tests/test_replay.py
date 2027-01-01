import asyncio
import json
import sys
from pathlib import Path

import pytest

from atc_benchmark.agents.llm_agent import LLMAgent, MockLLMClient
from atc_benchmark.agents.noop_agent import NoOpAgent
from atc_benchmark.agents.probes import CrashingAgent, MalformedActions
from atc_benchmark.paths import scenarios_dir
from atc_benchmark.runner.batch_evaluate import _expected_baseline_pass
from atc_benchmark.runner.batch_evaluate import main as batch_main
from atc_benchmark.runner.live_server import LiveGameServer
from atc_benchmark.runner.replay import replay
from atc_benchmark.runner.run_scenario import build_agent, build_manifest
from atc_benchmark.simulator.engine import load_world, run


def test_ranges_require_available_finite_metrics():
    row = {"score": 100, "evaluation": {"mission": {"completed": 3}}, "wind": None}
    assert _expected_baseline_pass(row, {}) is None
    assert _expected_baseline_pass(row, {"evaluation.mission.completed": [3, 3]})
    for metric in ("missing", "wind", "evaluation.mission.failed"):
        assert _expected_baseline_pass(row, {"score": [0, 101], metric: [0, 1]}) is False
    for bounds in ([0], None, [True, 150], [0, "100"], [0, float("inf")], [110, 100]):
        assert _expected_baseline_pass(row, {"score": bounds}) is False


def test_strict_batch_records_missing_measurement_before_failing(tmp_path, monkeypatch):
    scenario = json.loads((scenarios_dir() / "crossing_conflict_001.json").read_text())
    scenario["scenario_metadata"]["expected_baseline_ranges"] = {
        "evaluation.mission.completed": [0, 0], "nonexistent": [0, 10],
    }
    (tmp_path / "case.json").write_text(json.dumps(scenario))
    output = tmp_path / "batch"
    monkeypatch.setattr(sys, "argv", [
        "atc-batch", "--agents", "heuristic-v1", "--scenarios-dir", str(tmp_path),
        "--max-ticks", "1", "--output-dir", str(output), "--strict-ranges",
    ])
    with pytest.raises(SystemExit, match="1/1 runs failed"):
        batch_main()
    summary = json.loads((output / "summary.json").read_text())
    assert summary["agent"] == "heuristic-v1"
    assert summary["expected_baseline_failures"] == 1
    assert summary["scenarios"][0]["expected_baseline_errors"] == ["nonexistent: missing or unavailable"]


def test_recorded_mock_model_replay_with_delay_and_tampering(tmp_path, monkeypatch):
    path = tmp_path / "case.json"
    doc = json.loads((scenarios_dir() / "crossing_conflict_001.json").read_text())
    doc["rules"]["pilot_readback_delay_sec"] = {"min": 6, "max": 6}
    doc["seed"] = 27
    path.write_text(json.dumps(doc))
    trace = tmp_path / "trace.jsonl"
    world = load_world(path)
    monkeypatch.setenv("ATC_LLM_MOCK_RESPONSE", '{"actions":[{"type":"assign_heading","aircraft":"ARR1","heading":23}]}')
    monkeypatch.setenv("ATC_LLM_API_KEY", "never-store")
    manifest = build_manifest(path, world, "llm", 4)
    assert manifest["scenario_seed"] == manifest["command_delay_seed"] == 27
    assert manifest["agent_config"]["client"] == "mock"
    assert "never-store" not in json.dumps(manifest)
    result = run(world, build_agent("llm"), 4, trace, manifest, interval_ticks=1)
    lines = trace.read_text().splitlines()
    command = json.loads(lines[2])["executed_commands"][0]
    assert command["command_id"] == "cmd-0" and command["observation_id"] == "obs-0"
    assert command["issued_at_sec"] == command["observed_at_sec"] == 0
    assert command["scheduled_execution_time_sec"] == 6 and command["executed_at_sec"] == 10
    assert result["evaluation"]["control"]["pending"] == 2
    monkeypatch.setattr(LLMAgent, "act", lambda *_: pytest.fail("replay invoked model"))
    assert replay(path, trace, result) == result

    altered = json.loads(lines[2])
    altered["executed_commands"][0]["executed_at_sec"] = 6
    trace.write_text("\n".join([*lines[:2], json.dumps(altered), lines[3]]))
    with pytest.raises(ValueError, match="tick 2"):
        replay(path, trace, result)
    path.write_text(path.read_text() + "\n")
    with pytest.raises(ValueError, match="hash"):
        replay(path, trace, result)


@pytest.mark.parametrize("agent", [CrashingAgent(), MalformedActions(), LLMAgent(MockLLMClient("{}"))])
def test_error_replay(tmp_path, agent):
    path = scenarios_dir() / "crossing_conflict_001.json"
    world = load_world(path)
    trace = tmp_path / "trace.jsonl"
    score = run(world, agent, 2, trace, build_manifest(path, world, "probe", 2))
    assert replay(path, trace, score) == score


def test_last_advance_landing_is_recorded_at_exact_budget(tmp_path):
    path = tmp_path / "case.json"
    path.write_text(json.dumps({
        "airport": {"runway_id": "09", "active_runway": "09"},
        "aircraft": [{"callsign": "A", "role": "arrival", "x_nm": -1, "y_nm": 0, "altitude_ft": 200,
                      "speed_kt": 150, "heading_deg": 90, "status": "on_final", "clearance": "cleared_to_land"}],
    }))
    world = load_world(path)
    trace = tmp_path / "trace.jsonl"
    result = run(world, NoOpAgent(), 1, trace, build_manifest(path, world, "noop", 1))
    terminal = json.loads(trace.read_text())["terminal"]
    assert terminal["state"]["aircraft"]["A"]["status"] == "landed"
    assert terminal["state"]["time_sec"] == 5
    assert terminal["reason"] == "completed"
    assert not result["evaluation"]["mission"]["timeout"]
    assert replay(path, trace, result) == result


@pytest.mark.parametrize("abandon", [False, True])
def test_live_replay_including_paused_command_and_no_advance(tmp_path, abandon):
    async def trial():
        path = scenarios_dir() / "crossing_conflict_001.json"
        game = LiveGameServer(max_ticks=2, tick_interval_sec=0, output_root=tmp_path)
        queue = await game.transport.subscribe_tick_stream()
        await game.on_command({"type": "start_level", "scenario": path.name})
        await game.on_command({"type": "pause"})
        action = {"type": "assign_speed", "aircraft": "ARR1", "speed_kt": 210}
        ack = await game.on_command({"type": "command", "command": action})
        assert ack["details"]["command_id"] == "cmd-0"
        await game.on_command({"type": "end_session" if abandon else "resume"})
        task = asyncio.create_task(game.run_loop())
        ticks = []
        try:
            while True:
                msg = await asyncio.wait_for(queue.get(), timeout=2)
                if msg["type"] == "tick":
                    ticks.append(msg["tick"])
                if msg["type"] == "level_complete":
                    break
        finally:
            task.cancel()
        trace = Path(msg["artifacts"]["trace"])
        score = json.loads(Path(msg["artifacts"]["score"]).read_text())
        assert replay(path, trace, score) == score
        assert ticks[-1]["state"] == score["terminal"]["state"]
        if abandon:
            assert score["evaluation"]["control"]["pending"] == 1
            assert score["terminal"]["reason"] == "abandoned" and not trace.read_text()
        else:
            assert [t["time"] for t in ticks] == [0, 5, 10]
            assert msg["debrief"]["outcome"] == "timeout"
            assert score["terminal"]["reason"] == "timeout"

            class SingleAction:
                def act(self, obs):
                    return {"actions": [action] if obs["time_sec"] == 0 else []}

            batch = run(load_world(path), SingleAction(), 2, tmp_path / "batch.jsonl", interval_ticks=1)
            assert batch["terminal"] == score["terminal"]
            assert batch["score_breakdown"] == score["score_breakdown"]
            assert batch["evaluation"]["safety"] == score["evaluation"]["safety"]

    asyncio.run(trial())
