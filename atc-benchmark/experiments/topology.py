"""Experiment B: build and audit two matched conflict-topology blocks."""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from atc_benchmark.runner.characterize import export
from atc_benchmark.simulator.engine import SimulationStepper, load_world, scenario_hash

# Grid indices in callsign order. D01-D03 are the fixed side of a bipartite graph.
GRID = ((1, 2), (3, 2), (2, 3), (0, 2), (4, 2), (2, 4), (1, 3), (2, 2), (0, 0), (4, 0))
SELECTED = {"pairs": (4, 5, 6), "fork_pair": (5, 7, 9), "chain": (4, 7, 9), "hub": (8, 9, 10)}
# Independent acceptance targets: edges, isolates, nontrivial components, largest, max degree.
TARGETS = {
    "pairs": ([(1, 4), (2, 5), (3, 6)], 4, 3, 2, 1),
    "fork_pair": ([(1, 7), (2, 5), (3, 7)], 5, 2, 3, 2),
    "chain": ([(1, 4), (1, 7), (3, 7)], 6, 1, 4, 2),
    "hub": ([(1, 8), (2, 8), (3, 8)], 6, 1, 4, 3),
}
BLOCKS = ("fixed_climb", "fixed_level")
HORIZONS = (60, 120, 300, 600)
CASES = Path(__file__).parent / "conflict_topology"
STRUCTURAL = {
    "isolated",
    "nontrivial_components",
    "largest_component",
    "largest_fraction",
    "maximum_degree",
    "components",
}


def name(i: int) -> str:
    return f"D{i:02}"


def scenario(block: str, shape: str) -> dict:
    traffic = []
    for i, (x, y) in enumerate(GRID, 1):
        fixed = i <= 3
        selected = fixed or i in SELECTED[shape]
        climbs = selected and fixed == (block == "fixed_climb")
        ac = dict(
            callsign=name(i),
            role="departure",
            status="airborne_departure",
            x_nm=1 + 2.5 * x,
            y_nm=2.5 * (y - 2),
            heading_deg=90,
            speed_kt=180,
            altitude_ft=6000 if selected else 10000,
        )
        if climbs:
            ac.update(altitude_ft=3050, vertical_rate_fpm=1200, target_altitude_ft=8050)
        traffic.append(ac)
    return dict(
        tick_sec=5,
        airport=dict(runway_id="09", active_runway="09"),
        rules=dict(handoff_min_distance_nm=23, airspace_exit_distance_nm=45, lookahead_seconds=120),
        aircraft=traffic,
    )


def designs():
    for block in BLOCKS:
        for shape in TARGETS:
            yield f"{block}_{shape}", block, shape


def generate(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=False)
    for key, block, shape in designs():
        (folder / f"{key}.json").write_text(json.dumps(scenario(block, shape), indent=2) + "\n")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def check_graph(p: dict, shape: str) -> None:
    h = p["config"]["lookahead_sec"]
    r = p["rollout"]
    key = f"{p['scenario']} at {h}s"
    pairs, isolated, groups, largest, degree = TARGETS[shape]
    expected = []
    if h >= 100:
        for a, b in pairs:
            episode = dict(start_sec=100, end_sec=200 if h >= 200 else None, observed_sec=min(200, h) - 100)
            expected.append(dict(pair=[name(a), name(b)], episodes=[episode]))
    require(p["graph"] == dict(nodes=list(map(name, range(1, 11))), edges=expected), f"{key}: wrong pairs or episodes")
    require(r["observed_sec"] == h and not r["truncated"] and not r["terminal_aircraft"], f"{key}: censored")
    n = len(expected)
    metrics = dict(
        nodes=10,
        edges=n,
        initial_pairs=0,
        future_pairs=n,
        episodes=n,
        peak_simultaneous=n,
        peak_onsets_60s=n,
        pair_seconds=3 * max(0, min(h, 200) - 100),
        density=n / 45,
        average_degree=n / 5,
        first_future_sec=100 if n else None,
    )
    if n:
        metrics.update(
            isolated=isolated,
            nontrivial_components=groups,
            components=isolated + groups,
            largest_component=largest,
            largest_fraction=largest / 10,
            maximum_degree=degree,
        )
    for field, value in metrics.items():
        require(r[field] == value, f"{key}: unexpected {field}")


def check_controls(profiles: list[dict]) -> None:
    reference: dict[int, tuple] = {}
    for p in profiles:
        h = p["config"]["lookahead_sec"]
        comparable = (p["config"], p["intrinsic"], {k: v for k, v in p["rollout"].items() if k not in STRUCTURAL})
        require(comparable == reference.setdefault(h, comparable), f"{p['scenario']}: unmatched controls at {h}s")


def witness(path: Path) -> dict:
    """Offline feasibility witness only. Never used to profile or select cases."""
    world = load_world(path)
    sim = SimulationStepper(world)
    commands: dict[int, list[dict]] = {
        30: [
            dict(type="assign_altitude", aircraft=cs, altitude_ft=4500)
            for cs, ac in world.aircraft.items()
            if ac.vertical_rate_fpm > 0
        ],
        450: [dict(type="handoff_to_center", aircraft=cs) for cs in world.aircraft],
    }
    while not sim.is_complete() and world.time_sec < 900:
        if world.time_sec in commands:
            obs = sim.observe()
            _, rejections = sim.submit_actions(commands[world.time_sec], observation=obs)
            require(not rejections, f"{path}: rejected {rejections}")
        sim.finish_tick()
    sim.finalize()
    ev = sim.build_score()["evaluation"]
    m, s, c = ev["mission"], ev["safety"], ev["control"]
    require(
        ev["version"] == 1
        and m["termination_reason"] == "completed"
        and m["handoffs"] == m["completed"] == 10
        and c["executed"] == 13
        and not c["invalid"]
        and not s["separation_incidents"]
        and not s["runway_incursions"]
        and not s["restricted_zone_violations"],
        f"{path}: feasibility failed",
    )
    return dict(
        scenario=path.stem,
        scenario_hash=scenario_hash(path),
        evaluation_version=ev["version"],
        handoffs=m["handoffs"],
        incidents=s["separation_incidents"],
        executed=c["executed"],
        invalid=c["invalid"],
        elapsed_sec=m["elapsed_seconds"],
    )


def diagram(folder: Path, by_case: dict, path: Path) -> None:
    """Plot measured edges in the common horizontal frame at initialization."""
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1060 630" font-family="sans-serif" text-anchor="middle" fill="#15344c">',
        '<rect width="1060" height="630" fill="#f5f8fb"/>',
        '<text x="530" y="28" font-size="19" font-weight="bold">Conflict pairs at 100–195 s · eastbound departures</text>',
        '<text x="530" y="53" font-size="15">Numbers identify aircraft D01–D10. Orange links show measured simultaneous conflicts.</text>',
    ]
    colors = {3050: "#136b68", 6000: "#3d4b9b", 10000: "#687583"}
    for j, (alt, color) in enumerate(colors.items()):
        x = 270 + j * 230
        label = {3050: "Climbing", 6000: "Level at 6,000 ft", 10000: "Level at 10,000 ft"}[alt]
        svg.append(
            f'<circle cx="{x - 76}" cy="78" r="7" fill="{color}"/><text x="{x}" y="83" font-size="14">{label}</text>'
        )
    for j, title in enumerate(("Three pairs", "Fork + pair", "Chain", "Hub")):
        svg.append(f'<text x="{140 + j * 260}" y="115" font-size="17" font-weight="bold">{title}</text>')
    for index, block in enumerate(BLOCKS):
        top = 144 + 250 * index
        title = "D01–D03 climb" if index == 0 else "D01–D03 stay level"
        svg.append(f'<text x="530" y="{top}" font-size="15">{title}</text>')
        for j, shape in enumerate(TARGETS):
            key = f"{block}_{shape}"
            aircraft = json.loads((folder / f"{key}.json").read_text())["aircraft"]
            pos = {a["callsign"]: (140 + j * 260 + 16 * (a["x_nm"] - 6), top + 110 - 16 * a["y_nm"]) for a in aircraft}
            for edge in by_case[key, 300]["graph"]["edges"]:
                (x, y), (u, v) = [pos[cs] for cs in edge["pair"]]
                svg.append(f'<path d="M{x} {y}L{u} {v}" stroke="#db601d" stroke-width="6"/>')
            for a in aircraft:
                cs = a["callsign"]
                x, y = pos[cs]
                color = colors[a["altitude_ft"]]
                svg.append(
                    f'<circle cx="{x}" cy="{y}" r="13" fill="{color}"/><text x="{x}" y="{y + 4}" font-size="12" fill="white">{cs[1:]}</text>'
                )
    path.write_text(chr(10).join(svg + ["</svg>"]) + chr(10))


def audit(folder: Path, out: Path) -> None:
    paths = sorted(folder.glob("*.json"))
    require({p.stem for p in paths} == {k for k, _, _ in designs()}, "Missing or extra treatment")
    horizontal = None
    for key, block, shape in designs():
        raw = json.loads((folder / f"{key}.json").read_text())
        require(raw == scenario(block, shape), f"{key}: design drift")
        vertical = Counter(
            (a["altitude_ft"], a.get("vertical_rate_fpm", 0), a.get("target_altitude_ft")) for a in raw["aircraft"]
        )
        require(vertical == {(3050, 1200, 8050): 3, (6000, 0, None): 3, (10000, 0, None): 4}, f"{key}: vertical mix")
        for ac in raw["aircraft"]:
            for k in ("altitude_ft", "vertical_rate_fpm", "target_altitude_ft"):
                ac.pop(k, None)
        if horizontal is None:
            horizontal = raw
        require(raw == horizontal, f"{key}: nonvertical input drift")
    export(paths, list(HORIZONS), out)
    profiles = json.loads((out / "profiles.json").read_text())
    by_case = {(p["scenario"], p["config"]["lookahead_sec"]): p for p in profiles}
    require(len(profiles) == len(by_case) == len(paths) * len(HORIZONS), "Incomplete profile set")
    for key, _, shape in designs():
        for h in HORIZONS:
            check_graph(by_case[key, h], shape)
    check_controls(profiles)
    diagram(folder, by_case, out / "graphs.svg")
    rows = [witness(path) for path in paths]
    with (out / "feasibility.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"Validated {len(paths)} designs, {len(profiles)} workload profiles and {len(rows)} safe witnesses.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generate", type=Path, help="Create a fresh fixture directory before auditing")
    parser.add_argument("--output-dir", required=True, type=Path, help="New analysis directory")
    args = parser.parse_args()
    if args.generate:
        generate(args.generate)
    audit(args.generate or CASES, args.output_dir)


if __name__ == "__main__":
    main()
