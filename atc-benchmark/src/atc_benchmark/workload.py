"""Experiment A. Scenario facts and sampled no-command exposure only."""

from collections import Counter, deque
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from statistics import median

from .simulator.conflict_detection import CONFLICT_RELEVANT_STATUSES, detect_conflicts
from .simulator.engine import SimulationStepper, load_world, scenario_hash
from .simulator.models import TERMINAL_STATUSES, WorldState

Pair = tuple[str, str]
WINDOWS = (30, 60, 120, 300)
EMERGENCIES = {"emergency_declare", "engine_failure", "low_fuel_emergency"}


def intrinsic(world: WorldState) -> dict:
    airport, rules = world.airport, world.rules
    traffic = list(world.aircraft.values())
    active = [a for a in traffic if a.status not in TERMINAL_STATUSES]
    service = [a for a in active if not a.handed_off]
    land = sum(a.role == "arrival" for a in service)
    takeoff = sum(a.role == "departure" and a.status == "waiting_departure" for a in service)
    free = int(bool(airport.active_runway) and airport.runway_occupied_by is None)
    runways = {r["id"] for r in (airport.layout or {}).get("runways", [])}
    events = [e for e in world.events if not e.get("applied")]
    types = Counter(e["type"] for e in events)
    disruptive = [e for e in events if e["type"] in EMERGENCIES | {"wind_change"}]
    delay = rules.pilot_readback_delay_sec or {}
    return dict(
        aircraft=len(traffic),
        active=len(active),
        requiring_service=len(service),
        arrivals=sum(a.role == "arrival" for a in traffic),
        departures=sum(a.role == "departure" for a in traffic),
        airborne=sum(a.status in CONFLICT_RELEVANT_STATUSES - {"rolling"} for a in traffic),
        queued=sum(a.status == "waiting_departure" for a in traffic),
        scenario_horizon_sec=None,
        configured_runways=len(runways or {airport.runway_id}),
        available_runways=free,
        landing_demand=land,
        takeoff_demand=takeoff,
        queue_length=len(airport.departure_queue),
        occupied_by=airport.runway_occupied_by,
        occupied=airport.runway_occupied_by is not None,
        release_sec=airport.runway_occupied_until_sec,
        demand_per_available_runway=(land + takeoff) / free if free else None,
        offered_load=None,
        initial_emergencies=sum(a.emergency for a in traffic),
        restricted_zones=len(rules.restricted_zones or []),
        pilot_delay=max(delay.get("min", 0), delay.get("max", 0)) > 0,
        wind_speed_kt=world.weather.wind_speed_kt,
        wind_dir_deg=world.weather.wind_dir_deg,
        protection_nm=rules.runway_arrival_protection_nm,
        roll_sec=rules.takeoff_roll_sec,
        procedure_aircraft=sum(bool(a.waypoints) for a in traffic),
        scheduled=dict(
            events=len(events),
            by_type=dict(sorted(types.items())),
            emergencies=sum(types[k] for k in EMERGENCIES),
            disruptions=len(disruptive),
            first_disruption_sec=min((e["time_sec"] for e in disruptive), default=None),
            runway_assignments=sum(e["type"] == "wind_change" and "active_runway" in e for e in events),
            runway_closures=None,
            zone_changes=None,
            events_per_min=None,
        ),
    )


def topology(nodes: list[str], edges: list[Pair]) -> dict:
    neighbors: dict[str, set[str]] = {n: set() for n in nodes}
    for a, b in edges:
        neighbors[a].add(b)
        neighbors[b].add(a)
    unseen = set(nodes)
    sizes = []
    while unseen:
        stack = [unseen.pop()]
        size = 0
        while stack:
            size += 1
            for neighbor in neighbors[stack.pop()]:
                if neighbor in unseen:
                    unseen.remove(neighbor)
                    stack.append(neighbor)
        sizes.append(size)
    n, e = len(nodes), len(edges)
    largest = max(sizes, default=0)
    return dict(
        nodes=n,
        edges=e,
        isolated=sizes.count(1),
        density=2 * e / (n * (n - 1)) if n > 1 else None,
        average_degree=2 * e / n if n else None,
        maximum_degree=max(map(len, neighbors.values()), default=None),
        components=len(sizes),
        largest_component=largest,
        largest_fraction=largest / n if n else None,
        nontrivial_components=sum(s > 1 for s in sizes),
    )


def summarize(nodes: list[str], samples: list[tuple[int, set[Pair]]]) -> tuple[dict, dict]:
    """Samples include both endpoints. Last sample carries no interval weight."""
    ongoing: dict[Pair, dict] = {}
    histories: dict[Pair, list[dict]] = {}
    recent: deque[int] = deque()
    peak = episodes = 0
    for t, pairs in samples:
        while recent and recent[0] <= t - 60:
            recent.popleft()
        for pair in ongoing.keys() - pairs:
            ongoing.pop(pair)["end_sec"] = t
        for pair in pairs - ongoing.keys():
            recent.append(t)
            episodes += 1
            ongoing[pair] = dict(start_sec=t, end_sec=None)
            histories.setdefault(pair, []).append(ongoing[pair])
        peak = max(peak, len(recent))
    horizon = samples[-1][0]
    edges = []
    for pair, history in sorted(histories.items()):
        for episode in history:
            end = episode["end_sec"]
            episode["observed_sec"] = (horizon if end is None else end) - episode["start_sec"]
        edges.append(dict(pair=list(pair), episodes=history))
    first = [h[0]["start_sec"] for h in histories.values()]
    future = [t for t in first if t > 0]
    stats = topology(nodes, sorted(histories))
    stats.update(
        initial_pairs=first.count(0),
        future_pairs=len(future),
        first_future_sec=min(future, default=None),
        median_first_sec=median(first) if first else None,
        episodes=episodes,
        pair_seconds=sum(e["observed_sec"] for h in histories.values() for e in h),
        peak_simultaneous=max(len(p) for _, p in samples),
        peak_onsets_60s=peak,
        open_episodes=len(ongoing),
    )
    for w in WINDOWS:
        stats[f"future_within_{w}s"] = sum(t <= w for t in future) if horizon >= w else None
    return stats, dict(nodes=sorted(nodes), edges=edges)


def rollout(initial: WorldState, lookahead_sec: int) -> tuple[dict, dict]:
    if type(lookahead_sec) is not int or lookahead_sec < 0 or initial.time_sec != 0 or initial.tick_sec <= 0:
        raise ValueError("Require initial world, positive tick and nonnegative integer horizon")
    world = deepcopy(initial)
    sim = SimulationStepper(world)
    applied = 0
    samples = []
    terminal: dict[str, dict] = {}
    while True:
        pairs: set[Pair] = set()
        for conflict in detect_conflicts(world):
            a, b = sorted(conflict["aircraft"])
            pairs.add((a, b))
        samples.append((world.time_sec, pairs))
        for cs, ac in world.aircraft.items():
            if ac.status in TERMINAL_STATUSES and cs not in terminal:
                terminal[cs] = dict(time_sec=world.time_sec, status=ac.status)
        if sim.is_complete() or world.time_sec + world.tick_sec > lookahead_sec:
            break
        applied += len(sim.begin_tick()["triggered_events"])
        sim.finish_tick()
    stats, graph = summarize(sorted(initial.aircraft), samples)
    truncated = world.time_sec < lookahead_sec
    stats.update(
        observed_sec=world.time_sec,
        scheduled_events_applied=applied,
        applied_events_per_min=60 * applied / world.time_sec if world.time_sec else None,
        truncated=truncated,
        terminal_aircraft=terminal,
        termination="all_terminal" if sim.is_complete() else "tick_floor" if truncated else "lookahead",
    )
    return stats, graph


def simulator_hash() -> str:
    root = Path(__file__).parent
    digest = sha256()
    for path in sorted((root / "simulator").rglob("*.py")) + [root / "evaluation.py", root / "environment.py"]:
        digest.update(path.relative_to(root).as_posix().encode() + b"\0" + sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def characterize(path: Path, lookahead_sec: int = 300) -> dict:
    world = load_world(path)
    stats, graph = rollout(world, lookahead_sec)
    return dict(
        schema_version="workload_v1",
        scenario=path.stem,
        scenario_hash=scenario_hash(path),
        simulator_sha256=simulator_hash(),
        config=dict(policy="no_commands", lookahead_sec=lookahead_sec, tick_sec=world.tick_sec, onset_window_sec=60),
        intrinsic=intrinsic(world),
        rollout=stats,
        graph=graph,
        limitations=dict(
            scenario_horizon_sec="Runtime budget external to scenario",
            events_per_min="No intrinsic duration",
            offered_load="No common request process or service times",
            runway_closures="No closure event",
            zone_changes="No zone event",
            sampling="Tick boundaries only; terminal aircraft cease exposure",
            graph="Union over time; excludes shared-resource dependencies",
        ),
    )
