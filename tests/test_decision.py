import math

import pytest
from hypothesis import given
from hypothesis import strategies as st

from backend.app.decision import common, normal, plan, posterior
from backend.app.multilingual import packs
from backend.app.simulation import create, project


@given(st.lists(st.floats(min_value=1e-10, max_value=1e8), min_size=1, max_size=40))
def test_posterior(p):
    n = len(p)
    assert math.isclose(sum(posterior(p, [0.2] * n)), 1)
    assert posterior(p, [0] * n) == normal(p)
    assert posterior(p, [0.4] * n) == pytest.approx(normal(p))


def golden():
    return dict(
        candidates=[
            dict(name="Deck", id="A", prior=3, level=1),
            dict(name="Base", id="B", prior=1, level=0),
        ],
        actions=[
            dict(
                unit="u",
                site=site,
                edges=[],
                outcomes={"A": {"seconds": x}, "B": {"seconds": y}},
            )
            for site, x, y in [("A", 10, 130), ("B", 55, 25)]
        ],
    )


def test_hand_loss_and_indifference():
    # 0.75*10+0.25*130=40 vs 47.5. Perfect evidence gives 13.75.
    # 10% neutral => EVSI=.9*(40-13.75)=23.625.
    for t in (0, 10, 23.625, 30):
        d = plan(golden(), reliability=1, duration=t)
        assert d["loss"] == 40 and d["losses"] == [40, 47.5]
        assert d["questions"][0]["value"] == pytest.approx(23.625 - t)
        assert bool(d["ask"]) == (t < 23.625)
    g = golden()
    g["actions"][0]["outcomes"]["B"]["seconds"] = None
    assert plan(g)["best"] == 1
    g["actions"][1]["outcomes"]["A"]["seconds"] = None
    assert plan(g)["best"] is None and plan(g)["escalate"]


def test_prefix_and_lookahead():
    a, b, c = [dict(id=x) for x in "abc"]
    assert common([[a, c], [b, c]]) == []
    assert common([[a, b], [a, b, c]]) == [a, b]
    scene = project(create("x", "S07", "test"))["scene"]
    one = plan(scene)
    two = plan(scene, depth=2)
    assert two["questions"][0]["value"] >= one["questions"][0]["value"] - 1e-8
    for q in two["questions"]:
        assert all(abs(sum(row) - 1) < 1e-8 for row in zip(*q["likelihood"].values()))
    assert plan(scene, budget=0)["ask"] is None
    assert plan(scene, threshold=1000)["ask"] is None
    assert plan(scene, asked=[one["ask"]])["ask"] != one["ask"]


def test_response_time_excess_is_weighted_by_branch():
    # The informative deck question has 2% timeout probability. The first
    # seven seconds overlap a previously approved common segment.
    g = golden()
    e = {"id": "trunk", "seconds": 20}
    for a in g["actions"]:
        a["edges"] = [e]
    g.update(hold=True, approved_remaining=8, timeout=16)
    q = plan(g, duration=7)["questions"][0]
    assert q["expected_duration"] == pytest.approx(7.18)
    assert q["uncovered"] == pytest.approx(0.16)


def test_depth_two_does_not_recontact_departed_caller():
    g = golden()
    g["candidates"][0]["direction"] = "north"
    g["candidates"][1]["direction"] = "south"
    # A perfect first answer leaves no value in a follow-up. Only unsure
    # and blind allow another directional question, with combined mass .067.
    one = plan(g, duration=0, reliability=1)
    two = plan(g, duration=0, reliability=1, depth=2)
    deck = next(q for q in two["questions"] if q["kind"] == "deck")
    direction = next(q for q in one["questions"] if q["kind"] == "direction")
    assert deck["value"] == pytest.approx(23.625 + 0.067 * direction["value"])


def test_invalid_inputs():
    for v in [[-1, 5], [float("inf")], [float("nan")], [0, 0]]:
        with pytest.raises(ValueError):
            normal(v)
    assert set(packs()) == {"en", "hi", "kn", "or"}


def test_authorized_time_only():
    from backend.app.schemas import Command
    from backend.app.simulation import transition

    s = create("demo", "S45", "isolated")
    s1 = transition(s, Command(kind="share", revision=0, key="prefix01"))
    q = project(s1)["decision"]["questions"][0]
    assert q["uncovered"] == 0
    assert project(s)["decision"]["questions"][0]["uncovered"] == 18
    assert q["value"] == pytest.approx(q["reduction"])
