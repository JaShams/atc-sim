"""Replay saved Ollama text without network access and check every prompt and transition."""

import json

from campaign import OUT, ROOT, Local, SimulationStepper, digest, load_world, run_episode, standard


class Offline(Local):
    def generate(self, prompt, t):
        if t not in self.cache or digest(prompt) != self.cache[t]["hash"]:
            raise ValueError(f"missing or different prompt at {t}")
        return self.cache[t]["response"]


def replay(folder):
    m = json.loads((folder / "manifest.json").read_text())
    config = m["experiment"]
    path = folder / config["scenario"]
    if not path.is_file():
        path = ROOT / config["scenario"]
    world = load_world(path)
    stepper = SimulationStepper(world)
    participant = Offline(folder, (folder / "briefing.txt").read_text(), m["history"])
    ticks = 3 if m["mode"] == "calibration" else m["max_ticks"]
    run_episode(
        stepper,
        participant,
        ticks,
        config["runtime"]["interval_seconds"] // world.tick_sec,
        observation_policy=standard,
        record_boundaries=True,
    )
    with (folder / "trace.jsonl").open() as stream:
        for record, line in zip(stepper.tick_records, stream, strict=True):
            if json.loads(line) != stepper.record_to_event(record):
                raise ValueError((folder.name, record["time"]))
    print(folder.name, len(stepper.tick_records), "ticks verified")


if __name__ == "__main__":
    for p in sorted(OUT.glob("*/metrics.json")):
        if not p.parent.name.startswith("reference-"):
            replay(p.parent)
