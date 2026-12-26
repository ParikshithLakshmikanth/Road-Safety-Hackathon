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


def test_OQ_BUG_002_reprice_committed_past_fork_and_closures(url, monkeypatch):
    from copy import deepcopy

    from backend.app.schemas import Command
    from backend.app.simulation import cached, create, project, transition
    from backend.app.simulation.fixtures import load

    # 1. S24 congestion after passing the fork preserves position and committed branch
    with TestClient(build(url)) as c:
        a = start(c, "S24")
        committed = send(c, a, "approve").json()
        trunk_s = committed["scene"]["actions"][0]["edges"][0]["seconds"]
        past = send(c, a, "tick", 1, seconds=trunk_s + 5).json()
        updated = send(c, a, "change", 2, value="congestion").json()
        assert updated["phase"] == "hold"
        assert updated["approval"] == committed["approval"]
        assert updated["unit"] == committed["unit"]
        assert updated["scene"]["units"][0]["point"] == pytest.approx(
            past["scene"]["units"][0]["point"], abs=1e-7
        )
        assert len(updated["scene"]["actions"]) == 1
        assert updated["scene"]["actions"][0]["site"] == committed["approval"]
        resumed = send(c, a, "approve", 3).json()
        assert resumed["phase"] == "committed"
        done = send(c, a, "tick", 4, seconds=600).json()
        assert done["phase"] in ("complete", "discovered")

    # 2. Closures on already-travelled edge, current/remaining committed edge,
    #    unrelated branch, invalid geometry preservation, and S19 expiry after split
    base_s24 = load("S24")
    custom = deepcopy(base_s24)
    custom["updates"]["close_other"] = {
        "note": "Unrelated branch closed",
        "edges": {"enterB": {"closed": True}},
    }
    custom["updates"]["close_travelled"] = {
        "note": "Already travelled trunk closed",
        "edges": {"trunk": {"closed": True}},
    }
    custom["updates"]["close_current"] = {
        "note": "Current committed edge closed",
        "edges": {"enterA": {"closed": True}},
    }
    custom["updates"]["close_remaining"] = {
        "note": "Remaining committed edge closed",
        "edges": {"roadA": {"closed": True}},
    }
    custom["changes"] = list(custom["updates"])

    base_s19 = load("S19")
    s19_fast = deepcopy(base_s19)
    for e in s19_fast["graph"]["edges"]:
        if e["id"] == "trunk":
            e["speed"] = 30
    from backend.app.simulation.fixtures import checksum

    s19_fast["checksum"] = checksum(s19_fast["graph"])

    def patched_load(sid):
        if sid == "S24":
            return deepcopy(custom)
        if sid == "S19":
            return deepcopy(s19_fast)
        return load(sid)

    monkeypatch.setattr("backend.app.simulation.load", patched_load)
    monkeypatch.setattr("backend.app.simulation._read", patched_load)
    cached.cache_clear()
    try:
        # Unrelated branch closure succeeds past fork
        s = create("c1", "S24", "test-reprice-scope")
        s = transition(s, Command(revision=0, key="r0-1234567", kind="approve"))
        v0 = project(s)
        t_trunk = v0["scene"]["actions"][0]["edges"][0]["seconds"]
        s = transition(
            s, Command(revision=1, key="r1-1234567", kind="tick", seconds=t_trunk + 5)
        )
        pos_before = project(s)["scene"]["units"][0]["point"]
        s_other = transition(
            s,
            Command(
                revision=2, key="r2-1234567", kind="change", value="close_other"
            ),
        )
        assert s_other["phase"] == "hold" and s_other["approval"] == "A"
        assert project(s_other)["scene"]["units"][0]["point"] == pytest.approx(
            pos_before, abs=1e-7
        )

        # Already-travelled, current, and remaining committed edge closures reject safely
        for mode in ("close_travelled", "close_current", "close_remaining"):
            with pytest.raises(ValueError, match="Cannot|cannot preserve position"):
                transition(
                    s, Command(revision=2, key=f"r-{mode}", kind="change", value=mode)
                )

        # S19 diversion expiry AFTER split transitions cleanly to escalated (no repeated tick 409)
        s19 = create("c2", "S19", "test-reprice-scope")
        s19 = transition(
            s19, Command(revision=0, key="d0-1234567", kind="change", value="diversion")
        )
        v19 = project(s19)
        idx_b = next(
            i
            for i, act in enumerate(v19["scene"]["actions"])
            if act["unit"] == "MED-01" and act["site"] == "B"
        )
        s19 = transition(
            s19,
            Command(
                revision=1,
                key="d1-1234567",
                kind="override",
                action=idx_b,
                reason="Test post-split diversion expiry",
            ),
        )
        s19_exp = transition(
            s19, Command(revision=2, key="d2-1234567", kind="tick", seconds=60)
        )
        assert s19_exp["elapsed"] == 45
        assert s19_exp["phase"] == "escalated"
        assert s19_exp["mode"] == "diversion"
        assert s19_exp["approval"] == "B"
        view_exp = project(s19_exp)
        assert view_exp["scene"]["actions"][0]["site"] == "B"
        assert "Diversion expired" in view_exp["message"]
    finally:
        cached.cache_clear()


def test_OQ_BUG_005_report_question_and_asked(url):
    with TestClient(build(url)) as c:
        # 1. First observation via report records question in asked
        a = start(c, "S07")
        s0 = c.get(a[0], headers=a[1]).json()
        q1 = s0["decision"]["ask"]
        q2 = next(q["id"] for q in s0["decision"]["questions"] if q["id"] != q1)
        r0 = send(
            c, a, "report", 0, question=q1, answer="no", source="witness-2"
        ).json()
        assert q1 in r0["asked"]
        assert r0["observations"][0]["question"] == q1
        # Duplicate from same source still ignored
        r_dup = send(
            c, a, "report", 1, question=q1, answer="yes", source="witness-2"
        ).json()
        assert r_dup["observations"][-1]["ignored"] is True

        # 2. Explicit question on second report takes precedence over last observation
        r1 = send(
            c, a, "report", 2, question=q2, answer="yes", source="witness-3"
        ).json()
        assert r1["observations"][-1]["question"] == q2
        assert q2 in r1["asked"]

        # 3. Omitting question on report falls back to last observation
        r2 = send(c, a, "report", 3, answer="no", source="witness-4").json()
        assert r2["observations"][-1]["question"] == q2
        assert r2["disputed"] is True


def test_OQ_BUG_006_withdraw_resets_shared_movement(url):
    with TestClient(build(url)) as c:
        a = start(c, "S45")
        send(c, a, "share", 0).raise_for_status()
        moved = send(c, a, "tick", 1, seconds=15).json()
        assert moved["moved"] == 15 and moved["elapsed"] == 15
        withdrawn = send(c, a, "withdraw", 2, value="MED-01").json()
        assert withdrawn["moved"] == 0 and withdrawn["elapsed"] == 15
        send(c, a, "script", 3).raise_for_status()
        send(c, a, "approve", 4).raise_for_status()
        done = send(c, a, "tick", 5, seconds=600).json()
        assert done["phase"] == "complete"
        assert done["result"]["unit"] == "MED-02"
        assert done["result"]["shared"] == 0
        assert done["elapsed"] > 15
        hist = c.get(a[0] + "/history?revision=2", headers=a[1]).json()
        assert hist["moved"] == 15


def test_OQ_BUG_008_settings_dotenv_and_precedence(tmp_path, monkeypatch):
    from backend.app.api import Settings

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("OQ_ORIGINS", raising=False)
    # Missing .env uses defaults
    assert Settings().database_url == "sqlite:///.local/demo.db"
    # Present .env loads known fields and ignores unknown keys
    (tmp_path / ".env").write_text(
        "DATABASE_URL=sqlite:///from_dotenv.db\n"
        "OQ_ORIGINS=http://127.0.0.1:8017\n"
        "UNRELATED_KEY=ignored\n",
        encoding="utf8",
    )
    loaded = Settings()
    assert loaded.database_url == "sqlite:///from_dotenv.db"
    assert loaded.oq_origins == "http://127.0.0.1:8017"
    # Shell env var takes precedence over .env
    monkeypatch.setenv("DATABASE_URL", "sqlite:///from_shell.db")
    assert Settings().database_url == "sqlite:///from_shell.db"


def test_OQ_BUG_010_docker_runtime_parity():
    from pathlib import Path

    dockerfile = Path("Dockerfile").read_text(encoding="utf8")
    compose = Path("compose.yaml").read_text(encoding="utf8")
    assert '"--ws-max-size","2048"' in dockerfile
    assert '"--timeout-graceful-shutdown","5"' in dockerfile
    assert "OQ_HOST" not in compose
    assert "127.0.0.1:8017:8017" in compose


def test_OQ_BUG_014_metrics_p95_and_bounded_chunked_post(url):
    with TestClient(build(url)) as c:
        for _ in range(19):
            assert c.get("/health").status_code == 200
        # 20th request measures nearest-rank p95 (ceil(0.95*n)-1) and counts expansions
        ref = start(c)
        assert c.get(ref[0], headers=ref[1]).status_code == 200
        m = c.get("/metrics").json()
        assert m["p95_ms"] is not None and m["p95_ms"] >= 0
        assert m["expansions"] > 0

        # Explicit bounded JSON contract rejects chunked POST lacking Content-Length
        def chunked():
            yield b'{"scenario":"S01","scope":"chunked-post-test-12"}'

        res = c.post(
            "/api/v1/incidents",
            content=chunked(),
            headers={"Content-Type": "application/json"},
        )
        assert res.status_code == 413


def test_OQ_BUG_016_latitude_cosine_and_utm_schema_bounds():
    from pydantic import TypeAdapter, ValidationError

    from backend.app.schemas import Point
    from backend.app.simulation import advance

    # Polar latitudes and lon=180 are rejected consistently with UTM Projection
    adapter = TypeAdapter(Point)
    assert adapter.validate_python((20.3, 85.8)) == (20.3, 85.8)
    for bad in [(85.0, 0.0), (-81.0, 0.0), (20.0, 180.0)]:
        with pytest.raises(ValidationError):
            adapter.validate_python(bad)

    # At latitude 60N, cos(60)=0.5 so 1 deg E-W is half the length of 1 deg N-S;
    # advancing halfway in time on an L-shaped segment [(60,0)->(60,2)->(61,2)]
    # lands precisely at the corner (60, 2) where both legs have equal projected length 1.0.
    edge = {
        "id": "high-lat",
        "seconds": 20.0,
        "meters": 222390.0,
        "points": [[60.0, 0.0], [60.0, 2.0], [61.0, 2.0]],
    }
    remaining = advance([edge], 10.0)
    assert remaining[0]["points"][0] == pytest.approx([60.0, 2.0], abs=1e-6)


def test_OQ_BUG_009_optional_source_specific_reliability(monkeypatch):
    from copy import deepcopy

    from backend.app.schemas import Command
    from backend.app.simulation import create, project, transition
    from backend.app.simulation.fixtures import load

    f39 = deepcopy(load("S39"))
    f39["source_reliability"] = {"witness-1": 0.95, "witness-2": 0.60}
    monkeypatch.setattr("backend.app.simulation._read", lambda _sid: deepcopy(f39))
    s = create("s39-rel", "S39", "source-rel-scope")
    q = project(s)["decision"]["ask"]
    s1 = transition(
        s,
        Command(
            revision=0,
            key="sr-123456",
            kind="answer",
            question=q,
            answer="yes",
            source="witness-1",
        ),
    )
    s2 = transition(
        s1,
        Command(
            revision=1,
            key="sr-123457",
            kind="report",
            question=q,
            answer="no",
            source="witness-2",
        ),
    )
    assert s2["disputed"] is True
    assert s2["observations"][0]["reliability"] == 0.95
    assert s2["observations"][1]["reliability"] == 0.60
    # Higher-reliability witness-1 ("yes") outweighs lower-reliability witness-2 ("no")
    # so posterior does not collapse back to the symmetric 0.5/0.5 prior
    assert s2["p"][0] != pytest.approx(0.5, abs=0.05)
