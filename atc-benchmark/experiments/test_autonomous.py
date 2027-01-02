import json

import autonomous as a
from intervention import prompt


def test_original_inputs(tmp_path):
    rows = json.loads((a.DOCS / "intervention.json").read_text())
    assert len(rows) == 32
    for row in rows:
        path = tmp_path / "case.json"
        a.save(path, a.scenario(row))
        sim = a.SimulationStepper(a.load_world(path))

        class Capture:
            def act(self, obs):
                self.obs = obs
                return {"actions": []}

        agent = Capture()
        a.run_episode(sim, agent, 1, 1, observation_policy=a.standard, record_boundaries=True)
        original = prompt(dict(observation=agent.obs))
        body = dict(a.SETTINGS, messages=[dict(role="user", content=original)])
        assert a.digest(a.encode(body)) == row["request_hash"]


def test_controller_waits_and_stops(tmp_path, monkeypatch):
    responses = iter([5, 30, None])

    def respond(body):
        t = next(responses)
        return dict(
            model=a.SETTINGS["model"],
            usage={},
            choices=[dict(finish_reason="stop", message=dict(content=a.encode(dict(actions=[], next_sec=t))))],
        )

    monkeypatch.setattr(a, "query", respond)
    controller = a.Controller(tmp_path, True, None)
    for t in range(0, 60, 5):
        answer = controller.act(dict(time_sec=t, snapshot=dict(airport={}, aircraft={}), decision_points=[]))
        assert answer["actions"] == []
    assert [c["time"] for c in controller.calls] == [0, 5, 30]
