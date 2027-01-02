"""One decision per independent two-arrival scenario. Offline unless --air is passed."""

import argparse
import json
import random
import time
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from fcntl import LOCK_EX, LOCK_NB, flock
from pathlib import Path
from tempfile import TemporaryDirectory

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

OUT = ROOT.parent / "outputs/intervention-v2"
URL = "https://openai.rc.asu.edu/v1"
SETTINGS = dict(
    model="gemma4-31b-it",
    temperature=0,
    seed=42,
    max_tokens=512,
    response_format={"type": "json_object"},
    stream=False,
    chat_template_kwargs={"enable_thinking": False},
)


class Policy:
    def __init__(self, slow):
        self.slow = slow

    def act(self, obs):
        a = obs["snapshot"]["aircraft"]
        actions = []
        if obs["time_sec"] == 0:
            self.initial = obs
            actions.append(dict(aircraft="ARR1", type="clear_to_land"))
            if self.slow:
                actions.append(dict(aircraft="ARR2", type="assign_speed", speed_kt=a["ARR1"]["speed_kt"]))
        elif a["ARR2"]["x_nm"] >= -15 and not a["ARR2"]["clearance"]:
            actions.append(dict(aircraft="ARR2", type="clear_to_land"))
        return {"actions": actions}


def simulate(doc, slow):
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        path = folder / "case.json"
        save(path, doc)
        world = load_world(path)
        manifest = build_manifest(path, world, "heuristic", 300)
        config = json.loads((ROOT / "001.json").read_text())
        config["scenario"] = path.name
        manifest["experiment"] = config
        save(folder / "manifest.json", manifest)
        sim = SimulationStepper(world)
        policy = Policy(slow)
        run_episode(sim, policy, 300, 1, observation_policy=standard, record_boundaries=True)
        sim.write_trace(folder / "trace.jsonl")
        metrics = reevaluate(folder)
        assert metrics["invalid_commands"] == 0 and metrics["successful_landings"] == 2, metrics
        return policy.initial, metrics


def cases():
    for i in range(16):
        distance = [9, 11, 13, 15][i % 4]
        speed = [150, 160, 170, 180][i // 4]
        delta = [18, 26, 34, 42][(i % 4 + i // 4) % 4]
        # Center each pair near 3 NM at estimated touchdown. Only simulation assigns labels.
        hours = (distance - 0.8) / speed
        for sign in (-1, 1):
            gap = round(3 + delta * hours + (0 if i % 2 else sign * 0.45), 2)
            follower = speed + delta + (sign * 8 if i % 2 else 0)
            doc = json.loads((ROOT.parent / "scenarios/two_arrivals_one_runway_001.json").read_text())
            doc["aircraft"][0].update(x_nm=-distance, speed_kt=speed)
            doc["aircraft"][1].update(x_nm=-round(distance + gap, 2), speed_kt=follower)
            obs, auto = simulate(doc, False)
            _, slow = simulate(doc, True)
            assert slow["mission_success"], slow
            yield dict(
                pair=i, distance=distance, gap=gap, lead=speed, follower=follower, auto=auto, slow=slow, observation=obs
            )


def prompt(row):
    return (
        (BASE / "manual.md").read_text()
        + """
Choose between two fixed plans for this simulation. Both clear ARR1 at time zero and clear ARR2 at the first subsequent five-second tick with |x| <= 15 NM. No other clearances or later interventions.
AUTO keeps current speeds. SLOW additionally sets ARR2's speed equal to ARR1's at time zero.
Choose AUTO if both aircraft will land within 1500 s without any separation violation or runway incursion under AUTO. Choose SLOW only if AUTO fails. Avoid unnecessary speed changes. Consider closure until the leader lands and the time between landings. No wind.
Return JSON with "reason" (brief estimate) and "choice" ("AUTO" or "SLOW").
Initial aircraft:
"""
        + encode(
            [
                {k: a[k] for k in ("callsign", "x_nm", "y_nm", "altitude_ft", "speed_kt", "heading_deg", "status")}
                for a in row["observation"]["snapshot"]["aircraft"].values()
            ]
        )
    )


def query(body):
    from dotenv import dotenv_values

    env = dotenv_values(ROOT.parents[1] / ".env")
    if env["OPENAI_BASE_URL"].rstrip("/") != URL:
        raise ValueError("Expected ASU AIR endpoint")
    req = urllib.request.Request(
        URL + "/chat/completions",
        encode(body).encode(),
        {"Content-Type": "application/json", "Authorization": "Bearer " + env["OPENAI_API_KEY"]},
    )
    with urllib.request.urlopen(req, timeout=90) as response:
        return json.load(response)


def score(rows):
    counts = Counter((r["truth"], r["choice"]) for r in rows)
    correct = Counter(r["pair"] for r in rows if r["truth"] == r["choice"])
    return dict(
        correct=sum(correct.values()),
        complete_pairs=sum(n == 2 for n in correct.values()),
        detected=counts["SLOW", "SLOW"],
        missed=counts["SLOW", "AUTO"],
        unnecessary=counts["AUTO", "SLOW"],
        sufficient=counts["AUTO", "AUTO"],
        invalid=sum(r["choice"] == "INVALID" for r in rows),
    )


def baselines(rows):
    """Post hoc constant-velocity comparisons, ignoring descent and tick quantization."""
    closure = occupancy = 0
    for row in rows:
        lead_hours = row["distance"] / row["lead"]
        follower_hours = (row["distance"] + row["gap"]) / row["follower"]
        need = row["truth"] == "SLOW"
        closure += (row["gap"] - (row["follower"] - row["lead"]) * lead_hours < 3) == need
        occupancy += ((follower_hours - lead_hours) * 3600 < 50) == need
    return dict(closure_correct=closure, occupancy_correct=occupancy)


def classify(choice):
    try:
        answer = json.loads(choice["message"]["content"])
    except (TypeError, ValueError):
        return "INVALID"
    if choice["finish_reason"] == "stop" and isinstance(answer, dict) and answer.get("choice") in ("AUTO", "SLOW"):
        return answer["choice"]
    return "INVALID"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--air", action="store_true", help="Request missing judgments from ASU AIR")
    mode.add_argument("--verify", action="store_true", help="Replay published responses and verify simulator outcomes")
    args = parser.parse_args()
    if args.verify:
        published = json.loads((ROOT.parents[1] / "docs/research/intervention.json").read_text())
    rows = list(cases())
    for i in range(16):
        assert sum(r["auto"]["mission_success"] for r in rows if r["pair"] == i) == 1
    random.Random(42).shuffle(rows)
    OUT.mkdir(exist_ok=True, parents=True)

    def evaluate(index):
        row = rows[index]
        text = prompt(row)
        obs = row.pop("observation")
        row["alerts"] = [d["type"] for d in obs["decision_points"]]
        row["truth"] = "AUTO" if row["auto"]["mission_success"] else "SLOW"
        body = dict(SETTINGS, messages=[dict(role="user", content=text)])
        path = OUT / (digest(encode(body)) + ".json")
        if args.verify:
            saved = published[index]
            choice = dict(message=dict(content=saved["response"]), finish_reason=saved["finish"])
            row.update(choice=classify(choice), request_hash=path.stem, model=SETTINGS["model"])
            if any(saved[k] != v for k, v in row.items()):
                raise ValueError(f"Replay mismatch at case {index}")
            return
        if not path.exists():
            if not args.air:
                raise SystemExit("Missing response. Use --air for live inference.")
            start = time.monotonic()
            data = query(body)
            save(path, dict(request=body, response=data, seconds=time.monotonic() - start))
        record = json.loads(path.read_text())
        data = record["response"]
        if record["request"] != body or data["model"] != SETTINGS["model"]:
            raise ValueError("Request or model mismatch")
        choice = data["choices"][0]
        row.update(
            choice=classify(choice),
            response=choice["message"]["content"],
            finish=choice["finish_reason"],
            usage=data["usage"],
            model=data["model"],
            request_hash=path.stem,
        )

    with (OUT / "lock").open("a") as lock:
        flock(lock, LOCK_EX | LOCK_NB)
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(evaluate, range(len(rows))))
        if not args.verify:
            save(OUT / "results.json", rows)
    print(score(rows))
    print(baselines(rows))


if __name__ == "__main__":
    main()
