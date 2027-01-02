"""Post hoc attribution check. No generated commands, only recorded executed clearances."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from campaign import OUT, ROOT, SimulationStepper, load_world, reevaluate, run_episode, save, standard


class Clearances:
    def __init__(self, rows):
        self.commands = {
            r["time"]: [c["action"] for c in r["executed_commands"] if c["action"]["type"] == "clear_to_land"]
            for r in rows
        }

    def act(self, observation):
        return {"actions": self.commands.get(observation["time_sec"], [])}


def compare(folder):
    manifest = json.loads((folder / "manifest.json").read_text())
    config = manifest["experiment"]
    path = folder / config["scenario"]
    if not path.is_file():
        path = ROOT / config["scenario"]
    rows = [json.loads(line) for line in (folder / "trace.jsonl").read_text().splitlines()]
    stepper = SimulationStepper(load_world(path))
    run_episode(
        stepper,
        Clearances(rows),
        manifest["max_ticks"],
        config["runtime"]["interval_seconds"] // 5,
        observation_policy=standard,
        record_boundaries=True,
    )
    with TemporaryDirectory() as tmp:
        out = Path(tmp)
        save(out / "manifest.json", manifest)
        stepper.write_trace(out / "trace.jsonl")
        m = reevaluate(out)

    def positions(trace):
        return [
            [(cs, a["x_nm"], a["y_nm"], a["altitude_ft"]) for cs, a in r["end_state"]["aircraft"].items()]
            for r in trace
        ]

    return dict(
        same_positions=positions(rows) == positions(stepper.tick_records),
        success=m["mission_success"],
        landed=m["successful_landings"],
        seconds=m["elapsed_seconds"],
        separation_seconds=m["violation_seconds"],
        incursions=m["runway_incursions"],
        invalid=m["invalid_commands"],
    )


if __name__ == "__main__":
    checks = {p.parent.name: compare(p.parent) for p in sorted(OUT.glob("*-5-*/metrics.json"))}
    save(OUT / "clearance_check.json", checks)
    for name, check in checks.items():
        print(name, check)
