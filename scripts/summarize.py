"""Summarize fresh multi-agent batch directories from either benchmark revision."""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from statistics import mean


def summarize(root: Path, verify: bool = False) -> list[dict]:
    summary = json.loads((root / "summary.json").read_text())
    rows = []
    for item in summary["scenarios"]:
        name = Path(item["scenario"]).stem
        agent = item["agent"]
        folder = root / agent if len(summary["agents"]) > 1 else root
        score = json.loads((folder / "scores" / f"{name}.json").read_text())
        trace_path = folder / "traces" / f"{name}.jsonl"
        if verify:
            from atc_benchmark.paths import scenarios_dir
            from atc_benchmark.runner.replay import replay

            replay(scenarios_dir() / item["scenario"], trace_path, score)
            if item["evaluation"] != score["evaluation"]:
                raise ValueError(f"Batch summary mismatch for {name} / {agent}")
        with trace_path.open(encoding="utf-8") as trace:
            ticks = [json.loads(line) for line in trace]
        legacy = score["efficiency"]
        row = dict(
            agent=agent, scenario=name, scenario_hash=score["run_manifest"]["scenario_hash"],
            ticks=len(ticks), calls=sum(t["observation"] is not None for t in ticks),
            score=round(score["score"], 6), landings=legacy["successful_landings"],
            departures=legacy["successful_departures"], invalid=score["control_quality"]["invalid_commands"],
            pair_ticks=score["safety"]["loss_of_separation"],
            at_limit=int(len(ticks) == score["run_manifest"]["max_ticks"]),
            reasons=dict(Counter(a["reason"] for t in ticks for a in t["invalid_actions"])),
        )
        if "evaluation" in score:
            ev = score["evaluation"]
            mission = ev["mission"]
            row.update(
                takeoffs=ev["efficiency"]["takeoffs"], handoffs=mission["handoffs"],
                completed=mission["completed"], outstanding=mission["outstanding"], failed=mission["failed"],
                incidents=ev["safety"]["separation_incidents"], pair_seconds=ev["safety"]["violation_pair_seconds"],
                timeout=int(mission["timeout"]),
            )
        rows.append(row)
    if not rows or len(rows) != summary["count"]:
        raise ValueError("Empty or incomplete batch")
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--csv", type=Path)
    parser.add_argument("--verify", action="store_true", help="Replay every episode against the checked-in scenarios")
    args = parser.parse_args()
    rows = summarize(args.directory, args.verify)
    if args.verify:
        print(f"Verified {len(rows)} episodes")
    if args.csv:
        with args.csv.open("w", newline="", encoding="utf-8") as output:
            writer = csv.DictWriter(output, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    for agent in sorted({r["agent"] for r in rows}):
        group = [r for r in rows if r["agent"] == agent]
        totals = {k: sum(r[k] for r in group) for k, v in group[0].items() if isinstance(v, int) and k != "score"}
        reasons: Counter[str] = Counter()
        for r in group:
            reasons.update(r["reasons"])
        print(agent, "mean", f"{mean(r['score'] for r in group):.2f}", totals, dict(reasons))
        print("  no calls", [r["scenario"] for r in group if not r["calls"]])
        print("  score 100", [r["scenario"] for r in group if r["score"] == 100])


if __name__ == "__main__":
    main()
