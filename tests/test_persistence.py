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


def test_sqlite_thread_local_reuse_and_cross_thread_close(tmp_path):
    import threading

    db_path = tmp_path / "reuse.db"
    store = Store(f"sqlite:///{db_path}")
    seen_per_thread: dict[int, list[int]] = {}
    lock = threading.Lock()
    barrier = threading.Barrier(4, timeout=5)
    main_tid = threading.get_ident()

    def worker(i):
        tid = threading.get_ident()
        iid = f"inc-{i}-0"
        store.create(iid, f"tok-{i}", {"id": iid, "revision": 0, "scope": "s"})
        c1 = id(store._local.conn)
        # Deterministically force all 4 worker threads to hold connections concurrently
        barrier.wait()
        assert store.get(iid, f"tok-{i}")["id"] == iid
        c2 = id(store._local.conn)
        store.save(
            iid,
            f"tok-{i}",
            0,
            f"k-{i}",
            {"kind": "tick"},
            {"id": iid, "revision": 1, "scope": "s"},
        )
        c3 = id(store._local.conn)
        iid2 = f"inc-{i}-1"
        store.create(iid2, f"tok-{i}", {"id": iid2, "revision": 0, "scope": "s"})
        c4 = id(store._local.conn)
        with lock:
            seen_per_thread.setdefault(tid, []).extend([c1, c2, c3, c4])

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(worker, range(4)))

    assert len(seen_per_thread) == 4
    for conn_ids in seen_per_thread.values():
        assert len(set(conn_ids)) == 1
    assert len({ids[0] for ids in seen_per_thread.values()}) == 4

    registered = list(store._conns)
    assert len(registered) >= 4

    # Close from a separate shutdown thread distinct from main and all worker threads
    close_errors = []
    closer_tid = None

    def closer():
        nonlocal closer_tid
        closer_tid = threading.get_ident()
        try:
            store.close()
        except (sqlite3.Error, RuntimeError, AssertionError) as exc:
            close_errors.append(exc)

    t = threading.Thread(target=closer)
    t.start()
    t.join(timeout=5)
    assert not t.is_alive() and not close_errors
    assert closer_tid is not None
    assert closer_tid != main_tid and closer_tid not in seen_per_thread
    assert store._conns == []

    # Every registered connection must be genuinely closed
    for conn in registered:
        with pytest.raises(sqlite3.ProgrammingError):
            conn.execute("SELECT 1")

    # Closed store refuses new transactions
    with pytest.raises(RuntimeError, match="closed"):
        store.get("inc-0-0", "tok-0")

    # Reopen, rename, and delete work cleanly on Windows after shutdown
    with sqlite3.connect(db_path) as check:
        assert check.execute("SELECT COUNT(*) FROM oq_incident").fetchone()[0] == 8
    check.close()
    renamed = tmp_path / "reuse-renamed.db"
    db_path.rename(renamed)
    assert renamed.exists() and not db_path.exists()
    renamed.unlink()
    assert not renamed.exists()


def test_sqlite_close_waits_for_active_transaction(tmp_path):
    import threading

    class SignallingCondition(threading.Condition):
        def __init__(self, lock, on_wait: threading.Event):
            super().__init__(lock)
            self._on_wait = on_wait

        def wait(self, timeout=None):
            self._on_wait.set()
            return super().wait(timeout=timeout)

    db_path = tmp_path / "active-tx.db"
    store = Store(f"sqlite:///{db_path}")
    close_waiting = threading.Event()
    store._pool_cond = SignallingCondition(store._pool_lock, close_waiting)

    entered = threading.Event()
    release = threading.Event()
    close_done = threading.Event()
    worker_errors = []
    close_errors = []

    def long_tx():
        try:
            with store._tx(write=True) as run:
                entered.set()
                assert release.wait(timeout=5)
                run(
                    "INSERT INTO oq_site(collection,name,lat,lon) VALUES(?,?,?,?)",
                    ("tx", "survived", 20.3, 85.8),
                )
        except (sqlite3.Error, RuntimeError, AssertionError) as exc:
            worker_errors.append(exc)

    def shutdown():
        try:
            store.close()
        except (sqlite3.Error, RuntimeError, AssertionError) as exc:
            close_errors.append(exc)
        finally:
            close_done.set()

    t_tx = threading.Thread(target=long_tx)
    t_tx.start()
    assert entered.wait(timeout=5)

    t_close = threading.Thread(target=shutdown)
    t_close.start()
    # Deterministically prove shutdown entered close() and reached _pool_cond.wait()
    assert close_waiting.wait(timeout=5)
    # Acquiring _pool_cond guarantees t_close has released _pool_lock inside wait()
    with store._pool_cond:
        assert store._closed is True
        assert store._active == 1
        assert store._conns
        registered = list(store._conns)
        assert not close_done.is_set()

    # Reject new transactions immediately while shutdown is waiting on active tx
    with pytest.raises(RuntimeError, match="closed"):
        store.claimed()
    assert t_close.is_alive() and not close_done.is_set()

    # Release the active transaction and confirm shutdown completes cleanly
    release.set()
    assert close_done.wait(timeout=5)
    t_tx.join(timeout=5)
    t_close.join(timeout=5)
    assert not t_tx.is_alive() and not t_close.is_alive()
    assert not worker_errors and not close_errors
    assert store._conns == []
    for conn in registered:
        with pytest.raises(sqlite3.ProgrammingError):
            conn.execute("SELECT 1")

    # In-flight transaction committed intact and file is released on Windows
    with Store(f"sqlite:///{db_path}") as reopened:
        assert reopened.sites("tx") == {"survived": (20.3, 85.8)}
    renamed = tmp_path / "active-tx-renamed.db"
    db_path.rename(renamed)
    assert renamed.exists() and not db_path.exists()
    renamed.unlink()
    assert not renamed.exists()


def test_sqlite_close_surfaces_errors_instead_of_hiding(tmp_path):
    db_path = tmp_path / "close-error.db"
    store = Store(f"sqlite:///{db_path}")
    real_conns = list(store._conns)

    class FailingConn:
        def close(self):
            raise sqlite3.ProgrammingError("simulated thread-ownership error")

    store._conns.insert(0, FailingConn())
    with pytest.raises(sqlite3.ProgrammingError, match="simulated"):
        store.close()

    # Real connections must still have been closed even when one close failed
    for conn in real_conns:
        with pytest.raises(sqlite3.ProgrammingError):
            conn.execute("SELECT 1")
    db_path.unlink()


def test_fastapi_lifespan_multithread_shutdown_releases_windows_files(tmp_path):
    import threading

    from fastapi.testclient import TestClient

    from backend.app.api import build

    db_path = tmp_path / "lifespan.db"
    app = build(f"sqlite:///{db_path}")
    start_barrier = threading.Barrier(8, timeout=5)
    conns_before_shutdown = []

    with TestClient(app) as client:

        def exercise(i):
            if i < 8:
                start_barrier.wait()
            created = client.post(
                "/api/v1/incidents",
                json={"scenario": "S01", "scope": f"lifespan-scope-{i:04d}"},
            )
            assert created.status_code == 200
            body = created.json()
            iid = body["state"]["id"]
            headers = {"Authorization": body["token"]}
            assert client.get(f"/api/v1/incidents/{iid}", headers=headers).status_code == 200
            step = client.post(
                f"/api/v1/incidents/{iid}",
                headers=headers,
                json={
                    "kind": "tick",
                    "key": f"tick-key-{i:04d}",
                    "revision": 0,
                    "seconds": 3,
                },
            )
            assert step.status_code == 200 and step.json()["elapsed"] == 3
            return iid

        with ThreadPoolExecutor(max_workers=8) as pool:
            ids = list(pool.map(exercise, range(16)))
        assert len(set(ids)) == 16
        conns_before_shutdown = list(app.state.store._conns)
        assert len(conns_before_shutdown) >= 2

    # After TestClient lifespan shutdown, every thread-local connection is closed
    assert app.state.store._conns == []
    assert app.state.store._closed is True
    for conn in conns_before_shutdown:
        with pytest.raises(sqlite3.ProgrammingError):
            conn.execute("SELECT 1")

    # Reopen, verify all 16 incidents persisted, then rename and delete on Windows
    with sqlite3.connect(db_path) as check:
        assert check.execute("SELECT COUNT(*) FROM oq_incident").fetchone()[0] == 16
        assert check.execute("SELECT COUNT(*) FROM oq_event").fetchone()[0] == 32
    check.close()

    renamed = tmp_path / "lifespan-renamed.db"
    db_path.rename(renamed)
    assert renamed.exists() and not db_path.exists()
    renamed.unlink()
    assert not renamed.exists()
