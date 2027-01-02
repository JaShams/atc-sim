import intervention as experiment


def test_classification():
    valid = dict(message=dict(content='{"choice":"AUTO"}'), finish_reason="stop")
    assert experiment.classify(valid) == "AUTO"
    assert experiment.classify(dict(valid, finish_reason="length")) == "INVALID"
    for content in (None, "AUTO", "{}", "[]", '{"choice":"both"}'):
        assert experiment.classify(dict(valid, message=dict(content=content))) == "INVALID"


def test_pair_scoring():
    rows = [
        dict(pair=i, truth=truth, choice=choice)
        for i, choices in enumerate([("AUTO", "SLOW"), ("AUTO", "AUTO"), ("SLOW", "INVALID")])
        for truth, choice in zip(("AUTO", "SLOW"), choices, strict=True)
    ]
    assert experiment.score(rows) == dict(
        correct=3, complete_pairs=1, detected=1, missed=1, unnecessary=1, sufficient=2, invalid=1
    )
