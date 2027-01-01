"""Raw, unweighted measurements from simulation truth. See docs/research/METRICS.md."""

from __future__ import annotations

from collections import Counter
from itertools import combinations

from .simulator.conflict_detection import (
    CONFLICT_RELEVANT_STATUSES,
    detect_conflicts,
    horizontal_distance_nm,
    point_in_polygon,
)
from .simulator.models import TERMINAL_STATUSES, Aircraft, AirportState, RulesConfig, Weather, WorldState


def _outcome(ac: Aircraft) -> str:
    if ac.status == "terminal_failure":
        return "failed"
    if (ac.role == "arrival" and ac.status == "landed") or (ac.role == "departure" and ac.handed_off):
        return "completed"
    return "failed" if ac.status in TERMINAL_STATUSES else "outstanding"


class _Safety:
    def __init__(self) -> None:
        self.pairs: set[tuple[str, ...]] = set()
        self.inside: set[tuple[str, str]] = set()
        self.incidents = 0
        self.pair_seconds = 0
        self.seconds = 0
        self.min_h: float | None = None
        self.min_v: float | None = None
        self.max_h_deficit: float | None = None
        self.max_v_deficit: float | None = None
        self.incursions = 0
        self.zone_entries = 0

    def observe(self, world: WorldState) -> None:
        # All pairs, including safe traffic outside the detector's spatial gate.
        active = (a for a in world.aircraft.values() if a.status in CONFLICT_RELEVANT_STATUSES)
        for a, b in combinations(active, 2):
            h = horizontal_distance_nm(a, b)
            v = abs(a.altitude_ft - b.altitude_ft)
            self.min_h = h if self.min_h is None else min(self.min_h, h)
            self.min_v = v if self.min_v is None else min(self.min_v, v)

        conflicts = detect_conflicts(world)
        current = {tuple(sorted(c["aircraft"])) for c in conflicts}
        self.incidents += len(current - self.pairs)
        self.pairs = current
        for c in conflicts:
            self.max_h_deficit = max(self.max_h_deficit or 0, c["required_horizontal_nm"] - c["horizontal_nm"])
            self.max_v_deficit = max(self.max_v_deficit or 0, world.rules.min_vertical_ft - c["vertical_ft"])

        # The legacy event stream suppresses re-entry into a previously visited zone.
        inside = {
            (ac.callsign, zone["id"])
            for zone in world.rules.restricted_zones
            for ac in world.aircraft.values()
            if point_in_polygon(ac.x_nm, ac.y_nm, zone["vertices"])
        }
        self.zone_entries += len(inside - self.inside)
        self.inside = inside

    def result(self, world: WorldState) -> dict:
        return {
            "separation_incidents": self.incidents,
            "violation_pair_seconds": self.pair_seconds,
            "violation_seconds": self.seconds,
            "min_horizontal_nm": self.min_h,
            "min_vertical_ft": self.min_v,
            "max_horizontal_deficit_nm": self.max_h_deficit,
            "max_vertical_deficit_ft": self.max_v_deficit,
            "runway_incursions": self.incursions,
            "restricted_zone_violations": self.zone_entries,
            "emergencies": {
                ac.callsign: {
                    "subtype": ac.emergency_subtype or "generic",
                    "outcome": ac.status if ac.status in TERMINAL_STATUSES else "outstanding",
                }
                for ac in world.aircraft.values() if ac.emergency
            },
        }


def evaluate_arrivals(rows: list[dict], *, rules: dict, tick_sec: int, max_duration_seconds: int) -> dict:
    """arrival_completion_v1, using only recorded truth and the saved experiment settings."""
    if not rows or "initial_state" not in rows[0] or "terminal" not in rows[-1]:
        raise ValueError("Experiment trace requires both initial and terminal states")
    initial = rows[0]["initial_state"]
    expected = {
        cs for cs, ac in initial["aircraft"].items()
        if ac["role"] == "arrival" and ac["status"] not in TERMINAL_STATUSES
    }
    if len(initial["aircraft"]) != 2 or len(expected) != 2 or initial["time_sec"] != 0:
        raise ValueError("Expected two designated arrivals at time zero")
    safety = _Safety()
    thresholds = RulesConfig(**rules)

    def sample(state: dict) -> None:
        # Rehydrate data only. No engine, command execution or inference.
        safety.observe(WorldState(
            time_sec=state["time_sec"], tick_sec=tick_sec, rules=thresholds,
            airport=AirportState(**state["airport"]), weather=Weather(**state["weather"]),
            aircraft={cs: Aircraft(**ac) for cs, ac in state["aircraft"].items()},
        ))

    sample(initial)
    calls = commands = invalid = 0
    for index, row in enumerate(rows):
        start = index * tick_sec
        if (row["tick_id"] != index or row["time"] != start or row["state"]["time_sec"] != start
                or row["end_state"]["time_sec"] != start + tick_sec):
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
            landed == len(expected) and not safety.incidents and not safety.incursions
            and elapsed <= max_duration_seconds and terminal["reason"] == "completed"
        ),
    }


class Evaluator:
    """Observe one episode. The evaluator never mutates the world or invokes an agent."""

    def __init__(self, world: WorldState) -> None:
        self.start = world.time_sec
        self.first_status: dict[str, str] = {}
        self.goals: dict[str, str] = {}
        self._register(world)
        self.initial = len(self.first_status)
        self.eligible = len(self.goals)
        self.safety = _Safety()
        self.safety.observe(world)
        self.issued = self.invalid = self.executed = self.cancelled = 0
        self.exceptions = self.malformed = self.no_ops = self.invocations = 0
        self.reasons: Counter[str] = Counter()
        self.previous: dict[str, dict] = {}
        self.repeats = self.go_arounds = 0
        self.wait_seconds = self.hold_seconds = 0
        self.landing_clearances: set[str] = set()
        self.takeoffs: set[str] = set()

    def _register(self, world: WorldState) -> None:
        for cs, ac in world.aircraft.items():
            if cs in self.first_status:
                continue
            self.first_status[cs] = ac.status
            if ac.status not in TERMINAL_STATUSES and not ac.handed_off:
                self.goals[cs] = "land" if ac.role == "arrival" else "handoff"

    def submit(self, actions: list[dict], invalid: list[dict], malformed: list[dict], *, invoked: bool = False) -> None:
        """The stepper includes normalization errors in its legacy invalid list."""
        self.invocations += int(invoked)
        self.issued += len(actions)
        self.invalid += len(invalid) - len(malformed)
        self.reasons.update(item["reason"] for item in invalid)
        self.exceptions += sum(item["reason"] == "agent_exception" for item in malformed)
        self.malformed += int(any(item["reason"] != "agent_exception" for item in malformed))
        for action in actions:
            if not isinstance(action, dict):
                continue
            cs = action.get("aircraft")
            if isinstance(cs, str) and action.get("type") != "no_op":
                if self.previous.get(cs) == action:
                    self.repeats += 1
                self.previous[cs] = action.copy()

    def cancel(self, count: int) -> None:
        self.cancelled += count

    def sample(self, world: WorldState, due_actions: list[dict]) -> None:
        """After executing commands, measure the start of the upcoming interval."""
        self._register(world)
        self.executed += len(due_actions)
        for action in due_actions:
            if action["type"] == "no_op":
                self.no_ops += 1
            elif action["type"] == "go_around":
                self.go_arounds += 1
            elif action["type"] == "clear_to_land":
                self.landing_clearances.add(action["aircraft"])

        self.safety.observe(world)
        self.safety.pair_seconds += len(self.safety.pairs) * world.tick_sec
        if self.safety.pairs:
            self.safety.seconds += world.tick_sec
        for ac in world.aircraft.values():
            if ac.status == "waiting_departure":
                self.wait_seconds += world.tick_sec
            elif ac.status == "holding":
                self.hold_seconds += world.tick_sec

    def advance(self, world: WorldState, events: list[dict]) -> None:
        """Observe the end boundary, including the final state, without charging another tick."""
        self._register(world)
        self.safety.incursions += sum(e["type"] == "runway_incursion" for e in events)
        self.safety.observe(world)
        for cs, ac in world.aircraft.items():
            if ac.role == "departure" and ac.takeoff_time_sec == world.time_sec and ac.status in {"airborne_departure", "exited_airspace"}:
                self.takeoffs.add(cs)

    def result(self, world: WorldState, termination_reason: str, pending: int) -> dict:
        aircraft = world.aircraft
        elapsed = world.time_sec - self.start
        objectives = {cs: {"goal": goal, "outcome": _outcome(aircraft[cs])} for cs, goal in self.goals.items()}
        outcomes = Counter(obj["outcome"] for obj in objectives.values())
        landings = {cs for cs, goal in self.goals.items() if goal == "land" and aircraft[cs].status == "landed"}
        departures = [aircraft[cs] for cs, goal in self.goals.items() if goal == "handoff"]
        takeoffs = {cs for cs in self.takeoffs if self.first_status[cs] == "waiting_departure"}
        operations = len(landings) + len(takeoffs)
        arrivals_with_delay = [
            max(0, ac.landing_time_sec - ac.ideal_landing_time_sec)
            for cs, ac in aircraft.items()
            if cs in landings and ac.landing_time_sec is not None and ac.ideal_landing_time_sec is not None
        ]
        departures_with_delay = [
            max(0, ac.takeoff_time_sec - ac.ideal_takeoff_time_sec)
            for cs, ac in aircraft.items()
            if cs in takeoffs and ac.takeoff_time_sec is not None and ac.ideal_takeoff_time_sec is not None
        ]
        return {
            "version": 1,
            "mission": {
                "eligible_at_start": self.eligible,
                "introduced": len(self.first_status) - self.initial,
                "eligible_introduced": len(self.goals) - self.eligible,
                "completed": outcomes["completed"],
                "outstanding": outcomes["outstanding"],
                "failed": outcomes["failed"],
                "objectives": objectives,
                "handoffs": sum(ac.handed_off for ac in departures),
                "missed_handoffs": sum(ac.status == "exited_airspace" and not ac.handed_off for ac in departures),
                "termination_reason": termination_reason,
                "timeout": termination_reason == "timeout",
                "elapsed_seconds": elapsed,
            },
            "safety": self.safety.result(world),
            "efficiency": {
                "landings": len(landings),
                "landings_without_clearance_command": len(landings - self.landing_clearances),
                "takeoffs": len(takeoffs),
                "passive_takeoffs": len(self.takeoffs - takeoffs),
                "completed_operations": operations,
                "throughput_ops_per_hour": operations * 3600 / elapsed if elapsed else None,
                "arrival_delay_seconds": sum(arrivals_with_delay) if arrivals_with_delay else None,
                "arrival_delay_samples": len(arrivals_with_delay),
                "departure_delay_seconds": sum(departures_with_delay) if departures_with_delay else None,
                "departure_delay_samples": len(departures_with_delay),
                "departure_wait_seconds": self.wait_seconds,
                "holding_seconds": self.hold_seconds,
                "go_arounds": self.go_arounds,
                "repeated_instructions": self.repeats,
            },
            "control": {
                "agent_invocations": self.invocations,
                "issued": self.issued,
                "invalid": self.invalid,
                "rejection_reasons": dict(self.reasons),
                "executed": self.executed,
                "no_ops": self.no_ops,
                "pending": pending,
                "cancelled": self.cancelled,
                "agent_exceptions": self.exceptions,
                "malformed_responses": self.malformed,
            },
        }
