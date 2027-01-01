"""Experiment D. Counterbalanced variants of B, evaluated under C's protocol."""

import argparse
import csv
import hashlib
import json
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from itertools import product
from pathlib import Path

import topology as b
import topology_outcomes as c

from atc_benchmark.runner.run_scenario import build_agent
from atc_benchmark.runtime import run_episode
from atc_benchmark.simulator.engine import SimulationStepper, load_world
from atc_benchmark.workload import intrinsic, rollout


def williams():
    """Ten sequences, relabeled so row zero is the original roster."""
    base = (0, 1, 9, 2, 8, 3, 7, 4, 6, 5)
    return [tuple(b.name(base.index((i + shift) % 10) + 1) for i in base) for shift in range(10)]


ORDERS = williams()
ANGLES = (0, 90, 180, 270)
CORE = (0, 5)  # Original and reversed lexicographic order.


def variant(path, angle, order, labels, folded=False):
    world = load_world(path)
    slots = world.aircraft
    if folded:
        # Move two outer slots south of their respective neighbors before rotating.
        for outer, inner in (("D04", "D01"), ("D05", "D02")):
            slots[outer].x_nm = slots[inner].x_nm
            slots[outer].y_nm = slots[inner].y_nm - 2.5
    # Index all transformations by original physical slot, never by current name.
    inverse = dict(zip(ORDERS[0], ORDERS[labels], strict=True))
    world.aircraft = {}
    for slot in ORDERS[order]:
        ac = slots[slot]
        for _ in range(angle // 90):
            ac.x_nm, ac.y_nm = 6 - ac.y_nm, ac.x_nm - 6
        ac.callsign = ORDERS[0][ORDERS[labels].index(slot)]
        world.aircraft[ac.callsign] = ac
    return world, inverse


def validate(world, inverse, profile):
    stats, graph = rollout(world, 300)
    # Match edges in physical coordinates, including the full episode histories.
    for e in graph["edges"]:
        e["pair"] = sorted(inverse[x] for x in e["pair"])
    graph["edges"].sort(key=lambda e: e["pair"])
    b.require(
        intrinsic(world) == profile["intrinsic"] and stats == profile["rollout"] and graph == profile["graph"],
        "Counterbalance changed workload",
    )


def design(folded=False):
    assignments = CORE if folded else (*CORE, *(i for i in range(10) if i not in CORE))
    for labels in assignments:
        for angle, order, (key, block, shape) in product(ANGLES, range(10), b.designs()):
            yield dict(scenario=key, block=block, shape=shape, angle=angle, order=order, labels=labels)


def variant_digest(world, profile):
    # Ordered aircraft array preserves the roster even when object keys are sorted.
    snapshot = world.snapshot()
    snapshot["aircraft"] = list(snapshot["aircraft"].values())
    payload = json.dumps([profile["scenario_hash"], snapshot], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def controllers(job, folded):
    return tuple(c.AGENTS) if not folded and job["labels"] in CORE else ("heuristic-v1",)


def evaluate(job):
    factors, profile, folded = job
    world, inverse = variant(
        b.CASES / (factors["scenario"] + ".json"), factors["angle"], factors["order"], factors["labels"], folded
    )
    validate(world, inverse, profile)
    digest = variant_digest(world, profile)
    agents = controllers(factors, folded)
    rows = []
    for agent in agents:
        sim = SimulationStepper(deepcopy(world))
        run_episode(sim, build_agent(agent, seed=0), c.TICKS, interval_ticks=1)
        ev = sim.build_score()["evaluation"]
        rows.append(dict(**factors, variant_sha256=digest, controller=agent, **c.metrics(ev)))
    return rows


def collect(out: Path, workers: int, folded: bool):
    profiles = c.profiles()
    out.mkdir(parents=True, exist_ok=False)
    with (out / "episodes.csv").open("x", newline="") as stream, ProcessPoolExecutor(workers) as pool:
        jobs = [(d, profiles[d["scenario"]], folded) for d in design(folded)]
        for i, rows in enumerate(pool.map(evaluate, jobs), 1):
            if i == 1:
                writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
                writer.writeheader()
            writer.writerows(rows)
            if i % 80 == 0:
                stream.flush()
                print(f"{i}/{len(jobs)} variants validated and evaluated", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--folded", action="store_true", help="Secondary layout check for the heuristic")
    args = parser.parse_args()
    collect(args.output, args.workers, args.folded)
