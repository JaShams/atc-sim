"""Replay the DeepSeek capacity pairs and rebuild their offline comparison."""

import json
from collections import Counter

import campaign as c
import capacity
from analyze import diagnostics, usage
from audit import replay

BASE = c.ROOT.parent / "outputs/air-deepseek-v1/deepseek-v4-1-flash/capacity"


def read_case(n, geometry):
    case = f"load{n}" + (f"_{geometry}" if geometry else "")
    c.OUT = BASE / case
    folder = c.OUT / f"{case}-5-0"
    manifest = json.loads((folder / "manifest.json").read_text())
    baseline = json.loads((BASE / f"load{n}/load{n}-5-0/manifest.json").read_text())
    for key in ("agent_config", "briefing_sha256", "history", "rules_config", "tick_sec", "max_ticks"):
        if manifest[key] != baseline[key]:
            raise ValueError(f"{case}: changed {key}")
    config = manifest["experiment"]
    if dict(config, scenario=f"load{n}.json") != baseline["experiment"]:
        raise ValueError(f"{case}: changed experiment settings")
    doc = capacity.stream(n, geometry)
    if json.loads((folder / config["scenario"]).read_text()) != doc:
        raise ValueError(f"{case}: unexpected geometry")
    replay(folder)
    metrics = c.reevaluate(folder)
    if metrics != json.loads((folder / "metrics.json").read_text()):
        raise ValueError(f"{case}: inconsistent scores")
    rows = [json.loads(line) for line in (folder / "trace.jsonl").read_text().splitlines()]
    pairs = Counter(item["conflict_pair_id"] for row in rows for item in row["conflicts"])
    return dict(
        metrics=metrics,
        diagnostics=diagnostics(rows, metrics),
        conflict_ticks_by_pair=dict(pairs),
        usage=usage(c.ledger()),
        feasibility=capacity.validate(doc),
        scenario_hash=manifest["scenario_hash"],
    )


if __name__ == "__main__":
    report = {
        geometry or "original": {str(n): read_case(n, geometry) for n in (5, 6)}
        for geometry in (None, *capacity.GEOMETRIES)
    }
    c.save(c.ROOT.parents[1] / "docs/research/air_geometries.json", report)
