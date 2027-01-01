"""Build Experiment A tables from workload_v1 and Phase 0 evaluation v1."""

import argparse
import csv
import json
from collections import Counter, defaultdict
from html import escape
from pathlib import Path
from statistics import correlation

FEATURES = (
    "aircraft",
    "queue_length",
    "occupied",
    "restricted_zones",
    "disruptions",
    "edges",
    "density",
    "largest_component",
    "initial_pairs",
    "future_pairs",
    "pair_seconds",
)
OUTCOMES = (
    "completion",
    "failed",
    "outstanding",
    "timeout",
    "incidents",
    "violation_pair_sec",
    "emergency_fraction",
    "invalid",
    "issued",
    "completion_sec",
)


def outcome(score):
    manifest, ev = score["run_manifest"], score["evaluation"]
    if (
        ev["version"] != 1
        or manifest["git_dirty"] is not False
        or not manifest["git_commit"]
    ):
        raise ValueError("Require evaluation v1 and a clean controller revision")
    mission, safety, control = ev["mission"], ev["safety"], ev["control"]
    n = mission["eligible_at_start"] + mission["eligible_introduced"]
    done = mission["completed"]
    if done + mission["failed"] + mission["outstanding"] != n:
        raise ValueError("Invalid objective denominator")
    emergencies = safety["emergencies"]
    landed = sum(e["outcome"] == "landed" for e in emergencies.values())
    ticks = manifest["interval_ticks"]
    return dict(
        scenario=Path(manifest["scenario_file"]).stem,
        scenario_hash=manifest["scenario_hash"],
        evaluation_version=1,
        controller=manifest["agent_name"],
        revision=manifest["git_commit"],
        config=json.dumps(manifest["agent_config"], sort_keys=True),
        schedule="trigger"
        if ticks is None
        else "every tick"
        if ticks == 1
        else f"every {ticks} ticks",
        tick_sec=manifest["tick_sec"],
        budget_ticks=manifest["max_ticks"],
        completed=done,
        completion=done / n if n else None,
        failed=mission["failed"],
        outstanding=mission["outstanding"],
        timeout=int(mission["timeout"]),
        incidents=safety["separation_incidents"],
        violation_pair_sec=safety["violation_pair_seconds"],
        emergencies=len(emergencies),
        emergency_landings=landed,
        emergency_fraction=landed / len(emergencies) if emergencies else None,
        invalid=control["invalid"],
        issued=control["issued"],
        completion_sec=mission["elapsed_seconds"] if n and done == n else None,
    )


def write_csv(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def ranks(values):
    counts = Counter(values)
    lookup = {}
    offset = 0
    for value in sorted(counts):
        lookup[value] = offset + (counts[value] + 1) / 2
        offset += counts[value]
    return [lookup[v] for v in values]


def spearman(rows, x, y):
    pairs = [(r[x], r[y]) for r in rows if r[x] is not None and r[y] is not None]
    n = len(pairs)
    if n < 3:
        return n, None
    a, b = zip(*pairs, strict=True)
    if min(len(set(a)), len(set(b))) < 2:
        return n, None
    return n, round(correlation(ranks(a), ranks(b)), 4)


def features(profile):
    i = profile["intrinsic"]
    return {
        k: v
        for k, v in (i | i["scheduled"] | profile["rollout"]).items()
        if k in FEATURES
    }


def join(profiles, rows):
    groups = defaultdict(dict)
    for row in rows:
        name = row["scenario"]
        p = profiles[name]
        if (
            int(row["evaluation_version"]) != 1
            or p["scenario_hash"] != row["scenario_hash"]
            or int(row["tick_sec"]) != p["config"]["tick_sec"]
        ):
            raise ValueError(f"Incompatible evaluation for {name}")
        key = tuple(
            str(row[k])
            for k in (
                "controller",
                "config",
                "revision",
                "schedule",
                "tick_sec",
                "budget_ticks",
            )
        )
        if name in groups[key]:
            raise ValueError(f"Repeated scenario in comparison stratum: {name}")
        groups[key][name] = features(p) | {
            k: float(row[k]) if row[k] not in ("", None) else None for k in OUTCOMES
        }
    return groups


def timeline(path, primary):
    spans = [
        (name, edge, ep)
        for name, p in sorted(primary.items())
        for edge in p["graph"]["edges"]
        for ep in edge["episodes"]
    ]
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 980 {100 + 40 * len(spans)}" font-family="sans-serif" font-size="14" fill="#163450">',
        '<rect width="100%" height="100%" fill="#f8fafc"/>',
        '<text x="14" y="23">No-command exposure in seconds · orange starts at initialization · dot marks an open episode</text>',
    ]
    for t in range(0, 301, 30):
        x = 350 + 2 * t
        svg.append(f'<text x="{x}" y="54" text-anchor="middle">{t}</text>')
        svg.append(f'<path d="M{x} 62v{40 * len(spans)}" stroke="#d3dee9"/>')
    for i, (name, edge, ep) in enumerate(spans):
        y = 82 + 40 * i
        start = ep["start_sec"]
        color = "#b94c19" if start == 0 else "#086a75"
        svg.append(f'<text x="14" y="{y + 5}">{escape(name)}</text>')
        svg.append(
            f'<path d="M{350 + 2 * start} {y}h{2 * ep["observed_sec"]}" stroke="{color}" stroke-width="12"><title>{escape(str(edge["pair"]))}</title></path>'
        )
        if ep["end_sec"] is None:
            svg.append(
                f'<circle cx="{350 + 2 * (start + ep["observed_sec"])}" cy="{y}" r="8" fill="{color}"/>'
            )
    path.write_text(chr(10).join(svg + ["</svg>"]) + chr(10))


def chart(path, groups):
    # Area represents multiplicity so exact ties remain visible.
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 {90 + 215 * len(groups)}" font-family="sans-serif" font-size="14" fill="#172d44">',
        '<rect width="100%" height="100%" fill="#f8fafc"/>',
    ]

    def label(x, y, s):
        svg.append(f'<text x="{x}" y="{y}" text-anchor="middle">{escape(s)}</text>')

    axes = ["aircraft", "edges", "queue_length"]
    label(
        450, 24, "Objective completion by workload   /   circle area counts scenarios"
    )
    for j, axis in enumerate(axes):
        label(150 + 300 * j, 52, axis.replace("_", " ").title())
    for i, (group, data) in enumerate(sorted(groups.items())):
        y = 110 + 215 * i
        label(450, y - 22, f"Group {i + 1}   ·   {group[0]}   ·   {group[3]}")
        for j, axis in enumerate(axes):
            values = sorted({r[axis] for g in groups.values() for r in g.values()})
            x = 65 + j * 300
            for v in (0, 0.5, 1):
                t = y + 120 * (1 - v)
                label(x - 35, t + 5, f"{v:.0%}")
                svg.append(f'<path d="M{x - 10} {t}h220" stroke="#cbd5e1"/>')
            for k, value in enumerate(values):
                cx = x + 200 * k / max(1, len(values) - 1)
                label(cx, y + 155, str(value))
                counts = Counter(
                    r["completion"]
                    for r in data.values()
                    if r[axis] == value and r["completion"] is not None
                )
                for fraction, n in sorted(counts.items()):
                    cy = y + 120 * (1 - fraction)
                    svg.append(
                        f'<circle cx="{cx}" cy="{cy}" r="{7 * n**0.5:.2f}" fill="#086a75"><title>{fraction:.1%}, n={n}</title></circle>'
                    )
                    svg.append(
                        f'<text x="{cx}" y="{cy + 4}" text-anchor="middle" fill="white" font-size="11">{n}</text>'
                    )
    path.write_text("\n".join(svg + ["</svg>"]) + "\n")


def table(lines, headers, rows):
    lines.extend(["", " | ".join(headers), " | ".join(["---"] * len(headers))])
    for row in rows:
        lines.append(" | ".join("—" if v is None else str(v) for v in row))
    lines.append("")


def report(profiles, rows, out):
    primary = {}
    horizons = defaultdict(list)
    for p in profiles:
        h = p["config"]["lookahead_sec"]
        if (
            p["schema_version"] != "workload_v1"
            or p["config"]["policy"] != "no_commands"
        ):
            raise ValueError("Expected workload_v1 no_commands")
        horizons[h].append(p)
        if h == 300:
            primary[p["scenario"]] = p
    if not primary or not rows:
        raise ValueError("Need 300 s profiles and evaluation rows")
    for samples in horizons.values():
        if (
            len(samples) != len(primary)
            or {p["scenario"] for p in samples} != set(primary)
            or any(
                p[k] != primary[p["scenario"]][k]
                for p in samples
                for k in ("scenario_hash", "simulator_sha256")
            )
        ):
            raise ValueError("Unmatched horizon cohorts")
    groups = join(primary, rows)
    out.mkdir(parents=True, exist_ok=False)
    write_csv(out / "outcomes.csv", rows)
    write_csv(
        out / "joined_300s.csv",
        [
            row
            | {
                "workload." + k: v
                for k, v in features(primary[row["scenario"]]).items()
            }
            for row in rows
        ],
    )
    timeline(out / "exposure.svg", primary)
    lines = [
        "# Experiment A · measured tables",
        "",
        "## Inventory at 300 s",
        "",
        "N includes ground traffic. L/T count pending fresh operations. Q is queue length. Busy describes the active slot. Event times are scheduled. First includes inherited pairs. Dashes indicate unavailable values.",
    ]
    inventory = []
    for name, p in sorted(primary.items()):
        a, b = p["intrinsic"], p["rollout"]
        s = a["scheduled"]
        event = ", ".join(s["by_type"])
        first = min(
            (ep["start_sec"] for e in p["graph"]["edges"] for ep in e["episodes"]),
            default=None,
        )
        inventory.append(
            [
                name,
                a["aircraft"],
                a["airborne"],
                f"{a['landing_demand']}/{a['takeoff_demand']}",
                a["queue_length"],
                int(a["occupied"]),
                event or "none",
                s["first_disruption_sec"],
                a["restricted_zones"],
                b["edges"],
                round(b["density"], 3) if b["density"] is not None else None,
                b["largest_component"],
                first,
                b["pair_seconds"],
            ]
        )
    table(
        lines,
        "Scenario N Air L/T Q Busy Event At(s) Zones Edges Density Largest First(s) Pair-s".split(),
        inventory,
    )
    lines += [
        "![Sampled conflict episodes](exposure.svg)",
        "",
        "## Sensitivity",
        "",
        "Sums across fixtures. Open counts episodes still active at the final sample.",
    ]
    keys = [
        "initial_pairs",
        "future_pairs",
        "edges",
        "episodes",
        "open_episodes",
        "pair_seconds",
        "truncated",
    ]
    table(
        lines,
        ["Requested s", *keys],
        [
            [h, *[sum(p["rollout"][k] for p in ps) for k in keys]]
            for h, ps in sorted(horizons.items())
        ],
    )
    lines += [
        "## Feature ranks",
        "",
        "Upper and lower triangles use the same scenarios. See correlations.csv for sample counts.",
    ]
    correlations = []

    def measure(group, data, x, y):
        n, r = spearman(data, x, y)
        correlations.append(dict(group=group, x=x, y=y, n=n, rho=r))
        return r

    cohort = list(map(features, primary.values()))
    table(
        lines,
        ["Feature", *FEATURES],
        [
            [x, *[measure("workloads", cohort, x, y) for y in FEATURES]]
            for x in FEATURES
        ],
    )
    lines += ["## Evaluation v1", "", "![Grouped completion scatter](completion.svg)"]
    for i, (key, data) in enumerate(sorted(groups.items()), 1):
        name, config, revision, schedule, tick, budget = key
        lines += [
            f"### Group {i} · {name}",
            "",
            f"{config} at {revision}, {schedule}, {tick} s/tick, limit {budget} ticks. {len(data)} scenarios.",
            "",
            "Spearman ρ with completion, timeout, incidents and commands. See correlations.csv for all endpoints.",
        ]
        table(
            lines,
            ["Feature", "Completion", "Timeout", "Incidents", "Issued"],
            [
                [
                    x,
                    *[
                        measure(i, list(data.values()), x, y)
                        for y in ("completion", "timeout", "incidents", "issued")
                    ],
                ]
                for x in FEATURES
            ],
        )
        for x in FEATURES:
            for y in set(OUTCOMES) - {"completion", "timeout", "incidents", "issued"}:
                measure(i, list(data.values()), x, y)
    write_csv(
        out / "correlations.csv",
        sorted(correlations, key=lambda r: (str(r["group"]), r["x"], r["y"])),
    )
    chart(out / "completion.svg", groups)
    (out / "tables.md").write_text("\n".join(lines))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profiles", type=Path)
    parser.add_argument("output", type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--batch", type=Path)
    source.add_argument("--outcomes", type=Path)
    args = parser.parse_args()
    if args.batch:
        rows = [
            outcome(json.loads(f.read_text()))
            for f in sorted(args.batch.glob("*/scores/*.json"))
        ]
    else:
        with args.outcomes.open() as stream:
            rows = list(csv.DictReader(stream))
    report(json.loads(args.profiles.read_text()), rows, args.output)


if __name__ == "__main__":
    main()
