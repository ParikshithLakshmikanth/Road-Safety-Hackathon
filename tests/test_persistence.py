import json
import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote, urlencode
from uuid import uuid4

import pytest

from backend.app.persistence import Store


@pytest.fixture(
    params=["sqlite"] + (["postgis"] if os.environ.get("OQ_TEST_POSTGRES") else [])
)
def db_url(request, tmp_path):
    if request.param == "sqlite":
        yield f"sqlite:///{tmp_path / 'case.db'}"
        return
    import psycopg
    from psycopg import sql

    url = os.environ["OQ_TEST_POSTGRES"]
    schema = "oq_test_" + uuid4().hex
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            yield (
                url
                + "?"
                + urlencode(
                    {"options": f"-c search_path={schema},public"}, quote_via=quote
                )
            )
        finally:
            conn.execute(
                sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema))
            )


def test_repeat_launch(db_url):
    store = Store(db_url)
    data = {"scenario": "S21", "scope": "same-scope", "revision": 0}
    with ThreadPoolExecutor(2) as pool:
        responses = list(
            pool.map(
                lambda _: store.create("same", "secret", data, resume=True), range(2)
            )
        )
    assert responses.count(None) == 1 and responses.count(data) == 1
    assert len(store.history("same", "secret")) == 1
    with pytest.raises(PermissionError):
        store.create("same", "other", data, resume=True)
    with pytest.raises(ValueError):
        store.create("same", "secret", dict(data, scenario="S22"), resume=True)


def test_authority_journal_and_restart(db_url):
    db = Store(db_url)
    state = {"revision": 0, "language": "ଓଡ଼ିଆ"}
    db.create("a", "x", state)
    with pytest.raises(ValueError):
        db.create("a", "x", state)
    db.create("b", "y", state)
    for read in db.history, db.get:
        with pytest.raises(PermissionError):
            read("a", "y")
        with pytest.raises(PermissionError):
            read("unknown", "x")
    args = ("a", "x", 0, "one", {"choice": "A"}, {"revision": 1})
    assert db.duplicate("a", "x", "one", {}) is None
    assert db.save(*args, unit="U1") == args[5]
    assert db.save(*args, unit="U2") == args[5]
    assert db.duplicate("a", "x", "one", args[4]) == args[5]
    with pytest.raises(ValueError):
        db.save(*args[:4], {}, args[5])
    with pytest.raises(ValueError):
        db.save("a", "x", 0, "two", {}, args[5])
    with pytest.raises(PermissionError):
        db.save("a", "y", 1, "two", {}, {"revision": 2})
    db = Store(db_url)
    assert db.get("a", "x") == args[5]
    assert [e["state"] for e in db.history("a", "x")] == [state, args[5]]
    assert db.claimed() == {"U1": "a"}
    db.save("b", "y", 0, "1", {}, args[5], unit="U2")
    with pytest.raises(ValueError):
        db.save("b", "y", 1, "2", {}, {"revision": 2}, unit="U1")
    assert db.claimed() == {"U1": "a", "U2": "b"}
    db.save("a", "x", 1, "two", {}, {"revision": 2})
    assert db.claimed() == {"U2": "b"}
    assert db.get("b", "y") == args[5]


@pytest.mark.parametrize("same", [True, False])
def test_s49_assignment_race(db_url, same):
    db = Store(db_url)
    for id in ["a", "b"]:
        db.create(id, "token", {"revision": 0})

    def compete(i):
        id = "a" if same or i % 2 else "b"
        try:
            db.save(
                id, "token", 0, str(i), {"approve": i}, {"revision": 1}, "U1", "queue"
            )
        except ValueError:
            return None
        return id

    with ThreadPoolExecutor(6) as pool:
        winners = list(filter(bool, pool.map(compete, range(12))))
    assert len(winners) == 1 and db.claimed("queue") == {"U1": winners[0]}
    assert sum(len(db.history(id, "token")) for id in ["a", "b"]) == 3


def test_geographic_round_trip(db_url):
    db = Store(db_url)
    points = {str(i): (20.3 + i / 1000, 85.8 - i / 2000) for i in range(55)}
    assert db.import_sites("v1", points) == 55
    assert db.sites("v1") == points
    assert db.sites("v1", 85.79, 20.30, 85.8, 20.31) == {
        k: (lat, lon)
        for k, (lat, lon) in points.items()
        if 85.79 <= lon <= 85.8 and 20.30 <= lat <= 20.31
    }
    with pytest.raises(ValueError):
        db.import_sites("v2", {"a": (20, 85), "b": (float("nan"), 90)})
    assert not db.sites("v2")


def test_portable_backup(db_url, tmp_path):
    db = Store(db_url)
    db.create("case", "private", {"revision": 0})
    db.save("case", "private", 0, "event", {}, {"revision": 1}, "U")
    db.import_sites("v", {"road": (20.0, 85.0)})
    path = tmp_path / "export.json"
    counts = db.backup(path)
    assert "private" not in path.read_text()
    with pytest.raises(ValueError):
        db.restore(path)
    local = Store("sqlite:///:memory:")
    assert local.restore(path) == counts
    assert local.history("case", "private") == db.history("case", "private")
    assert local.claimed() == db.claimed()
    assert local.sites("v") == db.sites("v")


def test_import_disposable_sqlite_snapshot(db_url, tmp_path):
    db = Store("sqlite:///:memory:")
    db.create("a", "b", {"revision": 0})
    path = tmp_path / "export.json"
    counts = db.backup(path)
    dest = Store(db_url)
    assert dest.restore(path) == counts
    assert dest.get("a", "b") == {"revision": 0}


def test_api_snapshot_and_restart(db_url, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", db_url)
    from fastapi.testclient import TestClient

    from backend.app.api import build

    with TestClient(build(db_url)) as client:
        created = client.post(
            "/api/v1/incidents", json={"scenario": "S01", "scope": uuid4().hex}
        )
        assert created.status_code == 200
        state = created.json()["state"]
        path = "/api/v1/incidents/" + state["id"]
        auth = {"Authorization": created.json()["token"]}
        assert client.get(path, headers={"Authorization": "wrong"}).status_code == 403
        cmd = {"revision": 0, "kind": "language", "language": "hi", "key": uuid4().hex}
        first = client.post(path, json=cmd, headers=auth)
        assert first.status_code == 200 and first.json()["revision"] == 1
        assert first.json()["language"] == "hi"
        assert client.post(path, json=cmd, headers=auth).json() == first.json()
        stale = dict(cmd, key=uuid4().hex)
        assert client.post(path, json=stale, headers=auth).status_code == 409
    with TestClient(build(db_url)) as restarted:
        assert restarted.get(path, headers=auth).json() == first.json()
        events = restarted.get(path + "/history", headers=auth).json()
        assert [event["revision"] for event in events] == [0, 1]


def test_sqlite_upgrade(tmp_path):
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.executescript(Path("backend/app/persistence/001.sql").read_text())
    conn.executescript(
        "CREATE TABLE oq_migrations(version INTEGER PRIMARY KEY);"
        "INSERT INTO oq_migrations VALUES (1);"
    )
    conn.execute(
        "INSERT INTO oq_incident VALUES ('old','hash',0,?)",
        (json.dumps({"revision": 0}),),
    )
    conn.commit()
    conn.close()
    db = Store(f"sqlite:///{path}")
    assert not db.sites("missing")
    with db._tx() as run:
        assert run("SELECT incident FROM oq_incident").fetchone()[0] == "old"
        with pytest.raises(sqlite3.IntegrityError):
            run("INSERT INTO oq_claim VALUES('missing','group','unit')")
    db.close()


def test_prepare_single_read_tx(db_url):
    db = Store(db_url)
    try:
        db.create("a", "tok-a", {"id": "a", "revision": 0, "scope": "s1"})
        db.create("b", "tok-b", {"id": "b", "revision": 0, "scope": "s1"})
        db.save("b", "tok-b", 0, "k-b", {"kind": "approve"}, {"id": "b", "revision": 1, "scope": "s1"}, "MED-01", "s1")
        dup, state, claims = db.prepare("a", "tok-a", "k-a", {"kind": "approve"})
        assert dup is None
        assert state["id"] == "a"
        assert claims == {"MED-01": "b"}
        db.save("a", "tok-a", 0, "k-a", {"kind": "approve"}, {"id": "a", "revision": 1, "scope": "s1"}, "MED-02", "s1")
        dup2, state2, claims2 = db.prepare("a", "tok-a", "k-a", {"kind": "approve"})
        assert dup2["revision"] == 1 and state2 is None and claims2 is None
    finally:
        db.close()
