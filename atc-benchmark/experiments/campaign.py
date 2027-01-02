"""WSL-only local pilots. Run from atc-benchmark."""

import argparse
import fcntl
import hashlib
import json
import signal
import time
import urllib.error
import urllib.request
from collections import deque
from pathlib import Path

from atc_benchmark.agents.base import extract_actions
from atc_benchmark.agents.reference_agent import ReferenceAgent
from atc_benchmark.environment import standard
from atc_benchmark.runner.experiment import reevaluate
from atc_benchmark.runner.run_scenario import build_manifest
from atc_benchmark.runtime import run_episode
from atc_benchmark.simulator.engine import SimulationStepper, load_world

ROOT = Path(__file__).resolve().parent
BASE = ROOT / "001_individual_competence"
OUT = ROOT.parent / "outputs/individual-v1"
API = "http://127.0.0.1:11434/api/"
MODEL = json.loads((BASE / "model.json").read_text())
TIMEOUT = 90


def encode(obj):
    return json.dumps(obj, separators=(",", ":"), allow_nan=False)


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


def save(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    tmp.replace(path)


def briefing(config, world):
    mission = (
        (BASE / "mission.md")
        .read_text()
        .format(
            count=len(world.aircraft),
            runway=world.airport.active_runway,
            deadline=config["simulation"]["max_duration_seconds"],
        )
    )
    guide = (BASE / "interface.md").read_text().replace("{interval}", str(config["runtime"]["interval_seconds"]))
    return "\n".join([(BASE / "manual.md").read_text(), mission, guide])


def request(route, payload=None):
    data = None if payload is None else encode(payload).encode()
    with urllib.request.urlopen(
        urllib.request.Request(API + route, data, {"Content-Type": "application/json"}), timeout=TIMEOUT
    ) as r:
        return json.load(r)


class Stop(BaseException):
    """Bypass the runtime's ordinary agent exception handler."""


def ledger():
    return [json.loads(p.read_text()) for p in sorted((OUT / "requests").glob("*.json"))]


class Local:
    def __init__(self, folder, text, history):
        self.folder = folder
        self.text = text
        self.history = deque(maxlen=history)
        self.bad = 0
        self.records = ledger()
        self.cache = {r["t"]: r for r in self.records if r["cell"] == folder.name and "response" in r}

    def generate(self, prompt, t):
        key = digest(prompt)
        if t in self.cache:
            if self.cache[t]["hash"] != key:
                raise Stop("checkpoint mismatch")
            return self.cache[t]["response"]
        payload = {k: v for k, v in MODEL.items() if k != "digest"}
        payload.update(prompt=prompt, truncate=False)
        for attempt in range(2):
            if len(self.records) >= 10000 or sum(r["seconds"] for r in self.records) + TIMEOUT > 43200:
                raise Stop("budget reserve")
            row = dict(cell=self.folder.name, t=t, hash=key, seconds=TIMEOUT, status="interrupted")
            path = OUT / "requests" / f"{len(self.records):05}.json"
            save(path, row)
            self.records.append(row)
            start = time.monotonic()
            retry = False
            try:
                signal.alarm(TIMEOUT)
                result = request("generate", payload)
                if result["model"] != MODEL["model"] or not result["done"]:
                    raise Stop("unexpected backend response")
                row.update(
                    input=result["prompt_eval_count"],
                    output=result["eval_count"],
                    finish=result.get("done_reason"),
                    status="ok",
                )
                if row["input"] + row["output"] >= MODEL["options"]["num_ctx"]:
                    row["status"] = "context_limit"
                    raise Stop("context limit")
                row["response"] = result["response"]
                return row["response"]
            except urllib.error.HTTPError as e:
                row["status"] = str(e.code)
                retry = e.code in (502, 503, 504)
            except (OSError, TimeoutError) as e:
                row["status"] = type(e).__name__
                retry = True
            except (KeyError, ValueError, TypeError):
                row["status"] = "backend_format"
            finally:
                signal.alarm(0)
                row["seconds"] = time.monotonic() - start
                save(path, row)
                if len(self.records) % 25 == 0 or self.folder.name == "calibration":
                    print(len(self.records), row, flush=True)
            if not retry or attempt:
                raise Stop(row["status"])
            time.sleep(2)

    def act(self, observation):
        try:
            prompt = self.text
            if self.history:
                prompt += (
                    "Previous observations and submitted actions, oldest first:\n" + encode(list(self.history)) + "\n"
                )
            prompt += "Observation:\n" + encode(observation)
            raw = self.generate(prompt, observation["time_sec"])
            try:
                answer = json.loads(raw)
                encode(answer)
            except (ValueError, RecursionError):
                answer = {}
            actions, malformed = extract_actions(answer)
            self.bad = self.bad + 1 if malformed else 0
            if self.bad >= 8:
                raise Stop("eight consecutive malformed responses")
            self.history.append(dict(observation=observation, actions=actions))
            return answer
        except Exception as e:
            raise Stop(type(e).__name__) from e


def run(case="dev", interval=5, history=0, mode="model", *, scenario_doc=None):
    name = f"{case}-{interval}-{history}" if mode == "model" else mode + "-" + case
    if mode == "calibration":
        name = mode
    folder = OUT / name
    folder.mkdir(exist_ok=True)
    config = json.loads((ROOT / "001.json").read_text())
    original = (ROOT / config["scenario"]).resolve()
    scenario = original
    if scenario_doc is not None:
        scenario = folder / (case + ".json")
        save(scenario, scenario_doc)
        config.update(scenario=scenario.name, experiment_id="experiment_005")
        config["evaluation"]["arrival_count"] = len(scenario_doc["aircraft"])
    elif case != "dev":
        doc = json.loads(original.read_text())
        cs, field, value = heldout()[case]
        next(a for a in doc["aircraft"] if a["callsign"] == cs)[field] = value
        scenario = folder / (case + ".json")
        save(scenario, doc)
        config["scenario"] = scenario.name
    world = load_world(scenario)
    config["runtime"]["interval_seconds"] = interval
    agent = "reference" if mode == "reference" else "llm"
    config["participant"]["type"] = agent
    text = briefing(config, world)
    ticks = config["simulation"]["max_duration_seconds"] // world.tick_sec
    manifest = build_manifest(scenario, world, agent, ticks)
    manifest.update(experiment=config, briefing_version=1, briefing_sha256=digest(text), history=history, mode=mode)
    if agent == "llm":
        manifest["agent_config"] = MODEL
    path = folder / "manifest.json"
    if path.exists():
        old = json.loads(path.read_text())
        if any(
            old[k] != manifest[k] for k in ("experiment", "scenario_hash", "briefing_sha256", "history", "agent_config")
        ):
            raise Stop("configuration changed")
    else:
        save(path, manifest)
    (folder / "briefing.txt").write_text(text)
    if (folder / "metrics.json").exists():
        return reevaluate(folder)
    stepper = SimulationStepper(world)
    participant = ReferenceAgent() if agent == "reference" else Local(folder, text, history)
    if mode == "calibration":
        ticks = 3
    try:
        run_episode(
            stepper, participant, ticks, interval // world.tick_sec, observation_policy=standard, record_boundaries=True
        )
    finally:
        stepper.write_trace(folder / "trace.jsonl")
    metrics = reevaluate(folder)
    save(folder / "metrics.json", metrics)
    print(name, metrics, flush=True)
    return metrics


def heldout():
    return json.loads((ROOT / "004_generalization/heldout.json").read_text())


def timeout(*_):
    raise TimeoutError


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["verify", "calibration", "pilot", "frequency", "memory", "transfer"])
    stage = parser.parse_args().stage
    (OUT / "requests").mkdir(parents=True, exist_ok=True)
    lock = (OUT / "lock").open("w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    signal.signal(signal.SIGALRM, timeout)
    if stage == "verify":
        for case in ["dev", *heldout()]:
            if not run(case, mode="reference")["mission_success"]:
                raise Stop("feasibility unresolved")
        return
    tags = request("tags")["models"]
    if not any(m["name"] == MODEL["model"] and m["digest"] == MODEL["digest"] for m in tags):
        raise Stop("model mismatch")
    if stage == "calibration":
        run(mode="calibration")
        return
    if not (OUT / "calibration/metrics.json").exists():
        raise Stop("calibrate first")
    if stage == "pilot":
        run()
        return
    if not (OUT / "dev-5-0/metrics.json").exists():
        raise Stop("finish pilot first")
    if stage == "frequency":
        for i in json.loads((ROOT / "002_observation_frequency/intervals.json").read_text()):
            run(interval=i)
    if stage == "memory":
        for h in json.loads((ROOT / "003_memory/history.json").read_text()):
            run(history=h)
    if stage == "transfer":
        for case in heldout():
            if run(case, mode="reference")["mission_success"]:
                for h in (0, 1):
                    run(case, history=h)


if __name__ == "__main__":
    try:
        main()
    except Stop as e:
        raise SystemExit(str(e)) from None
