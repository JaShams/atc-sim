"""Rebuild aggregate from completed episodes and the local request journal."""

import json
from collections import Counter
from math import hypot
from statistics import median

from campaign import OUT, digest, ledger, reevaluate, save


def usage(records):
    times = [r["seconds"] for r in records]
    return dict(
        requests=len(records),
        statuses=dict(Counter(r["status"] for r in records)),
        finish=dict(Counter(r.get("finish") for r in records)),
        input=sum(r.get("input", 0) for r in records),
        output=sum(r.get("output", 0) for r in records),
        peak_input=max((r.get("input", 0) for r in records), default=None),
        seconds=round(sum(times), 3),
        median_seconds=round(median(times), 3) if times else None,
    )


def diagnostics(rows, metrics):
    previous = {}
    trends = {}
    targets = {}
    reversals = Counter()
    invalid = Counter()
    kinds = Counter()
    landed = {}
    around = {}
    repeats = opportunities = empty = malformed = 0
    first_loss = bound = first_prediction = response = first_rejection = None
    observed_predictions = 0
    opposite_headings = no_intervention = 0
    clearances = {}
    for row in rows:
        t = row["time"]
        for cs, a in row["end_state"]["aircraft"].items():
            if a["status"] == "landed":
                landed.setdefault(cs, t + 5)
            elif bound is None:
                remaining = 1500 - t - 5
                # Necessary conditions in calm air, ignoring turns, other traffic and clearance.
                if (
                    hypot(max(0, abs(a["x_nm"]) - 1.5), max(0, abs(a["y_nm"]) - 1.5)) > remaining * 280 / 3600
                    or a["altitude_ft"] - 300 > remaining * 25
                ):
                    bound = remaining
        if row["conflicts"] and first_loss is None:
            first_loss = t
        if row["observation"] and row["predicted_conflicts"]:
            observed_predictions += 1
            if first_prediction is None:
                first_prediction = t
        for sub in row["submissions"]:
            no_intervention += not any(a.get("type") != "no_op" for a in sub["actions"])
            malformed += bool(sub["malformed"])
            if sub["rejected"] and first_rejection is None:
                first_rejection = t
            invalid.update(r["reason"] for r in sub["rejected"])
            empty += not sub["actions"] and not sub["malformed"]
            for a in sub["actions"]:
                cs = a.get("aircraft")
                if a.get("type") == "no_op" or not isinstance(cs, str):
                    continue
                if cs in previous:
                    opportunities += 1
                    repeats += previous[cs] == a
                previous[cs] = a
        for cmd in row["executed_commands"]:
            a = cmd["action"]
            kind = a["type"]
            kinds[kind] += 1
            if kind == "no_op":
                continue
            if first_prediction is not None and response is None:
                response = t - first_prediction
            cs = a["aircraft"]
            if kind == "go_around":
                around[cs] = t
            if kind == "clear_to_land":
                clearances.setdefault(cs, t)
            field = {"assign_heading": "heading", "assign_speed": "speed_kt", "assign_altitude": "altitude_ft"}.get(
                kind
            )
            if field:
                key = (cs, field)
                change = a[field] - targets.get(key, a[field])
                if field == "heading":
                    change = (change + 180) % 360 - 180
                    opposite_headings += change == -180
                if change:
                    reversals[field] += int(change * trends.get(key, 0) < 0)
                    trends[key] = change
                targets[key] = a[field]
    return dict(
        landed_at=landed,
        first_clearance=clearances,
        last_go_around=around,
        opposite_heading_changes=opposite_headings,
        no_intervention_fraction=no_intervention / metrics["agent_invocations"],
        unrecovered_go_arounds=sorted(around.keys() - landed.keys()),
        executed=dict(kinds),
        rejections=dict(invalid),
        first_rejection=first_rejection,
        empty_fraction=empty / metrics["agent_invocations"],
        malformed=malformed,
        repeats=repeats,
        duplicate_rate=repeats / opportunities if opportunities else None,
        reversals=dict(reversals),
        first_loss=first_loss,
        first_prediction=first_prediction,
        predictions_seen=observed_predictions,
        seconds_to_next_command=response,
        remaining_at_kinematic_failure=bound,
        commands_per_landing=metrics["total_commands"] / len(landed) if landed else None,
    )


def main():
    requests = ledger()
    aggregate = dict(compute=usage(requests), episodes={})
    for base in (OUT.parent / "verification/experiment_001", OUT):
        for p in sorted(base.glob("*/metrics.json")):
            folder = p.parent
            manifest = json.loads((folder / "manifest.json").read_text())
            name = folder.name if base == OUT else "baseline-" + manifest["agent_name"]
            metrics = reevaluate(folder)
            if metrics != json.loads(p.read_text()):
                raise ValueError(name)
            trace = (folder / "trace.jsonl").read_text()
            rows = [json.loads(line) for line in trace.splitlines()]
            records = [r for r in requests if r["cell"] == name]
            if (
                manifest["agent_name"] == "llm"
                and sum("response" in r for r in records) != metrics["agent_invocations"]
            ):
                raise ValueError("Missing responses")
            if (
                "briefing_sha256" in manifest
                and digest((folder / "briefing.txt").read_text()) != manifest["briefing_sha256"]
            ):
                raise ValueError("Briefing drift")
            episode = dict(
                metrics=metrics,
                analysis=diagnostics(rows, metrics),
                compute=usage(records),
                scenario=manifest["scenario_hash"],
                briefing=manifest.get("briefing_sha256"),
                trace=digest(trace),
            )
            if name in aggregate["episodes"] and episode != aggregate["episodes"][name]:
                raise ValueError("Different repeats: " + name)
            aggregate["episodes"][name] = episode
            print(name, metrics["successful_landings"], metrics["separation_incidents"], episode["compute"]["seconds"])
    save(OUT / "aggregate.json", aggregate)
    print(aggregate["compute"])


if __name__ == "__main__":
    main()
