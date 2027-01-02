# Trace scoring for experiment 005. Keep the archived two-arrival evaluator unchanged.
from .evaluation import _Safety
from .simulator.models import TERMINAL_STATUSES, Aircraft, AirportState, RulesConfig, Weather, WorldState


def evaluate_capacity(
    rows: list[dict], *, rules: dict, tick_sec: int, max_duration_seconds: int, arrival_count: int
) -> dict:
    """arrival_completion_v1, using only recorded truth and the saved experiment settings."""
    if not rows or "initial_state" not in rows[0] or "terminal" not in rows[-1]:
        raise ValueError("Experiment trace requires both initial and terminal states")
    initial = rows[0]["initial_state"]
    expected = {
        cs
        for cs, ac in initial["aircraft"].items()
        if ac["role"] == "arrival" and ac["status"] not in TERMINAL_STATUSES
    }
    if len(initial["aircraft"]) != arrival_count or len(expected) != arrival_count or initial["time_sec"] != 0:
        count = "two" if arrival_count == 2 else str(arrival_count)
        raise ValueError(f"Expected {count} designated arrivals at time zero")
    safety = _Safety()
    thresholds = RulesConfig(**rules)

    def sample(state: dict) -> None:
        # Rehydrate data only. No engine, command execution or inference.
        safety.observe(
            WorldState(
                time_sec=state["time_sec"],
                tick_sec=tick_sec,
                rules=thresholds,
                airport=AirportState(**state["airport"]),
                weather=Weather(**state["weather"]),
                aircraft={cs: Aircraft(**ac) for cs, ac in state["aircraft"].items()},
            )
        )

    sample(initial)
    calls = commands = invalid = 0
    for index, row in enumerate(rows):
        start = index * tick_sec
        if (
            row["tick_id"] != index
            or row["time"] != start
            or row["state"]["time_sec"] != start
            or row["end_state"]["time_sec"] != start + tick_sec
        ):
            raise ValueError("Non-contiguous experiment trace")
        sample(row["state"])
        if safety.pairs:
            safety.seconds += tick_sec
        sample(row["end_state"])
        safety.incursions += sum(e["type"] == "runway_incursion" for e in row["triggered_events"])
        calls += int(row["observation"] is not None)
        for submission in row["submissions"]:
            rejected = sum(item["reason"] != "agent_exception" for item in submission["rejected"])
            invalid += rejected
            commands += len(submission["enqueued"]) + rejected

    terminal = rows[-1]["terminal"]
    final = terminal["state"]
    if final != rows[-1]["end_state"] or terminal["ticks"] != len(rows):
        raise ValueError("Inconsistent terminal state")
    elapsed = final["time_sec"]
    landed = sum(final["aircraft"][cs]["status"] == "landed" for cs in expected)
    return {
        "expected_arrivals": len(expected),
        "successful_landings": landed,
        "incomplete_arrivals": len(expected) - landed,
        "separation_incidents": safety.incidents,
        "violation_seconds": safety.seconds,
        "min_horizontal_nm": safety.min_h,
        "min_vertical_ft": safety.min_v,
        "runway_incursions": safety.incursions,
        "invalid_commands": invalid,
        "total_commands": commands,
        "agent_invocations": calls,
        "elapsed_seconds": elapsed,
        "completion_seconds": elapsed if landed == len(expected) else None,
        "termination_reason": terminal["reason"],
        "mission_success": (
            landed == len(expected)
            and not safety.incidents
            and not safety.incursions
            and elapsed <= max_duration_seconds
            and terminal["reason"] == "completed"
        ),
    }
