"""Run a controlled episode or evaluate saved artifacts without a simulator."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from uuid import uuid4

from ..capacity_evaluation import evaluate_capacity
from ..environment import standard
from ..evaluation import evaluate_arrivals
from ..runtime import run_episode
from ..simulator.engine import SimulationStepper, load_world
from ..simulator.models import TERMINAL_STATUSES
from .run_scenario import BATCH_AGENTS, build_agent, build_manifest


def reevaluate(directory: Path) -> dict:
    manifest = json.loads((directory / "manifest.json").read_text())
    config = manifest["experiment"]
    with (directory / "trace.jsonl").open(encoding="utf-8") as trace:
        rows = [json.loads(line) for line in trace]
    options = dict(
        rules=manifest["rules_config"],
        tick_sec=manifest["tick_sec"],
        max_duration_seconds=config["simulation"]["max_duration_seconds"],
    )
    if config.get("experiment_id") == "experiment_005":
        count = config["evaluation"].get("arrival_count")
        if type(count) is not int or not 2 <= count <= 6 or config["evaluation"] != {
            "type": "arrival_completion_v1", "arrival_count": count
        }:
            raise ValueError("Unsupported capacity evaluator")
        return evaluate_capacity(rows, arrival_count=count, **options)
    if config["evaluation"] != {"type": "arrival_completion_v1"}:
        raise ValueError("Unsupported evaluator")
    return evaluate_arrivals(rows, **options)


def _validate(config: dict, tick: int) -> None:
    # Only persist supported settings, never arbitrary participant options or credentials.
    if (
        set(config)
        != {"experiment_id", "scenario", "simulation", "environment", "runtime", "participant", "evaluation"}
        or config["experiment_id"] != "experiment_001"
        or config["environment"] != {"observation_policy": "standard"}
        or config["evaluation"] != {"type": "arrival_completion_v1"}
        or set(config["simulation"]) != {"max_duration_seconds"}
    ):
        raise ValueError("Unsupported experiment settings. The scenario owns tick_sec.")
    runtime = config["runtime"]
    if (
        set(runtime) != {"mode", "interval_seconds", "pause_during_inference"}
        or runtime["mode"] != "periodic"
        or runtime["pause_during_inference"] is not True
    ):
        raise ValueError("Only synchronous periodic execution is supported")
    for value in (runtime["interval_seconds"], config["simulation"]["max_duration_seconds"]):
        if type(value) is not int or value <= 0 or value % tick:
            raise ValueError("Interval and duration must be positive whole multiples of tick_sec")
    participant = config["participant"]
    if (
        set(participant) != {"type", "seed"}
        or participant["type"] not in BATCH_AGENTS
        or type(participant["seed"]) is not int
    ):
        raise ValueError("Expected a known participant and integer seed")


def run_experiment(path: Path, agent: str | None = None, output: Path = Path("outputs")) -> Path:
    config = json.loads(path.read_text(encoding="utf-8"))
    scenario = (path.parent / config["scenario"]).resolve()
    world = load_world(scenario)
    if agent is not None:
        config["participant"]["type"] = agent
    _validate(config, world.tick_sec)
    if len(world.aircraft) != 2 or any(
        a.role != "arrival" or a.status in TERMINAL_STATUSES for a in world.aircraft.values()
    ):
        raise ValueError("Experiment 001 requires two active arrivals")
    name = config["participant"]["type"]
    seed = config["participant"]["seed"]
    ticks = config["simulation"]["max_duration_seconds"] // world.tick_sec
    interval = config["runtime"]["interval_seconds"] // world.tick_sec
    manifest = build_manifest(scenario, world, name, ticks)
    manifest["experiment"] = config
    if name == "random":
        manifest["agent_config"]["seed"] = seed
    stepper = SimulationStepper(world)
    run_episode(
        stepper, build_agent(name, seed=seed), ticks, interval, observation_policy=standard, record_boundaries=True
    )

    directory = output / config["experiment_id"] / uuid4().hex
    directory.mkdir(parents=True)
    (directory / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    stepper.write_trace(directory / "trace.jsonl")
    metrics = reevaluate(directory)
    (directory / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")
    return directory


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("config", type=Path, nargs="?")
    source.add_argument("--reevaluate", type=Path, metavar="RUN_DIRECTORY")
    parser.add_argument("--agent", choices=BATCH_AGENTS)
    parser.add_argument("--output-dir", type=Path, default=Path("outputs"))
    args = parser.parse_args()
    if args.reevaluate:
        print(json.dumps(reevaluate(args.reevaluate), indent=2))
    else:
        directory = run_experiment(args.config, args.agent, args.output_dir)
        print(directory)
        print((directory / "metrics.json").read_text())


if __name__ == "__main__":
    main()
