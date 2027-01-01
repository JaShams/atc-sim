"""Export workload profiles to a new directory."""

import argparse
import csv
import json
from pathlib import Path

from atc_benchmark.workload import characterize


def flatten(profile: dict) -> dict:
    row = {}
    for key, value in profile.items():
        if key in {"graph", "limitations", "terminal_aircraft"}:
            continue
        if isinstance(value, dict):
            row.update({f"{key}.{k}": v for k, v in flatten(value).items()})
        else:
            row[key] = value
    return row


def export(paths: list[Path], horizons: list[int], output: Path) -> None:
    profiles = [characterize(path, h) for h in sorted(set(horizons)) for path in sorted(paths)]
    if not profiles:
        raise ValueError("No scenarios")
    rows = [flatten(p) for p in profiles]
    types = sorted({k for r in rows for k in r if k.startswith("intrinsic.scheduled.by_type.")})
    for row in rows:
        for k in types:
            row.setdefault(k, 0)
    output.mkdir(parents=True, exist_ok=False)
    (output / "profiles.json").write_text(json.dumps(profiles, sort_keys=True, indent=2, allow_nan=False) + "\n")
    with (output / "profiles.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=sorted(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", type=Path)
    parser.add_argument(
        "--lookahead-sec", type=int, action="append", help="Repeat for sensitivity analysis (default 300)"
    )
    parser.add_argument("--output-dir", type=Path, default=Path("outputs/workloads"))
    args = parser.parse_args()
    path = args.scenario
    export(list(path.glob("*.json")) if path.is_dir() else [path], args.lookahead_sec or [300], args.output_dir)


if __name__ == "__main__":
    main()
