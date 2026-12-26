from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app.api import build


@pytest.fixture
def url(tmp_path):
    return "sqlite:///" + str(tmp_path / "local.db")


def start(c, sid="S01", scope="same-operator-test"):
    r = c.post("/api/v1/incidents", json={"scenario": sid, "scope": scope}).json()
    return "/api/v1/incidents/" + r["state"]["id"], {"Authorization": r["token"]}


def send(client, ref, kind, revision=0, **kw):
    return client.post(
        ref[0],
        headers=ref[1],
        json=dict(kind=kind, key=uuid4().hex, revision=revision) | kw,
    )


def test_compete(url):
    with TestClient(build(url)) as client:
        a, b = [start(client, "S49") for i in range(2)]
        with ThreadPoolExecutor(2) as pool:
            responses = list(pool.map(lambda r: send(client, r, "approve"), [a, b]))
        assert sorted(r.status_code for r in responses) == [200, 409]
        loser = [a, b][next(i for i, r in enumerate(responses) if r.status_code == 409)]
        x = client.get(loser[0], headers=loser[1]).json()
        taken = next(r.json()["unit"] for r in responses if r.status_code == 200)
        assert x["scene"]["actions"][x["decision"]["best"]]["unit"] != taken
        assert send(client, loser, "approve", value=taken).status_code == 200


def test_restart(url):
    with TestClient(build(url)) as client:
        a = start(client, "S50")
        assert send(client, a, "share").status_code == 200
        moved = send(client, a, "tick", 1, seconds=6).json()
        assert moved["progress"] == 6
        assert send(client, a, "stale", 2).status_code == 200
    with TestClient(build(url)) as client:
        assert send(client, a, "approve", 2).status_code == 409
        assert send(client, a, "approve", 3).status_code == 409
        assert send(client, a, "recover", 3).json()["progress"] == 6
        assert len(client.get(a[0] + "/history", headers=a[1]).json()) == 5


def test_authorization_and_version(url):
    with TestClient(build(url)) as c:
        a, b = start(c), start(c)
        assert c.get(a[0], headers=b[1]).status_code == 403
        assert (
            c.get(a[0], headers=a[1] | {"Origin": "https://example.org"}).status_code
            == 403
        )
        for data in [
            dict(v=2),
            dict(seconds=-1),
            dict(unexpected=[]),
            dict(seconds="NaN"),
        ]:
            assert send(c, a, "tick", **data).status_code == 422
        assert send(c, a, "override", action=0).status_code == 422
        assert (
            c.post(a[0], headers=a[1], json={"value": "x" * 10000}).status_code == 413
        )
        assert c.get("/ready").json()["ready"]
        assert c.get("/metrics").json()["errors"] > 0
        assert c.get("/api/v1/catalog").headers.get("x-correlation-id")


def test_answer_once_and_ws(url):
    with TestClient(build(url)) as c:
        a = start(c)
        with c.websocket_connect(a[0] + "/events") as ws:
            ws.send_text(a[1]["Authorization"])
            assert ws.receive_json()["revision"] == 0

            def response():
                return send(
                    c, a, "answer", key="idempotency", question="deck:1", answer="yes"
                )

            x = response()
            assert ws.receive_json()["revision"] == 1
            assert x.json() == response().json()
            assert (
                send(c, a, "answer", 1, question="deck:1", answer="no").status_code
                == 409
            )
            assert send(c, a, "approve", 0).status_code == 409
            assert x.json()["elapsed"] == 7 and x.json()["decision"]["p"][1] > 0.92
            assert len(c.get(a[0] + "/history", headers=a[1]).json()) == 2


def test_fixed_deadline(url):
    with TestClient(build(url)) as c:
        a = start(c, "S45")
        win = send(c, a, "share").json()["decision"]["window"]
        for i in range(1, 12):
            x = send(c, a, "tick", i, seconds=10).json()
            assert x["progress"] <= win["usable"] + 1e-8
        assert x["phase"] == "hold" and x["progress"] < win["seconds"]
        assert x["decision"]["window"]["usable"] == 0
        assert send(c, a, "share", 12).status_code == 409


def test_manual_review_and_language(url):
    with TestClient(build(url)) as c:
        a = start(c)
        x = send(c, a, "script").json()
        for i, l in enumerate(["hi", "kn", "or", "en"], 1):
            y = send(c, a, "language", i, language=l).json()
            assert (
                y["decision"] == x["decision"]
                and y["observations"] == x["observations"]
            )
        assert (
            send(
                c, a, "override", 5, reason="Instructor checks alternative", action=0
            ).json()["phase"]
            == "committed"
        )
        assert send(c, a, "tick", 6, seconds=600).json()["result"]["arrival"] > 200


def test_clock_lease(url):
    with TestClient(build(url)) as c:
        a = start(c)
        assert send(c, a, "tick", 0, value="auto", source="first").status_code == 200
        assert send(c, a, "tick", 1, value="auto", source="second").status_code == 409
        assert (
            send(c, a, "tick", 1, value="auto", source="first").json()["elapsed"] == 2
        )
