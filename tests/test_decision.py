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
    return {
        "candidates": [
            {"name": "Deck", "id": "A", "prior": 3, "level": 1},
            {"name": "Base", "id": "B", "prior": 1, "level": 0},
        ],
        "actions": [
            {
                "unit": "u",
                "site": site,
                "edges": [],
                "outcomes": {"A": {"seconds": x}, "B": {"seconds": y}},
            }
            for site, x, y in [("A", 10, 130), ("B", 55, 25)]
        ],
    }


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
    a, b, c = [{"id": x} for x in "abc"]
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


def test_OQ_BUG_001_generate_all_partitions_for_3plus_candidates():
    from backend.app.decision import generate

    # 2 directions -> single non-duplicate partition
    two_dir = {
        "candidates": [
            {"id": "A", "name": "R1", "prior": 0.5, "level": 0, "direction": "east"},
            {"id": "B", "name": "R2", "prior": 0.5, "level": 0, "direction": "west"},
        ]
    }
    assert [q["id"] for q in generate(two_dir, 0.9, 7)] == ["direction:east"]

    # 3 directions -> all 3 distinct 1-vs-2 partitions, and omitted "south" wins highest VOI
    three_dir = {
        "candidates": [
            {"id": "A", "name": "Road A", "prior": 0.4, "level": 0, "direction": "east"},
            {"id": "B", "name": "Road B", "prior": 0.4, "level": 0, "direction": "north"},
            {"id": "C", "name": "Road C", "prior": 0.2, "level": 0, "direction": "south"},
        ],
        "actions": [
            {
                "unit": "U1",
                "site": "A",
                "edges": [],
                "outcomes": {
                    "A": {"seconds": 30},
                    "B": {"seconds": 35},
                    "C": {"seconds": 500},
                },
            },
            {
                "unit": "U1",
                "site": "C",
                "edges": [],
                "outcomes": {
                    "A": {"seconds": 90},
                    "B": {"seconds": 90},
                    "C": {"seconds": 30},
                },
            },
        ],
    }
    assert [q["id"] for q in generate(three_dir, 0.95, 7)] == [
        "direction:east",
        "direction:north",
        "direction:south",
    ]
    decision = plan(three_dir, reliability=0.95, duration=7)
    assert decision["ask"] == "direction:south"
    by_id = {q["id"]: q["value"] for q in decision["questions"]}
    assert by_id["direction:south"] == pytest.approx(16.90048, abs=1e-4)
    assert by_id["direction:south"] > by_id["direction:east"] > by_id["direction:north"]

    # 4 directions -> all 4 generated
    four_dir = {
        "candidates": [
            {"id": cid, "name": cid, "prior": 0.25, "level": 0, "direction": d}
            for cid, d in zip("ABCD", ["east", "north", "south", "west"], strict=True)
        ]
    }
    assert [q["id"] for q in generate(four_dir, 0.9, 7)] == [
        "direction:east",
        "direction:north",
        "direction:south",
        "direction:west",
    ]

    # 2 road candidates -> single fallback; 3 road candidates -> all 3 fallbacks
    two_road = {
        "candidates": [
            {"id": "A", "name": "Alpha", "prior": 0.5, "level": 0, "direction": "unknown"},
            {"id": "B", "name": "Beta", "prior": 0.5, "level": 0, "direction": "unknown"},
        ]
    }
    assert [q["id"] for q in generate(two_road, 0.9, 7)] == ["road:Alpha"]

    three_road = {
        "candidates": [
            {"id": "A", "name": "Alpha", "prior": 0.4, "level": 0, "direction": "unknown"},
            {"id": "B", "name": "Beta", "prior": 0.4, "level": 0, "direction": "unknown"},
            {"id": "C", "name": "Gamma", "prior": 0.2, "level": 0, "direction": "unknown"},
        ],
        "actions": three_dir["actions"],
    }
    assert [q["id"] for q in generate(three_road, 0.95, 7)] == [
        "road:Alpha",
        "road:Beta",
        "road:Gamma",
    ]
    assert plan(three_road, reliability=0.95, duration=7)["ask"] == "road:Gamma"


def test_OQ_BUG_007_window_ignores_zero_probability_candidates():
    shared = {"id": "shared", "seconds": 30}
    other = {"id": "other", "seconds": 30}

    def make_scene(priors, hold=True, edges_a=None, edges_b=None, edges_c=None):
        return {
            "candidates": [
                {"id": "A", "name": "A", "prior": priors[0], "level": 0},
                {"id": "B", "name": "B", "prior": priors[1], "level": 1},
                {"id": "C", "name": "C", "prior": priors[2], "level": -1},
            ],
            "actions": [
                {
                    "unit": "U1",
                    "site": "A",
                    "edges": edges_a or [shared, {"id": "eA", "seconds": 10}],
                    "outcomes": {
                        "A": {"seconds": 40},
                        "B": {"seconds": 140},
                        "C": {"seconds": 200},
                    },
                },
                {
                    "unit": "U1",
                    "site": "B",
                    "edges": edges_b or [shared, {"id": "eB", "seconds": 10}],
                    "outcomes": {
                        "A": {"seconds": 140},
                        "B": {"seconds": 40},
                        "C": {"seconds": 200},
                    },
                },
                {
                    "unit": "U1",
                    "site": "C",
                    "edges": edges_c or [other, {"id": "eC", "seconds": 10}],
                    "outcomes": {
                        "A": {"seconds": 200},
                        "B": {"seconds": 200},
                        "C": {"seconds": 40},
                    },
                },
            ],
            "hold": hold,
        }

    # [0.5, 0.5, 0.0] -> C eliminated, A & B share prefix
    d1 = plan(make_scene([0.5, 0.5, 0.0]))
    assert d1["window"]["seconds"] == 30 and d1["window"]["allowed"] is True
    # Hold=False still blocks movement even when probabilities eliminate C
    d1_no_hold = plan(make_scene([0.5, 0.5, 0.0], hold=False))
    assert d1_no_hold["window"]["seconds"] == 30 and d1_no_hold["window"]["allowed"] is False

    # [0.0, 0.5, 0.5] -> A eliminated, B & C share prefix when configured
    d2 = plan(
        make_scene(
            [0.0, 0.5, 0.5],
            edges_a=[other, {"id": "eA", "seconds": 10}],
            edges_b=[shared, {"id": "eB", "seconds": 10}],
            edges_c=[shared, {"id": "eC", "seconds": 10}],
        )
    )
    assert d2["window"]["seconds"] == 30 and d2["window"]["allowed"] is True

    # All-positive probabilities -> C diverges, window is 0
    d3 = plan(make_scene([0.4, 0.4, 0.2]))
    assert d3["window"]["seconds"] == 0 and d3["window"]["allowed"] is False

    # Single positive-probability candidate -> no shared window needed
    d4 = plan(make_scene([1.0, 0.0, 0.0]))
    assert d4["window"]["seconds"] == 0 and d4["window"]["allowed"] is False

    # Zero-probability route diverges immediately, plausible A & B also diverge immediately
    d5 = plan(
        make_scene(
            [0.5, 0.5, 0.0],
            edges_a=[{"id": "a1", "seconds": 10}],
            edges_b=[{"id": "b1", "seconds": 10}],
            edges_c=[{"id": "c1", "seconds": 10}],
        )
    )
    assert d5["window"]["seconds"] == 0 and d5["window"]["allowed"] is False
