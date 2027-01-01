from __future__ import annotations

import argparse
import csv
import json
import math
from collections import Counter
from pathlib import Path
from typing import Any

from atc_benchmark.paths import resolve_scenario_path, scenarios_dir
from atc_benchmark.runner.run_scenario import BATCH_AGENTS, build_agent, build_manifest, invocation_interval
from atc_benchmark.simulator.engine import load_world, run


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenarios-dir", default="scenarios")
    parser.add_argument("--agent", choices=BATCH_AGENTS, default="heuristic")
    parser.add_argument("--agents", help="Comma-separated agents to compare, e.g. heuristic,noop,random")
    parser.add_argument("--output-dir", default="outputs/batch")
    parser.add_argument("--max-ticks", type=int, default=300)
    parser.add_argument("--interval-ticks", type=int, help="Call controllers every N ticks starting at tick 0")
    parser.add_argument("--strict-ranges", action="store_true", help="Exit with failure after writing any out-of-range or unavailable expectations")
    args = parser.parse_args()

    agent_names = [name.strip() for name in args.agents.split(",") if name.strip()] if args.agents else [args.agent]
    invalid_agents = sorted(set(agent_names) - set(BATCH_AGENTS))
    if not agent_names or len(agent_names) != len(set(agent_names)):
        parser.error("Specify one or more distinct agents")
    if invalid_agents:
        raise SystemExit(f"unknown agents: {', '.join(invalid_agents)}")

    scenarios_root = resolve_scenario_path(Path(args.scenarios_dir)) if args.scenarios_dir != "scenarios" else scenarios_dir()
    scenarios = sorted(scenarios_root.glob("*.json"))
    if not scenarios:
        parser.error(f"No scenarios found in {scenarios_root}")
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    multi_agent = len(agent_names) > 1

    rows = []
    tag_counter: Counter[str] = Counter()
    tier_counter: Counter[str] = Counter()
    for scenario in scenarios:
        scenario_doc = json.loads(scenario.read_text(encoding="utf-8"))
        metadata = scenario_doc.get("scenario_metadata", {})
        tags = metadata.get("tags", [])
        tier = metadata.get("difficulty_tier")
        tag_counter.update(tags)
        if tier:
            tier_counter[tier] += 1
        expected_ranges = metadata.get("expected_baseline_ranges", {})
        for agent_name in agent_names:
            world = load_world(scenario)
            agent_root = out / agent_name if multi_agent else out
            score_dir = agent_root / "scores"
            trace_dir = agent_root / "traces"
            score_dir.mkdir(parents=True, exist_ok=True)
            trace_dir.mkdir(parents=True, exist_ok=True)
            manifest = build_manifest(scenario, world, agent_name, args.max_ticks)
            result = run(world, build_agent(agent_name), args.max_ticks, trace_dir / f"{scenario.stem}.jsonl",
                         manifest=manifest, interval_ticks=invocation_interval(agent_name, args.interval_ticks))
            (score_dir / f"{scenario.stem}.json").write_text(json.dumps(result, indent=2))
            row = {
                "scenario": scenario.name,
                "agent": agent_name,
                "score": result["score"],
                "invalid_commands": result["control_quality"]["invalid_commands"],
                "active_conflicts_count_total": result["metrics"]["active_conflicts_count_total"],
                "predicted_conflicts_count_total": result["metrics"]["predicted_conflicts_count_total"],
                "runway_unsafe_clearance_count": result["metrics"]["runway_unsafe_clearance_count"],
                "malformed_agent_outputs_count": result["metrics"]["malformed_agent_outputs_count"],
                "throughput_ops_per_hour": result["metrics"]["throughput_ops_per_hour"],
                "tags": tags,
                "difficulty_tier": tier,
            }
            row["evaluation"] = result["evaluation"]
            available = {**result["efficiency"], **result["metrics"], **row}
            row["expected_baseline_errors"] = _range_errors(available, expected_ranges)
            row["expected_baseline_pass"] = None if expected_ranges == {} else not row["expected_baseline_errors"]
            rows.append(row)

    failures = sum(r["expected_baseline_pass"] is False for r in rows)
    summary = {
        "expected_baseline_failures": failures,
        "agent": agent_names[0] if not multi_agent else None,
        "agents": agent_names,
        "count": len(rows),
        "average_score": (sum(r["score"] for r in rows) / len(rows)) if rows else 0,
        "total_invalid_commands": sum(r["invalid_commands"] for r in rows),
        "total_active_conflicts_count": sum(r["active_conflicts_count_total"] for r in rows),
        "total_predicted_conflicts_count": sum(r["predicted_conflicts_count_total"] for r in rows),
        "total_runway_unsafe_clearances": sum(r["runway_unsafe_clearance_count"] for r in rows),
        "total_malformed_agent_outputs": sum(r["malformed_agent_outputs_count"] for r in rows),
        "average_throughput_ops_per_hour": (sum(r["throughput_ops_per_hour"] for r in rows) / len(rows)) if rows else 0,
        "coverage": {"by_tag": dict(sorted(tag_counter.items())), "by_difficulty_tier": dict(sorted(tier_counter.items()))},
        "scenarios": rows,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    with (out / "summary.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "scenario",
                "agent",
                "score",
                "invalid_commands",
                "active_conflicts_count_total",
                "predicted_conflicts_count_total",
                "runway_unsafe_clearance_count",
                "malformed_agent_outputs_count",
                "throughput_ops_per_hour",
                "expected_baseline_pass",
                "expected_baseline_errors",
                "evaluation",
                "tags",
                "difficulty_tier",
            ],
        )
        writer.writeheader()
        for row in rows:
            writer.writerow({**row, "evaluation": json.dumps(row["evaluation"]),
                             "expected_baseline_errors": json.dumps(row["expected_baseline_errors"])})
    if failures:
        message = f"{failures}/{len(rows)} runs failed expected ranges. See {out / 'summary.json'}"
        if args.strict_ranges:
            raise SystemExit(message)
        print(message)


def _expected_baseline_pass(row: dict, expected_ranges: dict) -> bool | None:
    return None if expected_ranges == {} else not _range_errors(row, expected_ranges)


def _range_errors(row: dict, expected_ranges: dict) -> list[str]:
    def numeric(value: object) -> bool:
        return type(value) is int or (type(value) is float and math.isfinite(value))

    if not isinstance(expected_ranges, dict):
        return ["expected_baseline_ranges must be an object"]
    errors = []
    for metric, bounds in expected_ranges.items():
        value: Any = row
        for key in metric.split("."):
            value = value.get(key) if isinstance(value, dict) else None
        if not isinstance(bounds, list) or len(bounds) != 2 or not all(map(numeric, bounds)) or bounds[0] > bounds[1]:
            errors.append(f"{metric}: invalid bounds")
        elif not numeric(value):
            errors.append(f"{metric}: missing or unavailable")
        elif not bounds[0] <= value <= bounds[1]:
            errors.append(f"{metric}: outside range")
    return errors


if __name__ == "__main__":
    main()
