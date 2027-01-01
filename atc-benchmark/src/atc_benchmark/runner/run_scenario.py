from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from atc_benchmark import __version__
from atc_benchmark.agents.heuristic_agent import HeuristicAgent
from atc_benchmark.agents.human_agent import HumanAgent
from atc_benchmark.agents.llm_agent import LLMAgent
from atc_benchmark.agents.noop_agent import NoOpAgent
from atc_benchmark.agents.random_valid_action_agent import RandomValidActionAgent
from atc_benchmark.agents.reference_agent import ReferenceAgent
from atc_benchmark.paths import resolve_scenario_path
from atc_benchmark.runner.game_session import GameSession
from atc_benchmark.simulator.engine import load_world, scenario_hash

BATCH_AGENTS = ("heuristic", "heuristic-v1", "reference", "noop", "random", "llm")


def invocation_interval(name: str, ticks: int | None) -> int | None:
    if ticks is None and name == "reference":
        return 1
    return ticks


def build_agent(name: str, *, seed: int = 0, human_timeout_sec: float = 30.0, human_max_retries: int = 3):
    if name in {"heuristic", "heuristic-v1"}:
        return HeuristicAgent()
    if name == "reference":
        return ReferenceAgent()
    if name == "noop":
        return NoOpAgent()
    if name == "random":
        return RandomValidActionAgent(seed=seed)
    if name == "llm":
        return LLMAgent.from_env()
    if name == "human":
        return HumanAgent(timeout_sec=human_timeout_sec, max_retries=human_max_retries)
    raise ValueError(f"unknown agent: {name}")


def _git_metadata() -> dict[str, object]:
    root = Path(__file__).resolve().parent
    metadata: dict[str, object] = {"git_commit": None, "git_dirty": None, "git_metadata_error": None}
    try:
        commit = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        )
        status = subprocess.run(
            ["git", "-C", str(root), "status", "--porcelain"],
            check=True,
            capture_output=True,
            text=True,
        )
    except Exception as exc:  # noqa: BLE001
        metadata["git_metadata_error"] = str(exc)
    else:
        metadata["git_commit"] = commit.stdout.strip()
        metadata["git_dirty"] = bool(status.stdout.strip())
    return metadata


def agent_config(agent_name: str, *, human_timeout_sec: float, human_max_retries: int) -> dict[str, object]:
    config: dict[str, object] = {"name": agent_name}
    if agent_name in {"heuristic", "heuristic-v1", "reference"}:
        config["version"] = 1
    if agent_name == "random":
        config["seed"] = 0
    if agent_name == "llm":
        if "ATC_LLM_MOCK_RESPONSE" in os.environ:
            config["client"] = "mock"
        else:
            config.update(client="http", model=os.getenv("ATC_LLM_MODEL", "llama3"),
                          timeout_sec=float(os.getenv("ATC_LLM_TIMEOUT_SEC", "20")))
    if agent_name == "human":
        config["timeout_sec"] = human_timeout_sec
        config["max_retries"] = human_max_retries
    return config


def build_manifest(
    scenario: Path,
    world,
    agent_name: str,
    max_ticks: int,
    *,
    human_timeout_sec: float = 30.0,
    human_max_retries: int = 3,
) -> dict:
    scenario = resolve_scenario_path(scenario)
    scenario_doc = json.loads(scenario.read_text(encoding="utf-8"))
    manifest = {
        "trace_version": 2,
        "scenario_file": scenario.name,
        "scenario_hash": scenario_hash(scenario),
        "agent_name": agent_name,
        "agent_config": agent_config(agent_name, human_timeout_sec=human_timeout_sec, human_max_retries=human_max_retries),
        "max_ticks": max_ticks,
        "tick_sec": world.tick_sec,
        "scenario_seed": scenario_doc.get("seed"),
        "command_delay_seed": world.command_delay_seed,
        "rules_config": asdict(world.rules),
        "scoring_config": asdict(world.scoring),
        "package": {"name": "atc-benchmark", "version": __version__},
        "runtime": {
            "python_version": sys.version,
            "platform": platform.platform(),
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        },
        "scenario_metadata": scenario_doc.get("scenario_metadata", {}),
    }
    manifest.update(_git_metadata())
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("scenario")
    parser.add_argument(
        "--agent",
        choices=[*BATCH_AGENTS, "human"],
        default="heuristic",
        help="Controller policy (human enters interactive commands each tick).",
    )
    parser.add_argument("--trace", default="outputs/traces/trace.jsonl")
    parser.add_argument("--score", default="outputs/scores/score.json")
    parser.add_argument("--max-ticks", type=int, default=300)
    parser.add_argument("--interval-ticks", type=int, help="Call the controller every N ticks starting at tick 0")

    parser.add_argument(
        "--human-timeout-sec",
        type=float,
        default=30.0,
        help="Input timeout (seconds) for --agent human before fallback to no_op.",
    )
    parser.add_argument(
        "--human-max-retries",
        type=int,
        default=3,
        help="Max invalid input retries per tick for --agent human.",
    )
    args = parser.parse_args()

    scenario = resolve_scenario_path(Path(args.scenario))
    world = load_world(scenario)
    manifest = build_manifest(
        scenario,
        world,
        args.agent,
        args.max_ticks,
        human_timeout_sec=args.human_timeout_sec,
        human_max_retries=args.human_max_retries,
    )
    session = GameSession(
        world,
        build_agent(
            args.agent,
            human_timeout_sec=args.human_timeout_sec,
            human_max_retries=args.human_max_retries,
        ),
        max_ticks=args.max_ticks,
        trace_path=Path(args.trace),
        manifest=manifest,
        interval_ticks=invocation_interval(args.agent, args.interval_ticks),
    )
    print(session.start_briefing())
    result = session.run()
    score_path = Path(args.score)
    score_path.parent.mkdir(parents=True, exist_ok=True)
    score_path.write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))
    print(session.mission_debrief(result).format())


if __name__ == "__main__":
    main()
