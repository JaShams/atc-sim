"""Experiment C: verify a periodic batch on B, then run separate sensitivity checks."""

import argparse
import csv
import json
from pathlib import Path

import topology as b

from atc_benchmark.runner.replay import replay
from atc_benchmark.runner.run_scenario import build_agent
from atc_benchmark.runtime import run_episode
from atc_benchmark.simulator.engine import SimulationStepper, load_world, scenario_hash
from atc_benchmark.workload import rollout, simulator_hash

PROFILES = Path(__file__).resolve().parents[2] / "docs/research/conflict-topology/data/profiles.json"
AGENTS = {"noop": {}, "random": {"seed": 0}, "heuristic-v1": {"version": 1}, "reference": {"version": 1}}
TICKS = 180


def profiles():
    rows = [p for p in json.loads(PROFILES.read_text()) if p["config"]["lookahead_sec"] == 300]
    index = {p["scenario"]: p for p in rows}
    b.require(len(index) == len(rows) == 8, "Incomplete or duplicate workload profiles")
    b.check_controls(rows)
    for key, _, shape in b.designs():
        p = index[key]
        b.require(
            p["schema_version"] == "workload_v1"
            and p["simulator_sha256"] == simulator_hash()
            and p["scenario_hash"] == scenario_hash(b.CASES / f"{key}.json"),
            f"Source mismatch: {key}",
        )
        b.check_graph(p, shape)
    return index


def metrics(ev):
    m, s, c = ev["mission"], ev["safety"], ev["control"]
    b.require(
        ev["version"] == 1
        and m["eligible_at_start"] == 10
        and not m["introduced"]
        and m["completed"] + m["failed"] + m["outstanding"] == 10
        and not c["agent_exceptions"]
        and not c["malformed_responses"],
        "Unexpected evaluation or controller error",
    )
    return dict(
        completed=m["completed"],
        completion=m["completed"] / 10,
        failed=m["failed"],
        outstanding=m["outstanding"],
        timeout=int(m["timeout"]),
        elapsed_sec=m["elapsed_seconds"],
        incidents=s["separation_incidents"],
        pair_sec=s["violation_pair_seconds"],
        violation_sec=s["violation_seconds"],
        calls=c["agent_invocations"],
        issued=c["issued"],
        executed=c["executed"],
        invalid=c["invalid"],
        no_ops=c["no_ops"],
        repeated=ev["efficiency"]["repeated_instructions"],
    )


def check_manifest(m, agent, p):
    expected = dict(
        agent_name=agent,
        agent_config={"name": agent, **AGENTS[agent]},
        max_ticks=TICKS,
        interval_ticks=1,
        tick_sec=5,
        scenario_file=p["scenario"] + ".json",
        scenario_hash=p["scenario_hash"],
        command_delay_seed=0,
        git_dirty=False,
    )
    for field, value in expected.items():
        b.require(m[field] == value, f"Unmatched {field}: {agent} / {p['scenario']}")
    b.require(bool(m["git_commit"]), "Missing revision")


def verify(batch, index):
    summary = json.loads((batch / "summary.json").read_text())
    entries = {(r["agent"], Path(r["scenario"]).stem): r["evaluation"] for r in summary["scenarios"]}
    b.require(len(entries) == len(summary["scenarios"]) == summary["count"] == 32, "Expected 32 unique runs")
    rows = []
    for agent in AGENTS:
        for key, block, shape in b.designs():
            score = json.loads((batch / agent / "scores" / f"{key}.json").read_text())
            m = score["run_manifest"]
            check_manifest(m, agent, index[key])
            trace = batch / agent / "traces" / f"{key}.jsonl"
            ev = replay(b.CASES / f"{key}.json", trace, score)["evaluation"]
            b.require(ev == entries[agent, key], "Summary mismatch")
            r = index[key]["rollout"]
            rows.append(
                dict(
                    controller=agent,
                    config=json.dumps(m["agent_config"], sort_keys=True),
                    revision=m["git_commit"],
                    evaluation_version=ev["version"],
                    interval_ticks=m["interval_ticks"],
                    tick_sec=m["tick_sec"],
                    budget_ticks=m["max_ticks"],
                    scenario=key,
                    scenario_hash=m["scenario_hash"],
                    block=block,
                    shape=shape,
                    largest_component=r["largest_component"],
                    maximum_degree=r["maximum_degree"],
                    **metrics(ev),
                )
            )
    b.require(len({r["revision"] for r in rows}) == 1, "Mixed revisions")
    return rows


def sensitivity(index):
    for key, block, shape in b.designs():
        path = b.CASES / f"{key}.json"
        for agent, seed in [("heuristic-v1", None), *(("random", n) for n in range(1, 10))]:
            world = load_world(path)
            if agent == "heuristic-v1":
                world.aircraft = dict(reversed(list(world.aircraft.items())))
                stats, graph = rollout(world, 300)
                b.require(stats == index[key]["rollout"] and graph == index[key]["graph"], "Order altered exposure")
            sim = SimulationStepper(world)
            run_episode(sim, build_agent(agent, seed=seed or 0), TICKS, interval_ticks=1)
            ev = sim.build_score()["evaluation"]
            yield dict(
                controller=agent,
                seed=seed,
                order="reversed" if seed is None else "original",
                scenario=key,
                source_hash=index[key]["scenario_hash"],
                block=block,
                shape=shape,
                evaluation_version=ev["version"],
                **metrics(ev),
            )


def contrasts(rows):
    cells = {(r["controller"], r["block"], r["shape"]): r for r in rows}
    for agent in AGENTS:
        for block in b.BLOCKS:
            for left, right in (("hub", "chain"), ("chain", "pairs")):
                a, c = cells[agent, block, left], cells[agent, block, right]
                yield dict(
                    controller=agent,
                    block=block,
                    contrast=f"{left} minus {right}",
                    **{
                        k: a[k] - c[k]
                        for k in (
                            "completed",
                            "failed",
                            "outstanding",
                            "timeout",
                            "incidents",
                            "pair_sec",
                            "violation_sec",
                            "issued",
                            "invalid",
                            "no_ops",
                            "repeated",
                        )
                    },
                )


def seed_contrasts(primary, extra):
    """Pair by seed within each block. The two blocks share trajectories."""
    rows = [r for r in primary + extra if r["controller"] == "random"]
    cells = {(r["block"], int(r.get("seed", 0)), r["shape"]): r for r in rows}
    b.require(len(rows) == len(cells) == 80, "Missing or duplicate random cells")
    for block in b.BLOCKS:
        for seed in range(10):
            hub = cells[block, seed, "hub"]
            chain = cells[block, seed, "chain"]
            yield dict(
                block=block,
                seed=seed,
                hub_pair_sec=hub["pair_sec"],
                chain_pair_sec=chain["pair_sec"],
                delta_pair_sec=int(hub["pair_sec"]) - int(chain["pair_sec"]),
                delta_incidents=int(hub["incidents"]) - int(chain["incidents"]),
            )


def trace_notes(batch):
    """Keep a compact audit trail for the heuristic mechanism discussion."""
    for key, _, _ in b.designs():
        path = batch / "heuristic-v1" / "traces" / f"{key}.jsonl"
        with path.open() as stream:
            rows = [json.loads(line) for line in stream]
        yield dict(
            scenario=key,
            initial_headings=" ".join(
                f"{a['aircraft']}={a['heading']:03d}" for a in rows[0]["actions"] if a["type"] == "assign_heading"
            ),
            observed_pairs=" ".join(sorted({c["conflict_pair_id"] for r in rows for c in r["conflicts"]})),
            last_handoff_submission_sec=max(
                (r["time"] for r in rows if any(a["type"] == "handoff_to_center" for a in r["actions"])), default=None
            ),
            remaining_inside=" ".join(
                cs for cs, ac in rows[-1]["terminal"]["state"]["aircraft"].items() if ac["status"] != "exited_airspace"
            ),
        )


def write(path, rows):
    with path.open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    index = profiles()
    primary = verify(args.batch, index)
    write(args.output / "primary.csv", primary)
    write(args.output / "contrasts.csv", list(contrasts(primary)))
    print("Replayed and verified 32 episodes.", flush=True)
    extra = list(sensitivity(index))
    write(args.output / "sensitivity.csv", extra)
    write(args.output / "seed_contrasts.csv", list(seed_contrasts(primary, extra)))
    write(args.output / "heuristic_traces.csv", list(trace_notes(args.batch)))
    print("Checked reversed order and nine additional random seeds per scenario.")


if __name__ == "__main__":
    main()
