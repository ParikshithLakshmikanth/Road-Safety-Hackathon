"""Transactional incident journal. All mutation checks share the write transaction."""

from __future__ import annotations

import hashlib
import hmac
import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from threading import Condition, Lock, local
from typing import ClassVar


def encode(value):
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    )


def credential(token):
    if not token:
        raise PermissionError("Incident unavailable")
    return hashlib.sha256(token.encode()).hexdigest()


class Store:
    """Reuse one SQLite connection per worker thread; drain and close all on shutdown."""

    tables: ClassVar[dict[str, str]] = {
        "oq_incident": "incident,credential,revision,snapshot",
        "oq_event": "incident,revision,idem,command,snapshot,utc",
        "oq_claim": "incident,scope,unit",
        "oq_site": "collection,name,lat,lon",
    }

    def __init__(self, url: str):
        self.pg = url.startswith(("postgresql://", "postgres://"))
        self.busy = 0
        self._stats_lock = Lock()
        self._writer = Lock()
        self._pool_lock = Lock()
        self._pool_cond = Condition(self._pool_lock)
        self._conns: list[sqlite3.Connection] = []
        self._active = 0
        self._closed = False
        self._local = local()
        self._keeper = None
        if self.pg:
            self._dsn = url
        elif url.startswith("sqlite:///"):
            path = url.removeprefix("sqlite:///")
            if not path or path.startswith("file:"):
                raise ValueError("Use sqlite:///path or sqlite:///:memory:")
            self.memory = path == ":memory:"
            if self.memory:
                self._dsn = f"file:oq_{uuid.uuid4().hex}?mode=memory&cache=shared"
                self._keeper = self._connect()
            else:
                Path(path).parent.mkdir(parents=True, exist_ok=True)
                self._dsn = path
                conn = self._connect()
                try:
                    conn.execute("PRAGMA journal_mode=WAL")
                    conn.execute("PRAGMA synchronous=NORMAL")
                finally:
                    conn.close()
        else:
            raise ValueError("Expected sqlite:/// or postgresql://")
        self._migrate()

    def _connect(self):
        if self.pg:
            import psycopg

            conn = psycopg.connect(self._dsn, connect_timeout=4)
            conn.execute("SET lock_timeout='4s'")
            conn.execute("SET statement_timeout='10s'")
            return conn
        conn = sqlite3.connect(
            self._dsn,
            timeout=4,
            uri=self.memory,
            check_same_thread=False,
            isolation_level=None,
        )
        conn.execute("PRAGMA foreign_keys=ON")
        if not self.memory:
            conn.execute("PRAGMA synchronous=NORMAL")
        return conn

    def close(self):
        with self._pool_cond:
            if self._closed and not self._conns and self._keeper is None:
                return
            self._closed = True
            while self._active > 0:
                self._pool_cond.wait()
            conns, self._conns = self._conns, []
            keeper, self._keeper = self._keeper, None
            self._local = local()
        errors: list[sqlite3.Error] = []
        for conn in conns:
            try:
                conn.close()
            except sqlite3.Error as exc:
                errors.append(exc)
        if keeper is not None:
            try:
                keeper.close()
            except sqlite3.Error as exc:
                errors.append(exc)
        if errors:
            raise errors[0]

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()

    def __del__(self):
        if hasattr(self, "_pool_cond"):
            self.close()

    def _acquire(self):
        if self.pg:
            return self._connect(), True
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = self._connect()
            self._local.conn = conn
            with self._pool_lock:
                self._conns.append(conn)
        return conn, False

    @contextmanager
    def _tx(self, *, write=False):
        with self._pool_cond:
            if self._closed:
                raise RuntimeError("Database store is closed")
            self._active += 1
        conn = None
        close_after = False
        serialized = False
        try:
            conn, close_after = self._acquire()
            # SQLite can only grant a single writer. Queue local contenders before the
            # database busy handler, which still bounds waits on other processes.
            serialized = not self.pg and (write or self.memory)

            def run(sql, params=()):
                return conn.execute(sql.replace("?", "%s") if self.pg else sql, params)

            start = time.monotonic()
            if serialized:
                self._writer.acquire()
            try:
                if not self.pg:
                    conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                elif not write:
                    conn.execute(
                        "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"
                    )
                if time.monotonic() - start > 0.005:
                    with self._stats_lock:
                        self.busy += 1
                yield run
                if self.pg:
                    conn.commit()
                else:
                    conn.execute("COMMIT")
            except BaseException:
                if self.pg:
                    conn.rollback()
                elif conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
            finally:
                if serialized:
                    self._writer.release()
        finally:
            if close_after and conn is not None:
                conn.close()
            with self._pool_cond:
                self._active -= 1
                if self._active == 0:
                    self._pool_cond.notify_all()

    def _migrate(self):
        with self._tx(write=True) as run:
            if self.pg:
                run("SELECT pg_advisory_xact_lock(751239551)")
            run("CREATE TABLE IF NOT EXISTS oq_migrations(version INTEGER PRIMARY KEY)")
            current = run(
                "SELECT COALESCE(MAX(version),0) FROM oq_migrations"
            ).fetchone()[0]
            dialect = "postgres" if self.pg else "sqlite"
            files = ("001.sql", f"002.{dialect}.sql")
            if current > len(files):
                raise RuntimeError("Newer database schema, upgrade OneQuestion")
            for i, name in enumerate(files, start=1):
                if i <= current:
                    continue
                for sql in (
                    Path(__file__).with_name(name).read_text(encoding="utf8").split(";")
                ):
                    if sql.strip():
                        run(sql)
                run("INSERT INTO oq_migrations VALUES (?)", (i,))

    def _auth(self, run, id, token, *, lock=False):
        tail = " FOR UPDATE" if self.pg and lock else ""
        start = time.monotonic()
        row = run(
            "SELECT credential,revision,snapshot FROM oq_incident WHERE incident=?"
            + tail,
            (id,),
        ).fetchone()
        if tail and time.monotonic() - start > 0.005:
            with self._stats_lock:
                self.busy += 1
        if not row or not hmac.compare_digest(row[0], credential(token)):
            raise PermissionError("Incident unavailable")
        return row[1], row[2]

    @staticmethod
    def _emit(run, id, rev, key, command, state):
        run(
            "INSERT INTO oq_event VALUES(?,?,?,?,?,?)",
            (id, rev, key, encode(command), state, datetime.now(UTC).isoformat()),
        )

    def create(self, id: str, token: str, state: dict, *, resume=False) -> dict | None:
        if not id or state.get("revision") != 0:
            raise ValueError("Incident and revision zero required")
        body = encode(state)
        with self._tx(write=True) as run:
            if not run(
                "INSERT INTO oq_incident VALUES(?,?,0,?) ON CONFLICT DO NOTHING",
                (id, credential(token), body),
            ).rowcount:
                if resume:
                    saved = json.loads(self._auth(run, id, token)[1])
                    if all(saved[k] == state[k] for k in ("scenario", "scope")):
                        return saved
                    raise ValueError("Launch already used by a different incident")
                raise ValueError("Duplicate incident")
            self._emit(run, id, 0, "", {"kind": "create"}, body)

    def get(self, id: str, token: str) -> dict:
        with self._tx() as run:
            return json.loads(self._auth(run, id, token)[1])

    def history(self, id: str, token: str) -> list[dict]:
        with self._tx() as run:
            self._auth(run, id, token)
            rows = run(
                "SELECT snapshot,command,utc FROM oq_event "
                "WHERE incident=? ORDER BY revision",
                (id,),
            )
            return [
                {"state": json.loads(state), "command": json.loads(cmd), "utc": utc}
                for state, cmd, utc in rows
            ]

    @staticmethod
    def _duplicate(run, id, key, command):
        if not key:
            raise ValueError("Idempotency key required")
        row = run(
            "SELECT command,snapshot FROM oq_event WHERE incident=? AND idem=?",
            (id, key),
        ).fetchone()
        if row:
            if row[0] != encode(command):
                raise ValueError("Idempotency key reused with different command")
            return json.loads(row[1])
        return None

    def duplicate(self, id, token, key, command):
        with self._tx() as run:
            self._auth(run, id, token)
            return self._duplicate(run, id, key, command)

    def prepare(self, id: str, token: str, key: str, command: dict):
        """Run idempotency check, state read, and scope claims in a single read tx."""
        with self._tx() as run:
            _, raw = self._auth(run, id, token)
            dup = self._duplicate(run, id, key, command)
            if dup is not None:
                return dup, None, None
            state = json.loads(raw)
            scope = state.get("scope", "default")
            claims = dict(
                run("SELECT unit,incident FROM oq_claim WHERE scope=?", (scope,))
            )
            return None, state, claims

    def claimed(self, scope: str = "default") -> dict[str, str]:
        with self._tx() as run:
            return dict(
                run("SELECT unit,incident FROM oq_claim WHERE scope=?", (scope,))
            )

    def save(
        self,
        id: str,
        token: str,
        expected: int,
        key: str,
        command: dict,
        state: dict,
        unit: str | None = None,
        scope: str = "default",
    ) -> dict:
        with self._tx(write=True) as run:
            revision, _ = self._auth(run, id, token, lock=True)
            duplicate = self._duplicate(run, id, key, command)
            if duplicate is not None:
                return duplicate
            if revision != expected or state.get("revision") != expected + 1:
                raise ValueError("Stale revision")
            body = encode(state)
            run("DELETE FROM oq_claim WHERE incident=?", (id,))
            if unit is not None:
                if not scope or not unit:
                    raise ValueError("Invalid unit or scope")
                if not run(
                    "INSERT INTO oq_claim VALUES(?,?,?) ON CONFLICT DO NOTHING",
                    (id, scope, unit),
                ).rowcount:
                    raise ValueError("Unit already assigned")
            run(
                "UPDATE oq_incident SET revision=?, snapshot=? WHERE incident=?",
                (expected + 1, body, id),
            )
            self._emit(run, id, expected + 1, key, command, body)
        return state

    def import_sites(
        self, collection: str, points: dict[str, tuple[float, float]]
    ) -> int:
        """Versioned collections of synthetic named sites. Never replace a previous import."""
        if not collection or not 1 <= len(points) <= 5000:
            raise ValueError("Expected a bounded, named site collection")
        with self._tx(write=True) as run:
            for name, (lat, lon) in points.items():
                if not name or not (-90 <= lat <= 90 and -180 <= lon <= 180):
                    raise ValueError("Invalid WGS84 site")
                run(
                    "INSERT INTO oq_site(collection,name,lat,lon) VALUES(?,?,?,?)",
                    (collection, name, lat, lon),
                )
            return run(
                "SELECT COUNT(*) FROM oq_site WHERE collection=?", (collection,)
            ).fetchone()[0]

    def sites(self, collection, west=-180, south=-90, east=180, north=90):
        if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
            raise ValueError("Invalid WGS84 bounds")
        predicate = (
            "ST_Intersects(geom,ST_MakeEnvelope(?,?,?,?,4326))"
            if self.pg
            else "lon>=? AND lat>=? AND lon<=? AND lat<=?"
        )
        with self._tx() as run:
            return {
                name: (lat, lon)
                for name, lat, lon in run(
                    "SELECT name,lat,lon FROM oq_site WHERE collection=? AND "
                    + predicate,
                    (collection, west, south, east, north),
                )
            }

    def backup(self, path: Path) -> dict[str, int]:
        """Portable consistent backup for small disposable demo databases."""
        with self._tx() as run:
            data = {
                t: list(run(f"SELECT {columns} FROM {t}"))
                for t, columns in self.tables.items()
            }
        with path.open("x", encoding="utf8") as output:
            output.write(encode({"version": 2, "tables": data}))
        return {t: len(rows) for t, rows in data.items()}

    def restore(self, path: Path) -> dict[str, int]:
        data = json.loads(path.read_text(encoding="utf8"))
        if data["version"] != 2 or set(data["tables"]) != self.tables.keys():
            raise ValueError("Incompatible backup")
        with self._tx(write=True) as run:
            for t, columns in self.tables.items():
                if run(f"SELECT 1 FROM {t} LIMIT 1").fetchone():
                    raise ValueError("Only restore to an empty database")
                params = ",".join("?" for _ in columns.split(","))
                for row in data["tables"][t]:
                    run(f"INSERT INTO {t}({columns}) VALUES({params})", row)
            counts = {
                t: run(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in self.tables
            }
            if any(counts[t] != len(rows) for t, rows in data["tables"].items()):
                raise ValueError("Backup verification error")
            return counts
