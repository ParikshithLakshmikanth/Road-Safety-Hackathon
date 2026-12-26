"""Bounded disposable localhost exercise. Run with python -m scripts.load."""

import argparse
import asyncio
import hashlib
import json
import math
import multiprocessing
import os
import platform
import socket
import sqlite3
import tempfile
import time
from collections import Counter, defaultdict
from contextlib import AsyncExitStack
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import httpx
import psutil
from websockets.asyncio.client import connect
from websockets.exceptions import WebSocketException

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:8021"
INC = "/api/v1/incidents"
CASES = ["S01", "S02", "S03", "S45"]
MIB = 1024**2
TARGET = 500
CTX = multiprocessing.get_context("spawn")


def require(value, message):
    if not value:
        raise AssertionError(message)


def serve(sock, database):
    os.environ["DATABASE_URL"] = f"sqlite:///{database.as_posix()}"
    import uvicorn

    config = uvicorn.Config(
        "backend.app.api:app",
        access_log=False,
        log_level="error",
        ws="websockets-sansio",
    )
    uvicorn.Server(config).run(sockets=[sock])


def experiment():
    # Independent policy computation. Do not overwrite the published experiment reports.
    from backend.app.simulation.fixtures import load
    from experiments.paired import evaluate, perturb

    for trial in range(500):
        rows = evaluate(*perturb(load(CASES[trial % 4]), 417, trial))
        require(len(rows) == 8, "Incomplete background trial")


def stop(process):
    if process and process.is_alive():
        process.terminate()
        process.join(5)
        if process.is_alive():
            process.kill()
            process.join(5)


async def launch(path):
    start = time.perf_counter()
    with socket.socket() as sock:
        if os.name == "nt":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", 8021))
        process = CTX.Process(target=serve, args=(sock, path))
        process.start()
    try:
        async with httpx.AsyncClient(
            base_url=BASE, trust_env=False, timeout=1
        ) as client:
            while process.is_alive() and time.perf_counter() - start < 60:
                try:
                    health = await client.get("/health")
                    if health.is_success and health.json().get("simulation"):
                        return process, round((time.perf_counter() - start) * 1000, 2)
                except httpx.TransportError:
                    pass
                await asyncio.sleep(0.08)
        raise RuntimeError("Disposable simulation backend did not start")
    except BaseException:
        stop(process)
        raise


def quantiles(data):
    seq = sorted(data)
    return dict(
        n=len(seq),
        **{
            f"p{p}": round(seq[math.ceil(len(seq) * p / 100) - 1], 2) if seq else None
            for p in (50, 95, 99)
        },
    )


async def subscribe(stack, incident, token, revision=0):
    uri = BASE.replace("http:", "ws:") + INC + "/" + incident + "/events"
    ws = await stack.enter_async_context(
        connect(uri, proxy=None, open_timeout=10, close_timeout=1)
    )
    await ws.send(token)
    ack = json.loads(await asyncio.wait_for(ws.recv(), 10))
    require(
        (ack["id"], ack["revision"], ack["kind"]) == (incident, revision, "snapshot"),
        "Wrong WS snapshot",
    )
    return ws


async def delivered(ws, incident, revision, kind):
    while True:
        frame = json.loads(await asyncio.wait_for(ws.recv(), 10))
        if frame["kind"] != "sync":
            require(
                (frame["id"], frame["revision"], frame["kind"])
                == (incident, revision, kind),
                "Missed WS event",
            )
            return


def command(state, kind, **kwargs):
    return dict(kind=kind, key=uuid4().hex, revision=state["revision"], v=1, **kwargs)


def integrity(path, acknowledged):
    with sqlite3.connect(path) as connection:
        db_ok = connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        foreign_ok = connection.execute("PRAGMA foreign_key_check").fetchone() is None
        rows = connection.execute(
            "SELECT incident,revision,snapshot FROM oq_event ORDER BY incident,revision"
        ).fetchall()
        snapshots = connection.execute(
            "SELECT incident,revision,snapshot FROM oq_incident"
        ).fetchall()
        dupes = connection.execute(
            "SELECT scope,unit FROM oq_claim GROUP BY scope,unit HAVING count(*)>1"
        ).fetchall()
    connection.close()
    seen = {(iid, rev): state for iid, rev, state in rows}
    continuous = all(
        seen.get((iid, rev)) == state for iid, rev, state in snapshots
    ) and all((iid, rev - 1) in seen or rev == 0 for iid, rev, _ in rows)
    lost = sum(key not in seen for key in acknowledged)
    return {
        "integrity": db_ok and foreign_ok and continuous,
        "journal": len(rows),
        "acknowledged": len(acknowledged),
        "lost": lost,
        "duplicate_claims": len(dupes),
    }


class Workload:
    def __init__(self, client, n, rounds, pace):
        self.client = client
        self.n = n
        self.rounds = rounds
        self.pace = pace
        self.latencies = defaultdict(list)
        self.attempts = Counter()
        self.errors = Counter()
        self.acked = set()
        self.fanout = 0

    async def request(self, name, path, token=None, payload=None):
        start = time.perf_counter()
        self.attempts[name] += 1
        response = await self.client.request(
            "POST" if payload else "GET",
            path,
            json=payload,
            headers={"Authorization": token} if token else {},
        )
        if not response.is_success:
            raise RuntimeError(f"{name} HTTP {response.status_code}")
        body = response.json()
        self.latencies[name].append((time.perf_counter() - start) * 1000)
        if payload:
            state = body["state"] if name == "cold_create" else body
            self.acked.add((state["id"], state["revision"]))
        return body

    async def operator(self, index):
        try:
            created = await self.request(
                "cold_create",
                INC,
                payload={"scope": uuid4().hex, "scenario": CASES[index % 4]},
            )
            state = created["state"]
            token = created["token"]
            iid = state["id"]
            path = INC + "/" + iid
            async with AsyncExitStack() as stack:
                sockets = [await subscribe(stack, iid, token) for _ in range(2)]
                for r in range(self.rounds):
                    snap = await self.request("routes", path, token)
                    require(
                        snap == state and snap["scene"]["actions"], "Snapshot diverged"
                    )
                    q = state["decision"]["ask"]
                    require(q, "No distinguishing question")
                    for kind, extra in [
                        (
                            "answer",
                            {"question": q, "answer": "yes" if r % 2 == 0 else "no"},
                        ),
                        ("reset", {}),
                    ]:
                        start = time.perf_counter()
                        next_state = await self.request(
                            kind, path, token, command(state, kind, **extra)
                        )
                        require(
                            next_state["revision"] == state["revision"] + 1,
                            "Revision skipped",
                        )
                        if kind == "answer":
                            require(
                                next_state["decision"]["p"] != state["decision"]["p"],
                                "No evidence update",
                            )
                        await asyncio.gather(
                            *(
                                delivered(ws, iid, next_state["revision"], kind)
                                for ws in sockets
                            )
                        )
                        self.latencies["fanout"].append(
                            (time.perf_counter() - start) * 1000
                        )
                        self.fanout += 2
                        state = next_state
                    if self.pace:
                        await asyncio.sleep(self.pace)
        except (
            httpx.HTTPError,
            WebSocketException,
            OSError,
            RuntimeError,
            AssertionError,
            ValueError,
        ) as exc:
            label = (
                str(exc)
                if isinstance(exc, (RuntimeError, AssertionError))
                else type(exc).__name__
            )
            self.errors[label] += 1


async def measure(db, n, rounds, pace=0):
    proc, start_ms = await launch(db)
    bg = None
    try:
        child = psutil.Process(proc.pid)
        cpu = child.cpu_times()
        rss = child.memory_info().rss
        available = psutil.virtual_memory().available
        async with httpx.AsyncClient(
            base_url=BASE,
            timeout=12,
            trust_env=False,
            limits=httpx.Limits(max_connections=60, max_keepalive_connections=55),
        ) as client:
            workload = Workload(client, n, rounds, pace)
            if pace:
                bg = CTX.Process(target=experiment)
                bg.start()
            start = time.perf_counter()
            jobs = asyncio.gather(*(workload.operator(i) for i in range(n)))
            psutil.cpu_percent()
            last_headroom = start
            while not jobs.done():
                rss = max(rss, child.memory_info().rss)
                available = min(available, psutil.virtual_memory().available)
                if psutil.cpu_percent() < 95:
                    last_headroom = time.perf_counter()
                if time.perf_counter() - last_headroom >= 3:
                    jobs.cancel()
                    await asyncio.gather(jobs, return_exceptions=True)
                    raise RuntimeError("Host CPU at or above 95% for three seconds")
                if available < 512 * MIB:
                    jobs.cancel()
                    await asyncio.gather(jobs, return_exceptions=True)
                    raise MemoryError("Stopping at 512 MiB host headroom")
                await asyncio.wait([jobs], timeout=0.15)
            await jobs
            seconds = time.perf_counter() - start
            final = child.cpu_times()
            rss = max(rss, child.memory_info().rss)
            metrics = (await client.get("/metrics")).raise_for_status().json()
            bg_done = bool(bg and not bg.is_alive() and bg.exitcode == 0)
    finally:
        stop(bg)
        stop(proc)
    total = workload.attempts.total()
    successes = sum(len(workload.latencies[k]) for k in workload.attempts)
    latencies = {name: quantiles(values) for name, values in workload.latencies.items()}
    p95 = latencies.get("answer", {}).get("p95")
    result = dict(
        operators=n,
        rounds=rounds,
        pace_s=pace,
        startup_ms=start_ms,
        duration_s=round(seconds, 2),
        attempts=dict(workload.attempts),
        errors=dict(workload.errors),
        http_error_rate=(total - successes) / total,
        success_rps=round(successes / seconds, 2),
        ws_events=workload.fanout,
        latency_ms=latencies,
        warm_target=bool(p95 is not None and p95 < TARGET),
        cpu_pct=round(
            100 * (final.user + final.system - cpu.user - cpu.system) / seconds, 1
        ),
        peak_rss_mib=round(rss / MIB, 1),
        min_available_mib=round(available / MIB),
        metrics=metrics,
        concurrent_background_trials=500 if bg_done else 0,
        **integrity(db, workload.acked),
    )
    print(
        n, "operators", seconds, "s", latencies, "errors", result["errors"], flush=True
    )
    return result


async def recovery(db):
    async def start(client, sid, scope):
        obj = (
            (await client.post(INC, json={"scope": scope, "scenario": sid}))
            .raise_for_status()
            .json()
        )
        state = obj["state"]
        return INC + "/" + state["id"], {"Authorization": obj["token"]}, state

    proc, _ = await launch(db)
    try:
        async with httpx.AsyncClient(
            base_url=BASE, trust_env=False, timeout=10
        ) as client:
            scope = uuid4().hex
            twins = await asyncio.gather(
                *(start(client, "S49", scope) for _ in range(2))
            )
            race = await asyncio.gather(
                *(
                    client.post(path, headers=h, json=command(s, "approve"))
                    for path, h, s in twins
                )
            )
            require(
                sorted(r.status_code for r in race) == [200, 409],
                "Expected one winning unit",
            )
            winner = next(r.json()["unit"] for r in race if r.is_success)
            path, h, _ = twins[next(i for i, r in enumerate(race) if not r.is_success)]
            loser = (await client.get(path, headers=h)).raise_for_status().json()
            alternative = loser["scene"]["actions"][loser["decision"]["best"]]["unit"]
            require(winner != alternative, "Reassigned a claimed unit")
            path, h, s = await start(client, "S50", uuid4().hex)
            iid = s["id"]
            for kind in ["share", "tick", "stale"]:
                extra = (
                    {"seconds": s["decision"]["window"]["usable"] - 0.5}
                    if kind == "tick"
                    else {}
                )
                cmd = command(s, kind, **extra)
                s = (
                    (await client.post(path, headers=h, json=cmd))
                    .raise_for_status()
                    .json()
                )
            require(
                s["stale"] and s["phase"] == "hold" and s["progress"] > 0,
                "Movement failed to freeze",
            )
    finally:
        stop(proc)
    proc, ms = await launch(db)
    try:
        async with (
            httpx.AsyncClient(base_url=BASE, trust_env=False, timeout=10) as client,
            AsyncExitStack() as stack,
        ):
            sockets = [
                await subscribe(stack, iid, h["Authorization"], s["revision"])
                for _ in range(2)
            ]
            same = (await client.get(path, headers=h)).raise_for_status().json()
            replay = (
                (
                    await client.get(
                        path + "/history?revision=" + str(s["revision"]), headers=h
                    )
                )
                .raise_for_status()
                .json()
            )
            require(same == s == replay, "Restart or replay diverged")
            for revision in [0, s["revision"]]:
                stale = command(s, "approve") | {"revision": revision}
                require(
                    (await client.post(path, headers=h, json=stale)).status_code == 409,
                    "Stale approval accepted",
                )
            sync = command(s, "recover")
            recovered = (
                (await client.post(path, headers=h, json=sync))
                .raise_for_status()
                .json()
            )
            await asyncio.gather(
                *(
                    delivered(ws, iid, recovered["revision"], "recover")
                    for ws in sockets
                )
            )
            require(
                not recovered["stale"] and recovered["progress"] == s["progress"],
                "Unapproved movement",
            )
            retry = (
                (await client.post(path, headers=h, json=sync))
                .raise_for_status()
                .json()
            )
            require(recovered == retry, "Duplicate command committed twice")
            history = (
                (await client.get(path + "/history", headers=h))
                .raise_for_status()
                .json()
            )
            require(
                [e["revision"] for e in history] == list(range(5)),
                "Non-contiguous recovery history",
            )
    finally:
        stop(proc)
    return dict(
        S49={
            "winners": 1,
            "rejections": 1,
            "alternative": alternative,
            "claimed": winner,
        },
        S50={
            "restart_ms": ms,
            "subscribers": len(sockets),
            "replay": True,
            "duplicate_replayed": True,
            "stale_rejections": 2,
            "revision": recovered["revision"],
            "frozen_progress_s": s["progress"],
        },
        **integrity(db, {(iid, i) for i in range(5)}),
    )


def graph_stats(sid):
    f = json.loads(
        (ROOT / "data" / "scenarios" / (sid + ".json")).read_text(encoding="utf8")
    )
    return {
        "nodes": len(f["graph"]["nodes"]),
        "edges": len(f["graph"]["edges"]),
        "checksum": f["checksum"],
    }


async def run(quick):
    if psutil.virtual_memory().available < 900 * MIB:
        raise MemoryError("Less than 900 MiB available before load")
    parent = ROOT / "artifacts"
    parent.mkdir(exist_ok=True)
    out = parent / "quick-load.json" if quick else ROOT / "docs" / "load.json"
    files = sorted((ROOT / "backend" / "app").rglob("*.py"))
    code = hashlib.sha256(
        b"".join(p.read_bytes().replace(b"\r\n", b"\n") for p in files)
    ).hexdigest()
    report = {
        "utc": datetime.now(UTC).isoformat(),
        "simulation": True,
        "quick": quick,
        "target_ms": TARGET,
        "cpu": platform.processor(),
        "logical_cpus": psutil.cpu_count(),
        "ram_mib": int(psutil.virtual_memory().total / MIB),
        "os": platform.platform(),
        "python": platform.python_version(),
        "backend_sha256": code,
        "graphs": {sid: graph_stats(sid) for sid in CASES + ["S49", "S50"]},
        "runs": [],
    }
    with tempfile.TemporaryDirectory(prefix="local-load-", dir=parent) as folder:
        directory = Path(folder)
        for n in [1, 10] if quick else [1, 10, 25, 50]:
            row = await measure(directory / f"{n}.db", n, 2 if quick else 8)
            report["runs"].append(row)
            (parent / "latest-load-progress.json").write_text(
                json.dumps(report, indent=2), encoding="utf8"
            )
        if not quick:
            report["soak"] = await measure(directory / "soak.db", 4, 240, 0.25)
        report["recovery"] = await recovery(directory / "recovery.db")
    runs = report["runs"] + ([report["soak"]] if not quick else [])
    report["target_met"] = next(r["warm_target"] for r in runs if r["operators"] == 10)
    report["passed"] = all(
        r["integrity"]
        and not r["lost"]
        and not r["duplicate_claims"]
        and not r.get("errors")
        for r in [*runs, report["recovery"]]
    ) and (quick or report["soak"]["concurrent_background_trials"] > 0)
    out.write_text(json.dumps(report, indent=2), encoding="utf8")
    require(report["passed"], "Review load errors")
    print("Measurements", out, "Warm target", report["target_met"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quick", action="store_true")
    asyncio.run(run(parser.parse_args().quick))
