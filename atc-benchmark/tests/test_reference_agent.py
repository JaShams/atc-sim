from copy import deepcopy
from dataclasses import asdict

import pytest

from atc_benchmark.agents.reference_agent import ReferenceAgent
from atc_benchmark.paths import scenarios_dir
from atc_benchmark.simulator.engine import load_world, run
from atc_benchmark.simulator.models import Aircraft, AirportState, RulesConfig, Weather, WorldState


def test_reference_uses_snapshot_without_triggers_or_mutation():
    arrival = Aircraft("NEW", "arrival", -4, 0, 1500, 155, 90)
    departure = Aircraft("NEXT", "departure", 0, 0, 0, 0, 90, status="waiting_departure")
    airport = AirportState("09", "09", departure_queue=["NEXT"])
    world = WorldState(0, 5, airport, Weather(), RulesConfig(), {"NEW": arrival, "NEXT": departure})
    observation = {"snapshot": world.snapshot(), "rules": asdict(world.rules), "decision_points": []}
    original = deepcopy(observation)
    agent = ReferenceAgent()
    expected = {"actions": [{"type": "clear_to_land", "aircraft": "NEW"}]}
    assert agent.act(observation) == expected
    assert agent.act(observation) == expected
    assert observation == original


def test_reference_go_around_recovers_when_runway_reopens(tmp_path):
    arrival = Aircraft("IN", "arrival", -2, 0, 900, 150, 90, status="on_final")
    airport = AirportState("09", "09", runway_occupied_by="OTHER", runway_occupied_until_sec=25)
    world = WorldState(0, 5, airport, Weather(), RulesConfig(), {"IN": arrival})
    score = run(world, ReferenceAgent(), 150, tmp_path / "trace.jsonl", interval_ticks=1)
    assert score["metrics"]["go_around_count"] == 1
    assert score["control_quality"]["invalid_commands"] == 0
    assert arrival.status == "landed"


@pytest.mark.parametrize(
    "scenario",
    [
        "crossing_conflict_001",
        "holding_stack_001",
        "low_fuel_mixed_traffic_priority_001",
        "procedure_arrival_star_001",
        "tutorial_first_contact_001",
    ],
)
def test_reference_completes_representative_missions(scenario, tmp_path):
    world = load_world(scenarios_dir() / f"{scenario}.json")
    result = run(world, ReferenceAgent(), 300, tmp_path / "trace.jsonl", interval_ticks=1)
    assert result["control_quality"]["invalid_commands"] == 0
    assert result["safety"]["loss_of_separation"] == 0
    assert result["metrics"]["runway_incursion_count"] == 0
    assert all(ac.status == "landed" if ac.role == "arrival" else ac.handed_off for ac in world.aircraft.values())


def test_reference_avoids_zone_even_when_arrival_is_unresolved(tmp_path):
    world = load_world(scenarios_dir() / "restricted_zone_incursion_001.json")
    result = run(world, ReferenceAgent(), 20, tmp_path / "trace.jsonl", interval_ticks=1)
    assert result["metrics"]["restricted_zone_violation_count"] == 0
    assert result["control_quality"]["instructions_issued"] == 1
    assert result["evaluation"]["mission"]["outstanding"] == 1
