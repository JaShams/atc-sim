"""Post hoc check of Gemma's first speed command with the original clearance policy."""

import json
from collections import Counter

from autonomous import DOCS, OUT, SimulationStepper, load_world, reevaluate, run_episode, save, standard
from intervention import Policy


class FirstSpeed(Policy):
    def __init__(self, command):
        super().__init__(False)
        self.t, self.action = command

    def act(self, obs):
        actions = super().act(obs)["actions"]
        if obs["time_sec"] == self.t:
            assert self.action["aircraft"] == "ARR2"
            actions = [a for a in actions if a["aircraft"] != "ARR2"]
            actions.append(self.action)
        return {"actions": actions}


def main():
    counts = Counter()
    for row in json.loads((DOCS / "autonomous.json").read_text()):
        commands = [(t, a) for t, a in row["executed"] if a["type"] == "assign_speed"]
        if not commands:
            continue
        folder = OUT / f"{row['index']:02}"
        trial = folder / "speed"
        trial.mkdir(exist_ok=True)
        save(trial / "manifest.json", json.loads((folder / "manifest.json").read_text()))
        sim = SimulationStepper(load_world(folder / "scenario.json"))
        run_episode(sim, FirstSpeed(commands[0]), 300, 1, observation_policy=standard, record_boundaries=True)
        sim.write_trace(trial / "trace.jsonl")
        metrics = reevaluate(trial)
        assert not metrics["invalid_commands"]
        save(trial / "metrics.json", metrics)
        counts[row["baseline"], row["metrics"]["mission_success"], metrics["mission_success"]] += 1
    print("Baseline, autonomous success, assisted success", counts)


if __name__ == "__main__":
    main()
