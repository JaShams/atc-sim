import json

import campaign as c
import pytest
from analyze import diagnostics


@pytest.fixture
def storage(tmp_path, monkeypatch):
    monkeypatch.setattr(c, "OUT", tmp_path)
    (tmp_path / "requests").mkdir()
    return tmp_path


def test_freeze_and_feasibility(storage):
    for case in ["dev", *c.heldout()]:
        assert c.run(case, mode="reference")["mission_success"]
        p = storage / ("reference-" + case)
        assert (
            c.digest((p / "briefing.txt").read_text())
            == "bda00c6c170e4a54a9c39918e768c7f976c2ee725df0bbd6d900a1c2bc37549f"
        )
        rows = [json.loads(s) for s in (p / "trace.jsonl").read_text().splitlines()]
        for r in rows:
            assert "future_events" not in r["observation"]
        assert diagnostics(rows, c.reevaluate(p))["remaining_at_kinematic_failure"] is None


def reply():
    return dict(model=c.MODEL["model"], done=True, prompt_eval_count=100, eval_count=5, response='{"actions":[]}')


def test_bounded_history_and_restart(storage, monkeypatch):
    prompts = []

    def respond(route, payload):
        prompts.append(payload["prompt"])
        return reply()

    monkeypatch.setattr(c, "request", respond)
    for _ in range(2):
        a = c.Local(storage, "brief\n", 1)
        for t in range(3):
            assert a.act({"time_sec": t}) == {"actions": []}
    assert len(prompts) == 3
    assert "Previous" not in prompts[0]
    assert '"time_sec":0' not in prompts[2]
    assert '"time_sec":1' in prompts[2]
    with pytest.raises(c.Stop, match="checkpoint mismatch"):
        c.Local(storage, "changed", 1).act({"time_sec": 0})


def test_retry_and_budget(storage, monkeypatch):
    def fail(*args):
        raise TimeoutError

    monkeypatch.setattr(c, "request", fail)
    monkeypatch.setattr(c.time, "sleep", lambda _: None)
    a = c.Local(storage, "", 0)
    with pytest.raises(c.Stop):
        a.act({"time_sec": 0})
    assert [r["status"] for r in c.ledger()] == ["TimeoutError"] * 2
    a.records.append({"seconds": 43200})
    with pytest.raises(c.Stop, match="budget"):
        a.act({"time_sec": 0})


def test_no_truncation_or_silent_malformed(storage, monkeypatch):
    monkeypatch.setattr(c, "request", lambda *_: dict(reply(), prompt_eval_count=24576))
    with pytest.raises(c.Stop, match="context"):
        c.Local(storage, "", 0).act({"time_sec": 0})
    monkeypatch.setattr(c, "request", lambda *_: dict(reply(), response="bad"))
    a = c.Local(storage, "", 0)
    for t in range(1, 8):
        assert c.extract_actions(a.act({"time_sec": t}))[1]
    with pytest.raises(c.Stop, match="malformed"):
        a.act({"time_sec": 8})
