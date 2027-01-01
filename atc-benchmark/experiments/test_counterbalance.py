from collections import Counter
from itertools import permutations
from pathlib import Path

import analyze_counterbalance as analysis
import counterbalance as d
import pytest
import topology as b
import topology_outcomes as c

DATA = Path(__file__).resolve().parents[2] / "docs/research/topology-counterbalance/data"


def test_balance():
    # Every slot takes each position once, precedes each other slot five times
    # and immediately precedes each other slot exactly once.
    ids = d.ORDERS[0]
    assert d.ORDERS[5] == ids[::-1]
    assert all(set(col) == set(ids) for col in zip(*d.ORDERS, strict=True))
    adjacent = Counter((x, y) for row in d.ORDERS for x, y in zip(row[:-1], row[1:], strict=True))
    for x, y in permutations(ids, 2):
        assert adjacent[x, y] == 1
        assert sum(row.index(x) < row.index(y) for row in d.ORDERS) == 5


def test_factor_independence():
    path = b.CASES / "fixed_level_chain.json"
    original = b.load_world(path)
    observed: Counter[tuple] = Counter()
    for order in range(10):
        for labels in range(10):
            world, slots = d.variant(path, 0, order, labels)
            assert tuple(slots[k] for k in world.aircraft) == d.ORDERS[order]
            for pos, (name, ac) in enumerate(world.aircraft.items()):
                slot = slots[name]
                assert ac.callsign == name
                assert vars(ac) == vars(original.aircraft[slot]) | {"callsign": name}
                observed[slot, pos, name] += 1
    assert len(observed) == 1000 and set(observed.values()) == {1}


@pytest.mark.parametrize("folded", [False, True])
def test_geometry_and_graph(folded):
    profiles = c.profiles()
    for angle in d.ANGLES:
        key = "fixed_climb_chain"
        world, inverse = d.variant(b.CASES / f"{key}.json", angle, 2, 4, folded)
        ac = world.aircraft[next(cs for cs, v in inverse.items() if v == "D04")]
        expected = [(3.5, -2.5), (8.5, -2.5), (8.5, 2.5), (3.5, 2.5)] if folded else [(1, 0), (6, -5), (11, 0), (6, 5)]
        assert (ac.x_nm, ac.y_nm) == expected[angle // 90]
        assert all(a.heading_deg == 90 and a.speed_kt == 180 for a in world.aircraft.values())
        d.validate(world, inverse, profiles[key])
        with pytest.raises(ValueError, match="changed workload"):
            d.validate(world, inverse, profiles["fixed_climb_hub"])


def test_contrasts_match_before_averaging():
    # Same marginal means, very different paired signs if roster IDs are ignored.
    runs = [
        dict(
            controller="heuristic-v1",
            block="fixed_level",
            angle=0,
            order=i,
            labels=0,
            shape=shape,
            **dict.fromkeys(analysis.METRICS, v),
        )
        for shape, values in [("chain", (200, 100)), ("pairs", (100, 100)), ("hub", (100, 200))]
        for i, v in enumerate(values)
    ]
    _, results, _ = analysis.summarize([runs[i] for i in (0, 1, 2, 3, 5, 4)], [])
    r = next(r for r in results if r["metric"] == "pair_sec" and r["contrast"] == "hub minus chain")
    assert (r["mean"], r["negative"], r["positive"], r["zero"]) == (0, 1, 1, 0)


def test_archive(tmp_path):
    analysis.analyze(DATA / "episodes.csv", DATA / "folded.csv", tmp_path / "tables")
    for f in (tmp_path / "tables").iterdir():
        assert f.read_bytes() == (DATA / "tables" / f.name).read_bytes()
    with pytest.raises(ValueError, match="Incomplete"):
        analysis.checked(DATA / "folded.csv", False)


def test_rerun_matches_archive():
    job = next(x for x in d.design() if x["angle"] == 90 and x["order"] == 3 and x["labels"] == 2)
    (result,) = d.evaluate((job, c.profiles()[job["scenario"]], False))
    assert {k: str(v) for k, v in result.items()} in analysis.read(DATA / "episodes.csv")


def test_order_orientation_interaction():
    # Opposite effects at the two orientations cancel at each marginal level.
    rows = [
        dict(
            controller="heuristic-v1",
            block="fixed_climb",
            shape=shape,
            order=order,
            angle=angle,
            labels=0,
            pair_sec=100 if shape == "chain" else (200 if (order == 0) == (angle == 0) else 0),
        )
        for shape in ("chain", "hub")
        for order in (0, 5)
        for angle in (0, 180)
    ]
    result = next(analysis.heterogeneity(rows, []))
    assert result["angle"] == result["order"] == result["labels"] == 0
    assert result["interactions"] == result["variance"] == 10000
