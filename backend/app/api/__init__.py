import asyncio
import hashlib
import json
import logging
import math
import re
import secrets
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from threading import Lock
from uuid import uuid4

from anyio import to_thread
from fastapi import FastAPI, Header, HTTPException, WebSocket
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic_settings import BaseSettings, SettingsConfigDict
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.websockets import WebSocketDisconnect

from backend.app.analytics import router
from backend.app.geospatial import Projection
from backend.app.multilingual import packs
from backend.app.persistence import Store
from backend.app.schemas import Command, Event, Incident, Scene, Start
from backend.app.simulation import cached, create, load, project, transition


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = "sqlite:///.local/demo.db"
    oq_origins: str = "http://localhost:8017,http://127.0.0.1:8017,http://localhost:5173,http://127.0.0.1:5173"


def now():
    return datetime.now(UTC).isoformat()


V = "/api/v1"


@lru_cache(maxsize=64)
def road_outline(sid, checksum):
    """Public roads in GPS-relative metres, north up in SVG coordinates."""
    f = load(sid)
    crs = Projection(f["gps"])
    east, north = crs.xy(f["gps"])

    def point(p):
        x, y = crs.xy(p)
        return round(x - east), round(north - y)

    return [
        [point(p) for p in edge["points"]]
        for edge in f["graph"]["edges"]
        if not edge.get("closed")
    ]


def build(url=None):
    settings = Settings()
    store = Store(url or settings.database_url)

    @asynccontextmanager
    async def lifespan(_app):
        limiter = to_thread.current_default_thread_limiter()
        limiter.total_tokens = max(limiter.total_tokens, 64)
        try:
            yield
        finally:
            store.close()

    app = FastAPI(
        title="OneQuestion • synthetic dispatch", version="1.0.0", lifespan=lifespan
    )
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["127.0.0.1", "localhost", "testserver", "app"],
    )
    app.include_router(router, prefix=V)
    clients = defaultdict(set)
    clocks = {}
    lease_lock = Lock()
    stats_lock = Lock()
    times = deque(maxlen=1000)
    stats = {"inflight": 0, "errors": 0, "requests": 0, "expansions": 0}
    app.state.store = store
    origins = settings.oq_origins.split(",")

    @app.middleware("http")
    async def observe(request, call_next):
        origin = request.headers.get("origin")
        if origin and origin not in origins:
            return JSONResponse({"detail": "Origin denied"}, 403)
        if stats["inflight"] >= 80:
            return JSONResponse(
                {"detail": "Overloaded"}, 503, headers={"Retry-After": "2"}
            )
        # Bounded JSON contract: POST mutations require an explicit Content-Length <= 8192 bytes.
        if request.method == "POST" and (
            not request.headers.get("content-length", "").isdigit()
            or int(request.headers["content-length"]) > 8192
        ):
            return JSONResponse({"detail": "Expected bounded JSON"}, 413)
        t = time.perf_counter()
        rid = uuid4().hex
        stats["inflight"] += 1
        try:
            response = await call_next(request)
            response.headers["X-Correlation-ID"] = rid
            response.headers["X-Content-Type-Options"] = "nosniff"
            if request.url.path.startswith(V):
                response.headers["Cache-Control"] = "no-store"
            if response.status_code >= 400:
                stats["errors"] += 1
            return response
        except Exception:
            stats["errors"] += 1
            raise
        finally:
            stats["requests"] += 1
            stats["inflight"] -= 1
            ms = (time.perf_counter() - t) * 1000
            times.append(ms)
            logging.getLogger("oq").info(
                json.dumps({"id": rid, "method": request.method, "ms": round(ms, 2)})
            )

    @app.exception_handler(PermissionError)
    async def denied(req, e):
        return JSONResponse({"detail": "Incident unavailable"}, 403)

    @app.exception_handler(ValueError)
    async def conflict(req, e):
        return JSONResponse({"detail": str(e)}, 409)

    @app.get("/health")
    def health():
        return {"v": 1, "simulation": True}

    @app.get("/ready")
    def ready():
        store.claimed()
        return {"ready": len(catalog()["items"]) == 50}

    @app.get("/metrics")
    def metrics():
        snapshot_times = sorted(times)
        with stats_lock:
            current_stats = dict(stats)
        return {
            **current_stats,
            "contention": store.busy,
            "cache": cached.cache_info()._asdict(),
            "p95_ms": snapshot_times[math.ceil(0.95 * len(snapshot_times)) - 1]
            if snapshot_times
            else None,
            "sockets": sum(map(len, clients.values())),
        }

    @app.get(V + "/catalog")
    def catalog():
        items = []
        for i in range(1, 51):
            try:
                f = load(f"S{i:02}")
            except FileNotFoundError:
                continue
            items.append(
                {
                    k: f[k]
                    for k in (
                        "id",
                        "title",
                        "environment",
                        "ambiguity",
                        "difficulty",
                        "language",
                        "source",
                        "region",
                    )
                }
                | {
                    "fleet": [u["vehicle"] for u in f["graph"]["units"]],
                    "district": f["graph"]["district"],
                    "outline": road_outline(f["id"], f["checksum"]),
                }
            )
        return {"items": items, "packs": packs()}

    @app.get(V + "/corridor")
    def corridor() -> Scene:
        from backend.app.geospatial.osm import real_scene

        return Scene.model_validate(real_scene())

    def blocked(s):
        if s["phase"] in ("complete", "escalated"):
            return s["blocked"]
        return sorted(u for u, id in store.claimed(s["scope"]).items() if id != s["id"])

    def visible(s):
        v = project(s)
        with stats_lock:
            stats["expansions"] += v["scene"]["expansions"]
        return Incident.model_validate(v)

    @app.post(V + "/incidents")
    def start(body: Start, authorization: str | None = Header(None)):
        # A browser keeps one random capability for an explicit retry. A
        # dropped creation response must not produce a second incident.
        if authorization is not None and not re.fullmatch(
            "[0-9a-f]{64}", authorization
        ):
            raise HTTPException(422, "Invalid launch capability")
        token = authorization or secrets.token_urlsafe()
        identifier = (
            hashlib.sha256(b"onequestion-start-v1\0" + token.encode()).hexdigest()[:32]
            if authorization
            else uuid4().hex
        )
        s = create(identifier, body.scenario, body.scope)
        s.update(updated=now(), blocked=blocked(s))
        snap = visible(s)
        prior = store.create(s["id"], token, s, resume=bool(authorization))
        if prior is not None:
            prior["blocked"] = blocked(prior)
            snap = visible(prior)
        return {"token": token, "state": snap}

    path = V + "/incidents/{id}"

    @app.get(path)
    def snapshot(id: str, authorization: str = Header()) -> Incident:
        s = store.get(id, authorization)
        s["blocked"] = blocked(s)
        return visible(s)

    @app.get(path + "/history")
    def replay(id: str, authorization: str = Header(), revision: int | None = None):
        h = store.history(id, authorization)
        if revision is not None:
            if not 0 <= revision < len(h):
                raise HTTPException(404, "Revision not found")
            return visible(h[revision]["state"])
        return [
            {
                "revision": r["state"]["revision"],
                "elapsed": r["state"]["elapsed"],
                "message": r["state"]["message"],
                "utc": r["utc"],
                "kind": r["command"]["kind"],
                "p": r["state"]["p"],
                "phase": r["state"]["phase"],
                "approval": r["state"]["approval"],
            }
            for r in h
        ]

    def save(id, token, body):
        cmd = body.model_dump()
        old, s, claims = store.prepare(id, token, body.key, cmd)
        if old is not None:
            return visible(old)
        if s["revision"] != body.revision:
            raise ValueError("Stale revision • refresh")
        unavailable = (
            s["blocked"]
            if body.kind != "reset" and s["phase"] in ("complete", "escalated")
            else sorted(u for u, owner in claims.items() if owner != s["id"])
        )
        if (
            (not s["unit"] or s["phase"] == "discovered")
            and body.kind in ("approve", "override", "share")
            and body.value != ",".join(unavailable)
        ):
            raise ValueError("Fleet changed • review new ranking")
        if body.kind == "tick":
            with lease_lock:
                stamp = time.monotonic()
                for previous in [
                    i for i, (_, expiry) in clocks.items() if expiry <= stamp
                ]:
                    clocks.pop(previous)
                if id in clocks and clocks[id][0] != body.source:
                    raise ValueError("Clock active in another tab")
                if body.value == "auto":
                    clocks[id] = (body.source, stamp + 2.5)
        else:
            with lease_lock:
                clocks.pop(id, None)
        s["blocked"] = unavailable
        new = transition(s, body)
        new["updated"] = now()
        if not new["unit"]:
            new["blocked"] = unavailable
        result = visible(new)
        unit = None if new["phase"] in ("complete", "escalated") else new["unit"]
        stored = store.save(
            id, token, s["revision"], body.key, cmd, new, unit, s["scope"]
        )
        return result if new == stored else visible(stored)

    @app.post(path)
    async def update(id: str, body: Command, authorization: str = Header()) -> Incident:
        result = await run_in_threadpool(save, id, authorization, body)
        for queue in tuple(clients.get(id, ())):
            if queue.full():
                queue.get_nowait()
            queue.put_nowait(Event(id=id, revision=result.revision, kind=body.kind))
        return result

    @app.websocket(path + "/events")
    async def events(ws: WebSocket, id: str):
        if ws.headers.get("origin") and ws.headers["origin"] not in origins:
            await ws.close(code=1008)
            return
        await ws.accept()
        q = asyncio.Queue(maxsize=8)
        try:
            token = await asyncio.wait_for(ws.receive_text(), 5)
            s = await run_in_threadpool(store.get, id, token)
            clients[id].add(q)
            await ws.send_text(
                Event(id=id, kind="snapshot", revision=s["revision"]).model_dump_json()
            )
            disconnect = asyncio.create_task(ws.receive())
            try:
                while True:
                    pending = asyncio.create_task(q.get())
                    ready, _ = await asyncio.wait(
                        [pending, disconnect],
                        timeout=10,
                        return_when=asyncio.FIRST_COMPLETED,
                    )
                    if pending not in ready:
                        pending.cancel()
                    if disconnect in ready:
                        return
                    if pending in ready:
                        item = pending.result()
                    else:
                        s = await run_in_threadpool(store.get, id, token)
                        item = Event(id=id, kind="sync", revision=s["revision"])
                    await asyncio.wait_for(ws.send_text(item.model_dump_json()), 4)
            finally:
                disconnect.cancel()
                pending.cancel()
        except PermissionError:
            await ws.close(code=1008)
        except (TimeoutError, OSError, RuntimeError, WebSocketDisconnect):
            pass
        finally:
            clients[id].discard(q)
            if not clients[id]:
                clients.pop(id, None)

    dist = Path(__file__).resolve().parents[3] / "frontend/dist"
    if dist.exists():
        app.mount("/", StaticFiles(directory=dist, html=True))
    return app


app = build()
