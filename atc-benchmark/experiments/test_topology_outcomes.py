import csv
from pathlib import Path

import pytest
import topology_outcomes as c

DATA = Path(__file__).resolve().parents[2] / "docs/research/topology-outcomes/data"


def rows(name):
    with (DATA / f"{name}.csv").open() as f:
        return list(csv.DictReader(f))


def test_primary_panel_matches_experiment_b():
    profiles = c.profiles()
    primary = rows("primary")
    assert len(primary) == 32
    assert {(r["controller"], r["scenario"]) for r in primary} == {
        (agent, key) for agent in c.AGENTS for key in profiles
    }
    for r in primary:
        assert r["scenario_hash"] == profiles[r["scenario"]]["scenario_hash"]
        assert sum(int(r[k]) for k in ("completed", "failed", "outstanding")) == 10
        assert int(r["elapsed_sec"]) == int(r["calls"]) * 5
        assert r["evaluation_version"] == "1"
        for k in (
            "completed",
            "failed",
            "outstanding",
            "timeout",
            "incidents",
            "pair_sec",
            "violation_sec",
            "issued",
            "invalid",
            "no_ops",
            "repeated",
        ):
            r[k] = int(r[k])
    assert [{k: str(v) for k, v in d.items()} for d in c.contrasts(primary)] == rows("contrasts")


def test_random_seed_pairing():
    primary, extra = rows("primary"), rows("sensitivity")
    seeds = list(c.seed_contrasts(primary, extra))
    assert [{k: str(v) for k, v in d.items()} for d in seeds] == rows("seed_contrasts")
    with pytest.raises(ValueError, match="duplicate"):
        list(c.seed_contrasts(primary, extra + [extra[-1]]))


def test_reject_mixed_protocol():
    p = c.profiles()["fixed_level_hub"]
    manifest = dict(
        agent_name="random",
        agent_config={"name": "random", "seed": 0},
        max_ticks=180,
        interval_ticks=1,
        tick_sec=5,
        scenario_file=p["scenario"] + ".json",
        scenario_hash=p["scenario_hash"],
        command_delay_seed=0,
        git_dirty=False,
        git_commit="test",
    )
    c.check_manifest(manifest, "random", p)
    for bad in (
        {"interval_ticks": None},
        {"max_ticks": 300},
        {"scenario_hash": "wrong"},
        {"agent_config": {"name": "random", "seed": 1}},
        {"git_dirty": True},
    ):
        with pytest.raises(ValueError):
            c.check_manifest(manifest | bad, "random", p)


def test_order_probe_reproduces_first_case():
    sample = next(c.sensitivity(c.profiles()))
    archived = rows("sensitivity")[0]
    assert {k: "" if v is None else str(v) for k, v in sample.items()} == archived
