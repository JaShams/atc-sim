"""Verify a v2 trace and score by re-submitting commands without invoking a controller."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from atc_benchmark.paths import resolve_scenario_path
from atc_benchmark.simulator.engine import SimulationStepper, load_world, scenario_hash


def _resubmit(stepper: SimulationStepper, submission: dict) -> None:
    if not submission["before_events"]:
        stepper.begin_tick()
    observation = stepper.observe() if submission["observation_id"] is not None else None
    stepper.submit_actions(
        submission["actions"], malformed=submission["malformed"],
        observation=observation, agent_exception=submission["agent_exception"],
    )


def replay(scenario: Path, trace: Path, score: dict) -> dict:
    """Check artifacts produced by the single, batch and live runners."""
    manifest = score["run_manifest"]
    scenario = resolve_scenario_path(scenario)
    if manifest["trace_version"] != 2 or scenario_hash(scenario) != manifest["scenario_hash"]:
        raise ValueError("Trace version or scenario hash mismatch")
    world = load_world(scenario)
    if (world.tick_sec != manifest["tick_sec"] or world.command_delay_seed != manifest["command_delay_seed"]
            or asdict(world.rules) != manifest["rules_config"] or asdict(world.scoring) != manifest["scoring_config"]):
        raise ValueError("Simulator configuration mismatch")

    stepper = SimulationStepper(world)
    live = manifest["agent_name"] == "live"
    interval = manifest.get("interval_ticks")
    budget = manifest["max_ticks"]
    reason = None
    with trace.open(encoding="utf-8") as stream:
        for line in stream:
            if reason or stepper.tick_id >= budget:
                raise ValueError("Unexpected tick after episode end")
            original = json.loads(line)
            if not live:
                context = stepper.begin_tick()
                invoke = bool(context["decision_points"]) if interval is None else stepper.tick_id % interval == 0
                if len(original["submissions"]) != int(invoke):
                    raise ValueError(f"Invocation schedule mismatch at tick {stepper.tick_id}")
            for submission in original["submissions"]:
                _resubmit(stepper, submission)
            record = stepper.finish_tick()
            if interval is not None:
                record["tick_explanation_obj"].call_reason.type = "periodic" if original["submissions"] else "none"
            if live and any(ac.status == "terminal_failure" for ac in world.aircraft.values()):
                reason = "aircraft_lost"
            elif stepper.is_complete():
                reason = "completed"

    if not reason:
        if stepper.tick_id == budget:
            reason = "timeout"
        elif live and score["terminal"]["reason"] == "abandoned":
            reason = "abandoned"
        else:
            raise ValueError("Trace ended before termination")
    for submission in score["terminal"]["unstepped_submissions"]:
        _resubmit(stepper, submission)
    stepper.finalize(reason)
    # Window outcomes are defined only after the final tick. Re-read the
    # original rows to avoid retaining a second full episode in memory.
    with trace.open(encoding="utf-8") as stream:
        for record, line in zip(stepper.tick_records, stream, strict=True):
            if stepper.record_to_event(record) != json.loads(line):
                raise ValueError(f"Trace mismatch at tick {record['tick_id']}")
    result = stepper.build_score(manifest)
    if live:
        result["metrics"]["session_outcome"] = {
            "timeout": "max_ticks_reached", "completed": "all_traffic_handled",
            "aircraft_lost": "aircraft_lost", "abandoned": "ended_by_user",
        }[reason]
    if result != score:
        raise ValueError("Score or terminal state mismatch")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", type=Path)
    parser.add_argument("trace", type=Path)
    parser.add_argument("score", type=Path)
    args = parser.parse_args()
    result = replay(args.scenario, args.trace, json.loads(args.score.read_text(encoding="utf-8")))
    print(f"Verified {result['terminal']['ticks']} ticks and final score ({result['terminal']['reason']})")


if __name__ == "__main__":
    main()
