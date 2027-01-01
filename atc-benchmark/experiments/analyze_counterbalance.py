"""Summarize Experiment D by paired comparisons, keeping the two blocks separate."""

import argparse
import csv
from collections import defaultdict
from pathlib import Path
from statistics import mean, median, pvariance

import counterbalance as d
import topology as b
import topology_outcomes as c

PRIOR = c.PROFILES.parents[2] / "topology-outcomes/data"
FACTORS = ("angle", "order", "labels")
METRICS = (
    "completed",
    "failed",
    "outstanding",
    "timeout",
    "elapsed_sec",
    "incidents",
    "pair_sec",
    "violation_sec",
    "calls",
    "issued",
    "executed",
    "invalid",
    "no_ops",
    "repeated",
)
CONTRASTS = (("hub", "chain"), ("chain", "pairs"))


def read(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def checked(path, folded):
    rows = read(path)
    expected = [(job, agent) for job in d.design(folded) for agent in d.controllers(job, folded)]
    b.require(len(rows) == len(expected), "Incomplete panel")
    profiles = c.profiles()
    hashes: dict[tuple, str] = {}
    for row, (job, agent) in zip(rows, expected, strict=True):
        for k in FACTORS + METRICS:
            row[k] = int(row[k])
        b.require(
            agent == row["controller"] and all(row[k] == v for k, v in job.items()), "Unexpected or duplicate cell"
        )
        key = tuple(job.values())
        digest = row["variant_sha256"]
        if key not in hashes:
            world, _ = d.variant(
                b.CASES / (job["scenario"] + ".json"), job["angle"], job["order"], job["labels"], folded
            )
            hashes[key] = d.variant_digest(world, profiles[job["scenario"]])
        b.require(hashes[key] == digest, "Mismatched variant hash")
        b.require(
            row["completed"] + row["failed"] + row["outstanding"] == 10
            and float(row["completion"]) == row["completed"] / 10
            and row["elapsed_sec"] == 5 * row["calls"] <= 900,
            "Inconsistent v1 outcome",
        )
    b.require(len(set(hashes.values())) == len(hashes), "Duplicate variant")
    if not folded:
        verify_prior(rows)
    return rows


def verify_prior(rows):
    # C's primary and its reverse-order diagnostic were both rerun in D.
    cells = {(r["scenario"], r["controller"], r["order"]): r for r in rows if r["angle"] == r["labels"] == 0}
    for old in read(PRIOR / "primary.csv") + read(PRIOR / "sensitivity.csv"):
        if old.get("order") == "original":
            continue
        key = (old["scenario"], old["controller"], 5 if old.get("order") == "reversed" else 0)
        b.require(all(int(old[m]) == cells[key][m] for m in METRICS), f"Experiment C mismatch: {key}")


def groups(rows, keys):
    result = defaultdict(list)
    for row in rows:
        result[tuple(row[k] for k in keys)].append(row)
    return result


def panels(main, folded):
    yield "common", [r for r in main if r["labels"] in d.CORE]
    yield "expanded", [r for r in main if r["controller"] == "heuristic-v1"]
    yield "folded", folded


def summarize(main, folded):
    means, contrasts, sensitivity = [], [], []
    for panel, rows in panels(main, folded):
        for (agent, block), runs in groups(rows, ("controller", "block")).items():
            base = dict(panel=panel, controller=agent, block=block)
            for (shape,), treatment in groups(runs, ("shape",)).items():
                means.append(
                    dict(**base, shape=shape, n=len(treatment), **{m: mean(r[m] for r in treatment) for m in METRICS})
                )
            # Hold the other two factors and the topology constant.
            for factor in FACTORS:
                sets = groups(runs, ["shape"] + [f for f in FACTORS if f != factor])
                for m in METRICS:
                    spans = []
                    for matched in sets.values():
                        values = [r[m] for r in matched]
                        spans.append(max(values) - min(values))
                    sensitivity.append(
                        dict(
                            **base,
                            factor=factor,
                            metric=m,
                            sets=len(spans),
                            changed=sum(x > 0 for x in spans),
                            mean_range=mean(spans),
                            max_range=max(spans),
                        )
                    )
            pairs = [{r["shape"]: r for r in g} for g in groups(runs, FACTORS).values()]
            for left, right in CONTRASTS:
                for m in METRICS:
                    diffs = [p[left][m] - p[right][m] for p in pairs]
                    contrasts.append(
                        dict(
                            **base,
                            contrast=f"{left} minus {right}",
                            metric=m,
                            n=len(diffs),
                            mean=mean(diffs),
                            median=median(diffs),
                            minimum=min(diffs),
                            maximum=max(diffs),
                            negative=sum(x < 0 for x in diffs),
                            zero=diffs.count(0),
                            positive=sum(x > 0 for x in diffs),
                        )
                    )
    return means, contrasts, sensitivity


def heterogeneity(main, folded):
    """Finite-grid variance of paired hub-minus-chain exposure, in squared pair-seconds."""
    for panel, rows in panels(main, folded):
        for (agent, block), runs in groups(rows, ("controller", "block")).items():
            by_cell = groups(runs, FACTORS)
            differences = []
            for factors, cell in by_cell.items():
                values = {r["shape"]: r["pair_sec"] for r in cell}
                differences.append(
                    dict(zip(FACTORS, factors, strict=True)) | {"delta": values["hub"] - values["chain"]}
                )
            total = pvariance(r["delta"] for r in differences)
            # Orthogonal marginal effects because every combination has equal weight.
            parts = {}
            for factor in FACTORS:
                margins = groups(differences, [factor])
                parts[factor] = pvariance(mean(r["delta"] for r in g) for g in margins.values())
            interactions = total - sum(parts.values())
            b.require(interactions >= -1e-8, "Unbalanced decomposition")
            yield dict(
                panel=panel, controller=agent, block=block, variance=total, **parts, interactions=max(0, interactions)
            )


def grid(rows, block):
    subset = [r for r in rows if r["block"] == block and r["controller"] == "heuristic-v1"]
    result = {}
    for key, cells in groups(subset, ("angle", "order")).items():
        by_shape = groups(cells, ("shape",))
        hub, chain = [mean(r["pair_sec"] for r in by_shape[shape,]) for shape in ("hub", "chain")]
        result[key] = hub - chain
    return result


def figure(main, folded, path):
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 552" font-family="sans-serif" font-size="14" fill="#183347" text-anchor="middle">',
        '<rect width="960" height="552" fill="#fff"/>',
    ]

    def label(x, y, s, size=14):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}">{s}</text>')

    label(480, 30, "Heuristic v1   /   hub minus chain, separation pair-seconds", 21)
    label(480, 56, "Teal = less exposure on hub   ·   orange = more   ·   columns = roster order ID", 15)
    for col, block in enumerate(b.BLOCKS):
        x0 = 82 + col * 459
        label(x0 + 188, 92, block.replace("_", " ").title(), 17)
        for layout, (runs, title) in enumerate(
            ((main, "Original layout · 10 labelings"), (folded, "Folded layout · 2 labelings"))
        ):
            y0 = 154 + layout * 210
            label(x0 + 188, y0 - 37, title)
            for order in range(10):
                label(x0 + order * 39 + 18, y0 - 9, order)
            vals = grid(runs, block)
            for i, angle in enumerate(d.ANGLES):
                y = y0 + i * 36
                label(x0 - 30, y + 22, f"{angle}°")
                for order in range(10):
                    value = vals[angle, order]
                    color = "#18958b" if value < 0 else "#f08c42" if value > 0 else "#dbe2ea"
                    weight = min(0.85, 0.25 + abs(value) / 500)
                    x = x0 + order * 39
                    svg.append(
                        f'<rect x="{x}" y="{y}" width="37" height="34" rx="3" fill="{color}" opacity="{weight:.3f}"/>'
                    )
                    label(x + 18, y + 21, f"{value:g}", 11)
    label(
        480,
        536,
        "Each cell averages callsign assignments at one rotation and roster order. Zero means equal average exposure.",
        13,
    )
    path.write_text("\n".join(svg + ["</svg>"]) + "\n")


def analyze(main_path, folded_path, out):
    main = checked(main_path, False)
    folded = checked(folded_path, True)
    out.mkdir(parents=True, exist_ok=False)
    for name, rows in zip(("means", "contrasts", "sensitivity"), summarize(main, folded), strict=True):
        c.write(out / f"{name}.csv", rows)
    c.write(out / "heterogeneity.csv", list(heterogeneity(main, folded)))
    figure(main, folded, out / "hub-chain.svg")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("main", type=Path)
    parser.add_argument("folded", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    analyze(args.main, args.folded, args.output)
