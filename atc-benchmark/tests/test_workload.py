import csv
import json
import runpy
from copy import deepcopy
from pathlib import Path

import pytest

from atc_benchmark.runner.characterize import export
from atc_benchmark.simulator.engine import load_world
from atc_benchmark.simulator.models import Aircraft
from atc_benchmark.workload import characterize, intrinsic, rollout, summarize

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "docs/research/workload-characterization"
REPORT = runpy.run_path(str(ROOT / "scripts/workload_report.py"))


def path(name):
    return ROOT / "atc-benchmark/scenarios" / f"{name}_001.json"


@pytest.mark.parametrize(
    "xs,edges,components,isolated,largest,degree",
    [
        ([], 0, 0, 0, 0, None),
        ([0], 0, 1, 1, 1, 0),
        ([0, 3], 0, 2, 2, 1, 0),
        ([0, 1], 1, 1, 0, 2, 1),
        ([0, 1, 10, 11], 2, 2, 0, 2, 1),
        ([0, 2, 4], 2, 1, 0, 3, 2),
    ],
)
def test_graph(xs, edges, components, isolated, largest, degree):
    world = load_world(path("holding_stack"))
    world.aircraft = {str(i): Aircraft(str(i), "arrival", x, 0, 3000, 160, 90) for i, x in enumerate(xs)}
    stats, graph = rollout(world, 10)
    n = len(xs)
    assert stats["edges"] == len(graph["edges"]) == stats["initial_pairs"] == edges
    assert stats["peak_simultaneous"] == stats["episodes"] == edges
    assert stats["pair_seconds"] == edges * 10
    assert stats["maximum_degree"] == degree
    assert stats["components"] == components
    assert stats["largest_component"] == largest
    assert stats["isolated"] == isolated
    assert stats["nontrivial_components"] == components - isolated
    assert stats["density"] == (2 * edges / (n * (n - 1)) if n > 1 else None)
    assert stats["largest_fraction"] == (largest / n if n else None)
    assert stats["average_degree"] == (2 * edges / n if n else None)
    assert stats["median_first_sec"] == (0 if edges else None)


def test_reentry_and_disjoint_times():
    ab, bc = ("a", "b"), ("b", "c")
    stats, graph = summarize(list("abc"), [(0, {ab}), (5, {ab}), (10, set()), (30, {bc}), (55, set()), (60, {ab})])
    assert stats["episodes"] == 3 and stats["edges"] == 2
    assert stats["peak_onsets_60s"] == 2
    assert stats["peak_simultaneous"] == 1 and stats["largest_component"] == 3
    assert stats["future_pairs"] == stats["future_within_30s"] == 1
    assert stats["median_first_sec"] == 15 and stats["pair_seconds"] == 35
    assert graph["edges"][0]["episodes"][-1] == dict(start_sec=60, end_sec=None, observed_sec=0)


def test_future_horizon_and_boundary():
    world = load_world(path("crossing_conflict"))
    short, _ = rollout(world, 104)
    assert short["observed_sec"] == 100 and short["termination"] == "tick_floor"
    assert short["first_future_sec"] is None and short["future_within_120s"] is None
    boundary, _ = rollout(world, 105)
    assert boundary["first_future_sec"] == 105 and boundary["pair_seconds"] == 0
    long, _ = rollout(world, 300)
    assert long["initial_pairs"] == 0 and long["future_pairs"] == 1
    assert long["future_within_60s"] == 0 and long["future_within_120s"] == 1
    assert long["pair_seconds"] == 75


def test_loss_exit_and_copy():
    world = load_world(path("low_fuel_mixed_traffic_priority"))
    before = deepcopy(world)
    result = rollout(world, 300)
    assert result[0]["applied_events_per_min"] == 0.2
    assert world == before and result == rollout(world, 300)
    assert result[0]["terminal_aircraft"]["ARR_LOW"] == dict(time_sec=95, status="terminal_failure")
    assert not result[0]["truncated"]
    world.aircraft = {"D": Aircraft("D", "departure", 100, 0, 3000, 200, 90, status="airborne_departure")}
    world.events = []
    world.airport.departure_queue = []
    stats, _ = rollout(world, 300)
    assert stats["termination"] == "all_terminal" and stats["truncated"]
    assert stats["observed_sec"] == 5 and stats["future_within_30s"] is None
    assert stats["terminal_aircraft"]["D"]["status"] == "exited_airspace"


def test_static_vs_scheduled():
    initial = intrinsic(load_world(path("emergency_and_conflict_simultaneous")))
    assert initial["initial_emergencies"] == 0 and initial["scheduled"]["emergencies"] == 1
    assert initial["scheduled"]["first_disruption_sec"] == 0
    occupied = intrinsic(load_world(path("emergency_during_runway_occupancy")))
    assert occupied["available_runways"] == 0 and occupied["demand_per_available_runway"] is None
    assert occupied["takeoff_demand"] == 1 and occupied["departures"] == 2
    assert occupied["offered_load"] is None and occupied["scenario_horizon_sec"] is None


def test_export(tmp_path):
    paths = [path("holding_stack"), path("engine_failure_return_priority")]
    export(paths, [300, 60], tmp_path / "a")
    export(paths[::-1], [60, 300], tmp_path / "b")
    for name in ("profiles.csv", "profiles.json"):
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()
    with (tmp_path / "a/profiles.csv").open() as f:
        row = next(csv.DictReader(f))
    assert row["rollout.first_future_sec"] == ""
    with pytest.raises(FileExistsError):
        export(paths, [60], tmp_path / "a")


def test_archived_results(tmp_path):
    profiles = json.loads((DATA / "data/profiles.json").read_text())
    with (DATA / "analysis/outcomes.csv").open() as f:
        rows = list(csv.DictReader(f))
    REPORT["report"](profiles, rows, tmp_path / "analysis")
    for source in (DATA / "analysis").iterdir():
        assert source.read_bytes() == (tmp_path / "analysis" / source.name).read_bytes()
    p = characterize(path("crossing_conflict"))
    assert p["scenario_hash"] == next(r["scenario_hash"] for r in profiles if r["scenario"] == p["scenario"])
    first = rows[0]
    for bad in ([first, first], [first | {"scenario_hash": "wrong"}], [first | {"evaluation_version": 0}]):
        with pytest.raises(ValueError):
            REPORT["join"]({p["scenario"]: p}, bad)
    assert REPORT["spearman"]([dict(x=x, y=y) for x, y in [(1, 2), (1, 2), (2, 1), (3, None)]], "x", "y") == (3, -1)


def test_batch_adapter_and_strata():
    profile = characterize(path("holding_stack"))
    manifest = dict(
        scenario_file="holding_stack_001.json",
        scenario_hash=profile["scenario_hash"],
        git_dirty=False,
        git_commit="test",
        agent_name="reference",
        agent_config={"version": 1},
        tick_sec=5,
        max_ticks=300,
        interval_ticks=1,
    )
    ev = dict(
        version=1,
        mission=dict(
            eligible_at_start=3,
            eligible_introduced=0,
            completed=2,
            failed=0,
            outstanding=1,
            timeout=True,
            elapsed_seconds=1500,
        ),
        safety=dict(emergencies={}, separation_incidents=1, violation_pair_seconds=5),
        control=dict(invalid=0, issued=12),
    )
    score = dict(run_manifest=manifest, evaluation=ev, score=100)
    row = REPORT["outcome"](score)
    assert row["completion"] == 2 / 3 and row["completion_sec"] is None
    assert row["emergency_fraction"] is None and row["incidents"] == 1
    assert "score" not in row
    groups = REPORT["join"](
        {profile["scenario"]: profile}, [row, row | {"schedule": "trigger"}, row | {"revision": "other"}]
    )
    assert len(groups) == 3
    with pytest.raises(ValueError):
        REPORT["outcome"](score | {"evaluation": ev | {"version": 2}})
