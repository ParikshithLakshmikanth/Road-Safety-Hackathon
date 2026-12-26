"""F08 paired policies and I08 geographic ambiguity acceptance checks."""

import csv
from datetime import date, timedelta
from io import StringIO

import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.app.analytics import Study, aggregate, read_report, router
from backend.app.analytics.history import ApprovedCell, validate_import
from backend.app.decision import plan
from backend.app.routing import scene
from backend.app.simulation.fixtures import checksum, load
from experiments.corridors import CFG, stream
from experiments.paired import choose, evaluate, perturb
from experiments.run import POLICIES, corpus, horizon, paired_interval


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def test_F08_reproducibility_and_failure_accounting():
    f = load("S01")
    state, meta = perturb(f, 417, 1)
    expected = evaluate(state, meta)
    for i in range(17):
        stream(meta["trial"], "answer", str(i)).random()
    assert evaluate(*perturb(f, 417, 1)) == expected
    assert [r["policy"] for r in expected] == POLICIES
    assert all(all(r[k] == v for k, v in meta.items()) for r in expected)
    assert all(r["questions"] == 0 and not r["confirmed"] for r in expected[:3])
    for change in [{"truth": "elsewhere"}, {"outage": True}, {"stale": True}]:
        rows = evaluate(state, meta | change)
        assert all(
            r["arrival_s"] is None and r["excluded"] and r["escalation"] for r in rows
        )
    altered = state | {"actions": [], "candidates": []}
    assert all(r["excluded"] == "empty shortlist" for r in evaluate(altered, meta))


def test_F08_shared_charge_and_lock():
    f = load("S45")
    state = scene(f) | {"hold": True}
    meta = {
        "truth": "A",
        "trial": "unit-1",
        "stale": False,
        "outage": False,
        "reliability": 0.99,
        "duration": 10,
        "dropped": True,
    }
    rows = {r["policy"]: r for r in evaluate(state, meta)}
    moving, waiting = rows["onequestion"], rows["stationary"]
    assert moving["shared"] and not waiting["shared"]
    assert moving["unit"] == waiting["unit"] and moving["site"] == waiting["site"]
    assert waiting["arrival_s"] - moving["arrival_s"] == pytest.approx(
        moving["overlap_s"] - CFG["approval_delay_s"]
    )
    assert all(
        r["regret_s"] >= 0 and r["expected_regret_s"] >= 0 for r in rows.values()
    )
    assert not any(r["shared"] for r in evaluate(state | {"hold": False}, meta))


def test_F08_policy_distinctions():
    case = scene(load("S06"))
    d = plan(case)
    nearest = choose("nearest", case, d)
    network = choose("network", case, d)
    assert nearest["site"] == network["site"]
    assert (
        nearest["unit"] != network["unit"] and nearest["seconds"] > network["seconds"]
    )
    known = scene(load("S22"))
    d = plan(known)
    assert (
        choose("no_question", known, d)["site"] != choose("posterior", known, d)["site"]
    )


def test_F08_bootstrap_pairs_and_missing_sensitivity():
    frame = pd.DataFrame(
        {
            "trial": ["a", "b", "c"],
            "scenario": ["x", "y", "z"],
            "arrival_s": [11, 32, None],
        }
    )
    baseline = pd.Series([25, 10, 20], index=["c", "a", "b"])
    out = paired_interval(frame, baseline, ["a"])
    assert out["pairs"] == 2 and out["delta_s"] == 6.5
    assert out["low"] == 1 and out["high"] == 12 and out["all_complete_delta_s"] == 1
    assert out["capped_delta_s"] == pytest.approx((1 + 12 + 875) / 3)


def test_F08_exact_tree_compared_to_greedy():
    row = horizon(
        scene(load("S07")),
        {"reliability": 0.89, "duration": 7, "outage": False, "trial": "tree"},
    )
    assert row and row["exact_s"] <= row["greedy_s"] + 1e-6


@pytest.mark.parametrize(
    "study,expected", [("stress", 5000), ("heldout", 4000), ("smoke", 21)]
)
def test_F08_frozen_corpus_and_real_outputs(client, study, expected):
    report = read_report(Study(study))
    assert report["manifest"] == checksum(CFG) and report["trials"] == expected
    assert report["graphs"] == {f["id"]: checksum(f["graph"]) for f in corpus(study)}
    assert report["primary"] == POLICIES[:4] and len(report["metrics"]) == 8
    assert {r["delay"] for r in report["sensitivity"]} == {0, 30, 60, 90, 120}
    for result in report["metrics"]:
        assert result["trials"] == expected == result["arrived"] + result["excluded"]
        assert sum(report["failures"][result["policy"]].values()) == result["excluded"]
        assert result["mean_s"] > 0 and 0 <= result["wrong"] <= 1
    exported = client.get("/analytics/export/" + study)
    rows = list(csv.DictReader(StringIO(exported.text)))
    assert [r["policy"] for r in rows] == POLICIES and all(
        r["simulation"] == "True" for r in rows
    )


def test_F08_disjoint_layouts():
    training = read_report(Study.stress)
    heldout = read_report(Study.heldout)
    assert not set(heldout["graphs"].values()) & set(training["graphs"].values())
    assert len(set(heldout["graphs"].values())) == 40
    assert training["seed"] != heldout["seed"]


def test_I08_denominator_and_filters():
    trials = [[str(i), "S01", 20.1, 85.9, 7, 20, i] for i in range(4)]
    trials.extend(
        [["night", "S01", 20.1, 85.9, 21, 8, 3], ["x", "S02", 20.1, 85.9, 7, 40, 3]]
    )
    cells = list(aggregate(trials, 500, 2, 7, 7, "S01"))
    assert len(cells) == 1 and cells[0]["n"] == 4 and cells[0]["rate"] == 0.5
    assert not list(aggregate(trials, 500, 5, 7, 7, "S01"))


def test_I08_drilldown_and_privacy(client):
    path = "/analytics/heat/stress?scenario=S01&minimum=1"
    cells = client.get(path).json()
    assert sum(c["n"] for c in cells) == 100
    first = cells[0]
    points = client.get(path + "&cell=" + first["id"]).json()
    assert len(points) == first["n"]
    assert all(p[1] == "S01" and len(p) == 7 for p in points)
    assert sum(row[-1] > 1 for row in points) == first["ambiguous"]
    assert client.get(path + "&start=10&end=8").status_code == 422
    assert client.get("/analytics/heat/foo").status_code == 422
    assert client.get("/analytics/heat/heldout?minimum=0").status_code == 422
    assert "caller_log" not in client.get("/analytics/summary/heldout").text


def test_I08_contract_disabled_without_governance():
    record = {
        "version": "aggregate/1",
        "governance_ref": "GOV-AB123456",
        "month": date.today().replace(day=1),
        "expiry": date.today() + timedelta(days=30),
        "grid_1km": "2200:8200",
        "reports": 25,
        "ambiguous": 16,
        "deidentified": True,
    }
    with pytest.raises(ValidationError):
        ApprovedCell(**record, phone="private")
    with pytest.raises(ValidationError):
        ApprovedCell(**(record | {"reports": 19}))
    with pytest.raises(PermissionError):
        validate_import([ApprovedCell(**record)])
    row = ApprovedCell(**record)
    assert validate_import([row], approvals=frozenset([row.governance_ref])) == (row,)


def test_OQ_BUG_011_paired_blind_continues_with_nonvisual_question(monkeypatch):
    from backend.app.schemas import Command
    from backend.app.simulation import create, project, transition

    # Live simulator on S36 after "blind" suppresses landmarks and asks direction
    live = create("live-s36", "S36", "blind-parity-scope")
    live0 = project(live)
    assert live0["decision"]["ask"].startswith("landmark:")
    live1 = transition(
        live,
        Command(
            revision=0,
            key="blind-01",
            kind="answer",
            question=live0["decision"]["ask"],
            answer="blind",
        ),
    )
    live_next_q = project(live1)["decision"]["ask"]
    assert live_next_q and live_next_q.startswith("direction:")

    # Paired simulator must match: blind strips landmarks and asks the same non-visual direction cue
    state = scene(load("S36")) | {"hold": True}
    meta = {
        "truth": "B",
        "trial": "blind-parity-1",
        "stale": False,
        "outage": False,
        "reliability": 0.94,
        "duration": 7,
        "dropped": False,
    }
    monkeypatch.setattr(
        "experiments.paired.respond",
        lambda _meta, _sites, q: "blind" if q["kind"] == "landmark" else "no",
    )
    rows = {r["policy"]: r for r in evaluate(state, meta)}
    oq = rows["onequestion"]
    assert oq["questions"] == 2
    assert f"{live0['decision']['ask']}=blind|{live_next_q}=no|" == oq["caller_log"]
