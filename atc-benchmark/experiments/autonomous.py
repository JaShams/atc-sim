"""Gemma closed-loop control on the published intervention grid."""

import argparse
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from fcntl import LOCK_EX, LOCK_NB, flock

from campaign import (
    BASE,
    ROOT,
    SimulationStepper,
    build_manifest,
    digest,
    encode,
    load_world,
    reevaluate,
    run_episode,
    save,
    standard,
)
from clearance_check import compare
from intervention import SETTINGS, query

OUT = ROOT.parent / "outputs/autonomous-v1"
DOCS = ROOT.parents[1] / "docs/research"
LIMIT = 8
GUIDE = (BASE / "interface.md").read_text().splitlines()
PROMPT = (
    (BASE / "manual.md").read_text()
    + (BASE / "mission.md").read_text().format(count=2, runway="09", deadline=1500)
    + """
You are the only controller. Issue actual commands now. Avoid unnecessary commands. No wind.
Respond with only a JSON object with keys actions and next_sec. actions is an array of command objects (empty if none), each with aircraft (callsign), type and applicable fields below. At most one per aircraft.
next_sec is the absolute simulation time for your next observation and decision, a later multiple of 5, or null to finish issuing commands. You have at most eight decisions including the initial one. Simulation continues after your last decision. No automatic callbacks. Prior submissions may have been rejected. Check the current state.
"""
    + "\n".join(GUIDE[-2:])
    + "\n"
)


class Stop(BaseException):
    pass


class Controller:
    def __init__(self, folder, live, replay):
        self.folder = folder
        self.live = live
        self.replay = replay
        self.calls = []
        self.next = 0

    def act(self, obs):
        t = obs["time_sec"]
        if t != self.next or len(self.calls) >= LIMIT:
            return {"actions": []}
        try:
            return self.decide(obs, t)
        except Exception as e:
            raise Stop(str(e)) from e

    def decide(self, obs, t):
        state = dict(
            time_sec=t,
            decisions_left=LIMIT - len(self.calls),
            airport=obs["snapshot"]["airport"],
            aircraft=obs["snapshot"]["aircraft"],
            alerts=obs["decision_points"],
            previous=[(r["time"], r["content"]) for r in self.calls],
        )
        body = dict(SETTINGS, messages=[dict(role="user", content=PROMPT + encode(state))])
        key = digest(encode(body))
        path = self.folder / f"call-{len(self.calls)}.json"
        if self.replay is not None:
            rec = self.replay[len(self.calls)]
        else:
            if not path.exists():
                if not self.live:
                    raise ValueError("Missing response")
                data = query(body)
                choice = data["choices"][0]
                save(
                    path,
                    dict(
                        time=t,
                        hash=key,
                        model=data["model"],
                        content=choice["message"]["content"],
                        finish=choice["finish_reason"],
                        usage=data["usage"],
                    ),
                )
            rec = json.loads(path.read_text())
        if (rec["hash"], rec["model"], rec["time"]) != (key, SETTINGS["model"], t):
            raise ValueError("Request mismatch")
        self.calls.append(rec)
        try:
            obj = json.loads(rec["content"]) if rec["finish"] == "stop" else {}
        except (ValueError, TypeError):
            obj = {}
        nxt = obj.get("next_sec", t + 5) if isinstance(obj, dict) else t + 5
        self.next = nxt if nxt is None or (type(nxt) is int and nxt > t and nxt % 5 == 0) else t + 5
        return obj


def scenario(row):
    doc = json.loads((ROOT.parent / "scenarios/two_arrivals_one_runway_001.json").read_text())
    doc["aircraft"][0].update(x_nm=-row["distance"], speed_kt=row["lead"])
    doc["aircraft"][1].update(x_nm=-round(row["distance"] + row["gap"], 2), speed_kt=row["follower"])
    return doc


def episode(index, row, live, expected):
    folder = OUT / f"{index:02}"
    folder.mkdir(exist_ok=True)
    path = folder / "scenario.json"
    save(path, scenario(row))
    world = load_world(path)
    manifest = build_manifest(path, world, "llm", 300)
    config = json.loads((ROOT / "001.json").read_text())
    config["scenario"] = path.name
    config["participant"]["type"] = "llm"
    manifest.update(experiment=config, agent_config=SETTINGS)
    save(folder / "manifest.json", manifest)
    sim = SimulationStepper(world)
    agent = Controller(folder, live, None if expected is None else expected["calls"])
    run_episode(sim, agent, 300, 1, observation_policy=standard, record_boundaries=True)
    sim.write_trace(folder / "trace.jsonl")
    m = reevaluate(folder)
    save(folder / "metrics.json", m)
    actions = [[r["time"], c["action"]] for r in sim.tick_records for c in r["executed_commands"]]
    rejected = [[r["time"], a] for r in sim.tick_records for a in r["invalid_actions"]]
    if any(r["agent_exception"] for r in sim.tick_records):
        raise ValueError(f"Agent exception in episode {index}")
    result = dict(
        index=index,
        pair=row["pair"],
        baseline=row["truth"],
        calls=agent.calls,
        executed=actions,
        rejected=rejected,
        metrics=m,
        clearances=compare(folder),
    )
    if expected is not None and result != expected:
        raise ValueError(f"Replay mismatch {index}")
    return result


def summary(results):
    counts = Counter()
    for r in results:
        m = r["metrics"]
        counts["cases"] += 1
        counts["calls"] += len(r["calls"])
        counts["at_limit"] += len(r["calls"]) == LIMIT
        counts["success"] += m["mission_success"]
        counts["both_landed"] += m["successful_landings"] == 2
        counts["separation"] += bool(m["separation_incidents"])
        counts["incursion"] += bool(m["runway_incursions"])
        counts["invalid"] += m["invalid_commands"]
        counts["maneuver"] += any(a["type"] not in ("clear_to_land", "no_op") for _, a in r["executed"])
        counts["clearances_fail_after_success"] += m["mission_success"] and not r["clearances"]["success"]
    return dict(counts)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    modes = p.add_mutually_exclusive_group()
    modes.add_argument("--air", action="store_true")
    modes.add_argument("--verify", action="store_true")
    args = p.parse_args()
    rows = json.loads((DOCS / "intervention.json").read_text())
    expected = json.loads((DOCS / "autonomous.json").read_text()) if args.verify else [None] * 32
    assert len(rows) == len(expected) == 32
    OUT.mkdir(exist_ok=True, parents=True)
    with (OUT / "lock").open("a") as lock:
        flock(lock, LOCK_EX | LOCK_NB)
        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(lambda i: episode(i, rows[i], args.air, expected[i]), range(32)))
        save(OUT / "results.json", results)
        for label in ("SLOW", "AUTO"):
            print(label, summary([r for r in results if r["baseline"] == label]))


if __name__ == "__main__":
    main()
