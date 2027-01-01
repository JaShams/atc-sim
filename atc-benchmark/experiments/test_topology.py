import json
from copy import deepcopy
from pathlib import Path
from xml.etree import ElementTree

import pytest
import topology as b

from atc_benchmark.simulator.engine import SimulationStepper, load_world
from atc_benchmark.workload import characterize

DATA = Path(__file__).resolve().parents[2] / "docs/research/conflict-topology/data"


def test_fresh_audit(tmp_path):
    cases = tmp_path / "cases"
    out = tmp_path / "results"
    b.generate(cases)
    assert len(list(cases.glob("*.json"))) == 8
    for path in cases.glob("*.json"):
        assert path.read_bytes() == (b.CASES / path.name).read_bytes()
    b.audit(cases, out)
    assert len(json.loads((out / "profiles.json").read_text())) == 32
    for name in ("profiles.json", "profiles.csv", "graphs.svg", "feasibility.csv"):
        assert (out / name).read_bytes() == (DATA / name).read_bytes()
    ElementTree.parse(out / "graphs.svg")
    with pytest.raises(FileExistsError):
        b.generate(cases)


def test_reject_wrong_pairs_and_timing():
    p = characterize(b.CASES / "fixed_climb_chain.json")
    b.check_graph(p, "chain")
    wrong = deepcopy(p)
    wrong["graph"]["edges"][0]["pair"] = ["D01", "D05"]
    with pytest.raises(ValueError, match="wrong pairs"):
        b.check_graph(wrong, "chain")
    p["graph"]["edges"][0]["episodes"][0]["start_sec"] += 5
    with pytest.raises(ValueError, match="episodes"):
        b.check_graph(p, "chain")


def test_reject_unmatched_conditions(tmp_path):
    folder = tmp_path / "cases"
    b.generate(folder)
    path = folder / "fixed_level_hub.json"
    raw = json.loads(path.read_text())
    raw["aircraft"][0]["speed_kt"] += 1
    path.write_text(json.dumps(raw))
    with pytest.raises(ValueError, match="design drift"):
        b.audit(folder, tmp_path / "out")
    p = characterize(b.CASES / path.name)
    other = deepcopy(p)
    other["intrinsic"]["pilot_delay"] = True
    with pytest.raises(ValueError, match="unmatched controls"):
        b.check_controls([p, other])


@pytest.mark.parametrize("block", b.BLOCKS)
def test_simultaneous_exposure_and_handoff_gate(block):
    for shape in b.TARGETS:
        world = load_world(b.CASES / f"{block}_{shape}.json")
        sim = SimulationStepper(world)
        while world.time_sec <= 200:
            pairs = sim.begin_tick()["conflicts"]
            assert len(pairs) == (3 if 100 <= world.time_sec < 200 else 0)
            assert all(abs(c["horizontal_nm"] - 2.5) < 1e-8 for c in pairs)
            assert all(a.x_nm**2 + a.y_nm**2 < world.rules.handoff_min_distance_nm**2 for a in world.aircraft.values())
            sim.finish_tick()
