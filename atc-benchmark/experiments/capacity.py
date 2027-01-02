"""Construct matched starting geometries and validate each with a simulator trajectory."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import campaign as c

LOADS = json.loads((c.ROOT / "005_capacity/gate.json").read_text())["workloads"]


GEOMETRIES = {"tight": 3.5, "wide": 5, "staggered": 4}


def stream(count, geometry=None):
    config = json.loads((c.ROOT / "001.json").read_text())
    doc = json.loads((c.ROOT / config["scenario"]).read_text())
    follower = doc["aircraft"][1]
    for i in range(3, count + 1):
        doc["aircraft"].append(dict(follower, callsign=f"ARR{i}", x_nm=follower["x_nm"] - 4 * (i - 2)))
    if geometry is not None:
        for index, ac in enumerate(doc["aircraft"][1:], 1):
            ac["x_nm"] = doc["aircraft"][0]["x_nm"] - GEOMETRIES[geometry] * index
            if geometry == "staggered":
                ac["y_nm"] = 1.5 if index % 2 else -1.5
    return doc


class EqualSpeed:
    def act(self, observation):
        snapshot = observation["snapshot"]
        available = not snapshot["airport"]["runway_occupied_by"]
        actions = []
        for cs, ac in snapshot["aircraft"].items():
            if ac["status"] == "landed" or ac["clearance"]:
                continue
            if ac["speed_kt"] != 170:
                actions.append(dict(aircraft=cs, type="assign_speed", speed_kt=170))
            elif available and abs(ac["x_nm"]) <= 15:
                actions.append(dict(aircraft=cs, type="clear_to_land"))
                available = False
        return {"actions": actions}


def validate(doc):
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        scenario = folder / "stream.json"
        c.save(scenario, doc)
        world = c.load_world(scenario)
        config = json.loads((c.ROOT / "001.json").read_text())
        config.update(scenario=scenario.name, experiment_id="experiment_005")
        config["evaluation"]["arrival_count"] = len(doc["aircraft"])
        ticks = config["simulation"]["max_duration_seconds"] // world.tick_sec
        manifest = c.build_manifest(scenario, world, "heuristic", ticks)
        c.save(folder / "manifest.json", dict(manifest, experiment=config))
        stepper = c.SimulationStepper(world)
        c.run_episode(stepper, EqualSpeed(), ticks, 1, observation_policy=c.standard, record_boundaries=True)
        stepper.write_trace(folder / "trace.jsonl")
        metrics = c.reevaluate(folder)
        if not metrics["mission_success"] or metrics["invalid_commands"]:
            raise c.Stop(f"Feasibility unresolved: {metrics}")
        return metrics


if __name__ == "__main__":
    for count in LOADS:
        print(count, validate(stream(count)))
