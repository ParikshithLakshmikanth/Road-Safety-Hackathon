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
        json={"kind": kind, "key": uuid4().hex, "revision": revision} | kw,
    )


def test_F07_idempotent_launch(url):
    with TestClient(build(url)) as client:
        path = "/api/v1/incidents"
        headers = {"Authorization": uuid4().hex + uuid4().hex}
        request = {"scenario": "S21", "scope": "guided-demo-recovery"}

        def launch(_):
            reply = client.post(path, headers=headers, json=request)
            reply.raise_for_status()
            return reply.json()

        with ThreadPoolExecutor(2) as pool:
            a, b = pool.map(launch, range(2))
        assert a == b and a["state"]["scenario"] == "S21"
        uri = path + "/" + a["state"]["id"]
        assert len(client.get(uri + "/history", headers=headers).json()) == 1
        assert send(client, (uri, headers), "tick", seconds=7).json()["elapsed"] == 7
        assert launch(0)["state"]["elapsed"] == 7
        for change in ({"scenario": "S22"}, {"scope": "separate-workspace"}):
            assert (
                client.post(path, headers=headers, json=request | change).status_code
                == 409
            )
        assert (
            client.post(
                path, headers={"Authorization": "short"}, json=request
            ).status_code
            == 422
        )
        assert (
            client.get(uri, headers={"Authorization": a["state"]["id"]}).status_code
            == 403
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
            {"v": 2},
            {"seconds": -1},
            {"unexpected": []},
            {"seconds": "NaN"},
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
        wrong = send(c, a, "tick", 6, seconds=600).json()
        assert wrong["phase"] == "discovered" and wrong["result"] is None
        assert send(c, a, "approve", 7).json()["unit"] == "MED-02"
        assert send(c, a, "tick", 8, seconds=600).json()["result"]["arrival"] > 200


def test_I06_bounded_recovery_restart(url):
    with TestClient(build(url)) as c:
        a = start(c)
        plan = send(c, a, "approve").json()
        (first,) = plan["scene"]["actions"]
        assert plan["discovery"] is None
        wrong = send(c, a, "tick", 1, seconds=84).json()
        assert wrong["elapsed"] == pytest.approx(first["seconds"])
        assert wrong["discovery"]["point"] == first["edges"][-1]["points"][-1]
        assert wrong["unit"] == first["unit"]
        assert wrong["phase"] == "discovered"
        assert send(c, a, "tick", 2, seconds=4).json()["progress"] == 0
    with TestClient(build(url)) as c:
        committed = send(c, a, "approve", 3).json()
        assert committed["unit"] == "MED-02"
        assert len(committed["scene"]["actions"]) == 1
        part = send(c, a, "tick", 4, seconds=7).json()
        assert part["elapsed"] == pytest.approx(first["seconds"] + 11)
        assert (
            part["scene"]["units"][1]["point"]
            != committed["scene"]["units"][1]["point"]
        )
        done = send(c, a, "tick", 5, seconds=600).json()
        assert done["result"]["via"] == "backup"
        assert done["result"]["arrival"] == pytest.approx(
            first["outcomes"]["B"]["seconds"] + 4
        )
        assert (
            done["scene"]["units"][1]["point"]
            == done["scene"]["candidates"][0]["point"]
        )
        assert c.get(a[0] + "/history?revision=2", headers=a[1]).json() == wrong


def test_I06_competing_backup(url):
    with TestClient(build(url)) as c:
        a = start(c)
        first = send(c, a, "approve").json()["scene"]["actions"][0]
        stop = send(c, a, "tick", 1, seconds=600).json()
        assert len(stop["scene"]["actions"]) == 2
        b = start(c)
        assert send(c, b, "approve", value="MED-01").json()["unit"] == "MED-02"
        assert send(c, a, "approve", 2).status_code == 409
        second = send(c, a, "approve", 2, value="MED-02").json()
        (route,) = second["scene"]["actions"]
        assert route["edges"] == first["outcomes"]["B"]["recovery"]
        assert route["unit"] == first["unit"]
        done = send(c, a, "tick", 3, seconds=600).json()
        assert done["result"]["via"] == "continue"
        assert done["elapsed"] == pytest.approx(first["seconds"] + route["seconds"])


def test_F03_expiry_at_commitment_boundary(url):
    with TestClient(build(url)) as c:
        a = start(c, "S19")
        send(c, a, "change", value="diversion").raise_for_status()
        assert (
            send(c, a, "override", 1, action=1, reason="Exercise diversion").json()[
                "approval"
            ]
            == "B"
        )
        hold = send(c, a, "tick", 2, seconds=600).json()
        assert hold["elapsed"] == 45 and hold["phase"] == "hold"
        assert not hold["approval"] and hold["mode"] == "base" and not hold["stale"]
        assert all(
            e["id"] != "divert" for r in hold["scene"]["actions"] for e in r["edges"]
        )
        assert send(c, a, "tick", 3, seconds=30).json()["progress"] == 45
        assert send(c, a, "approve", 4).json()["phase"] == "committed"


def test_F03_update_after_approval(url):
    with TestClient(build(url)) as c:
        a = start(c, "S24")
        send(c, a, "share").raise_for_status()
        before = send(c, a, "tick", 1, seconds=8).json()
        updated = send(c, a, "change", 2, value="congestion").json()
        assert (
            updated["phase"] == "hold" and updated["decision"]["window"]["usable"] == 0
        )
        assert updated["elapsed"] == before["elapsed"] == updated["moved"] == 8
        assert updated["unit"] == before["unit"]
        assert updated["scene"]["units"][0]["point"] == pytest.approx(
            before["scene"]["units"][0]["point"], abs=1e-8
        )
        for x, y in zip(
            before["scene"]["actions"], updated["scene"]["actions"], strict=True
        ):
            assert x["meters"] == pytest.approx(y["meters"])
            assert y["seconds"] > x["seconds"]
        assert send(c, a, "share", 3).status_code == 409
        assert send(c, a, "approve", 3).json()["unit"] == before["unit"]


def test_terminal_snapshot_survives_unit_reuse(url):
    with TestClient(build(url)) as c:
        a = start(c)
        send(c, a, "script").raise_for_status()
        send(c, a, "approve", 1).raise_for_status()
        done = send(c, a, "tick", 2, seconds=600).json()
        assert done["phase"] == "complete"
        b = start(c)
        assert send(c, b, "approve").json()["unit"] == done["unit"]
        assert c.get(a[0], headers=a[1]).json() == done
        assert send(c, a, "reset", 3).json()["blocked"] == [done["unit"]]


def test_clock_lease(url):
    with TestClient(build(url)) as c:
        a = start(c)
        assert send(c, a, "tick", 0, value="auto", source="first").status_code == 200
        assert send(c, a, "tick", 1, value="auto", source="second").status_code == 409
        assert (
            send(c, a, "tick", 1, value="auto", source="first").json()["elapsed"] == 2
        )
