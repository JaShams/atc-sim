import io
import json
import sys

import air
import campaign
import capacity
import pytest

from atc_benchmark.evaluation import evaluate_arrivals


@pytest.mark.parametrize("geometry", capacity.GEOMETRIES)
def test_paired_geometry(geometry):
    five, six = (capacity.stream(n, geometry) for n in (5, 6))
    assert five["aircraft"] == six["aircraft"][:-1]
    for index, ac in enumerate(six["aircraft"]):
        assert ac["x_nm"] == -12 - capacity.GEOMETRIES[geometry] * index
        if index and geometry == "staggered":
            assert ac["y_nm"] == (1.5 if index % 2 else -1.5)
        else:
            assert ac["y_nm"] == 0
    for doc in (five, six):
        assert capacity.validate(doc)["mission_success"]


@pytest.mark.parametrize("count", capacity.LOADS)
def test_stream_feasibility(count):
    doc = capacity.stream(count)
    if count > 2:
        assert doc["aircraft"][:-1] == capacity.stream(count - 1)["aircraft"]
    metrics = capacity.validate(doc)
    assert metrics["successful_landings"] == count
    assert metrics["mission_success"]
    assert metrics["min_horizontal_nm"] == pytest.approx(4)


def test_default_scorer_still_rejects_other_counts():
    aircraft = {ac["callsign"]: ac for ac in capacity.stream(3)["aircraft"]}
    rows = [{"initial_state": {"aircraft": aircraft, "time_sec": 0}, "terminal": {}}]
    with pytest.raises(ValueError, match="two designated arrivals"):
        evaluate_arrivals(rows, rules={}, tick_sec=5, max_duration_seconds=1500)


def test_air_calibration_and_replay(tmp_path, monkeypatch):
    dotenv = pytest.importorskip("dotenv")
    monkeypatch.setattr(
        dotenv,
        "dotenv_values",
        lambda _: dict(OPENAI_BASE_URL="https://openai.rc.asu.edu/v1/", OPENAI_API_KEY="test-secret"),
    )
    root = tmp_path / "experiments"
    root.mkdir()
    (root / "001.json").write_text((campaign.ROOT / "001.json").read_text())
    (tmp_path / "scenarios").symlink_to(campaign.ROOT.parent / "scenarios", target_is_directory=True)
    monkeypatch.setattr(campaign, "ROOT", root)
    monkeypatch.setattr(campaign, "heldout", lambda: {})
    for key in ("MODEL", "OUT", "request"):
        monkeypatch.setattr(campaign, key, getattr(campaign, key))
    monkeypatch.setattr(air.signal, "signal", lambda *_: None)
    calls = []

    def respond(req, timeout):
        body = json.loads(req.data)
        assert req.full_url == "https://openai.rc.asu.edu/v1/chat/completions"
        assert req.get_header("Authorization") == "Bearer test-secret"
        assert body["model"] == "qwen35-27b"
        assert body["max_tokens"] == 160 and body["temperature"] == 0
        assert body["chat_template_kwargs"] == {"enable_thinking": False}
        calls.append(body["messages"][0]["content"])
        return io.BytesIO(
            json.dumps(
                dict(
                    model="qwen35-27b-fp8",
                    choices=[dict(finish_reason="stop", message=dict(content='{"actions":[]}'))],
                    usage=dict(prompt_tokens=100, completion_tokens=5),
                )
            ).encode()
        )

    monkeypatch.setattr(air.urllib.request, "urlopen", respond)
    monkeypatch.setattr(sys, "argv", ["air.py", "qwen35-27b", "calibration"])
    air.main()
    sys.argv[-1] = "verify"
    air.main()
    assert len(calls) == 3
    assert all("Previous observations" not in prompt for prompt in calls)
    assert all("test-secret" not in path.read_text() for path in campaign.OUT.rglob("*.json"))
    sys.argv[-1] = "load3"
    with pytest.raises(campaign.Stop, match="Capacity gate"):
        air.main()
    assert len(calls) == 3
