"""OneQuestion launcher. Run from an unprivileged Python 3.15 installation."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
VENV = ROOT / ".venv"
PY = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
ART = ROOT / "artifacts"
LOCAL = ROOT / ".local"
WEB = ROOT / "frontend"
NPM = shutil.which("npm.cmd" if os.name == "nt" else "npm")
MARK = LOCAL / "server"


def run(*cmd, cwd=ROOT):
    print("+", *cmd, flush=True)
    subprocess.run(cmd, cwd=cwd, check=True)


def module(name, *args):
    run(PY, "-m", name, *args)


def digest(files):
    h = hashlib.sha256()
    for path in sorted(files):
        if path.is_file():
            h.update(path.read_bytes())
    return h.hexdigest()


def changed(marker, files, job, force=False):
    key = digest(files)
    if force or not marker.exists() or marker.read_text() != key:
        job()
        marker.write_text(key)


def setup(build=True):
    if sys.version_info[:2] != (3, 15):
        raise SystemExit("Use Python 3.15 for the pinned wheels")
    if not PY.exists():
        run(sys.executable, "-m", "venv", VENV)
    changed(
        VENV / "oq-lock",
        [ROOT / "requirements.txt"],
        lambda: module(
            "pip", "install", "--only-binary=:all:", "-r", "requirements.txt"
        ),
    )
    if not build:
        return
    if not NPM or not shutil.which("node"):
        raise SystemExit("Install Node 26 and npm")
    if (
        int(
            subprocess.check_output(
                ["node", "-p", 'process.versions.node.split(".")[0]']
            )
        )
        < 22
    ):
        raise SystemExit("Use Node 26")
    lock = WEB / "package-lock.json"
    changed(
        WEB / "node_modules/.oq-lock",
        [lock],
        lambda: run(NPM, "ci", "--no-fund", "--no-audit", cwd=WEB),
    )
    changed(
        LOCAL / "bundle",
        list((WEB / "src").rglob("*"))
        + [lock, WEB / "index.html", WEB / "tsconfig.json", WEB / "vite.config.ts"],
        lambda: run(NPM, "run", "build", cwd=WEB),
        not (WEB / "dist/index.html").exists(),
    )


def demo_running():
    import socket

    with socket.socket() as sock:
        sock.settimeout(1)
        return sock.connect_ex(("127.0.0.1", 8017)) == 0


def compose_running():
    if not shutil.which("docker"):
        return False
    result = subprocess.run(
        ["docker", "compose", "ps", "--status", "running", "--quiet", "app"],
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    return result.returncode == 0 and bool(result.stdout.strip())


def persistent_demo():
    if not shutil.which("docker"):
        raise SystemExit(
            "Start Docker Desktop or use python run.py and keep its terminal open."
        )
    if demo_running() and not compose_running():
        raise SystemExit(
            "Port 8017 is busy. Stop the foreground demo with python run.py stop before switching profiles."
        )
    run(
        "docker",
        "compose",
        "up",
        "-d",
        "--build",
        "--wait",
        "--wait-timeout",
        "120",
        "app",
    )
    print(
        "OneQuestion is ready at http://127.0.0.1:8017. Docker keeps it running after this terminal closes. Use python run.py stop to stop it."
    )


def serve():
    import asyncio

    import uvicorn

    from backend.app.api import app

    async def main():
        config = uvicorn.Config(
            app,
            host="127.0.0.1",
            port=8017,
            access_log=False,
            ws_max_size=2048,
            timeout_graceful_shutdown=5,
        )
        server = uvicorn.Server(config)
        job = asyncio.create_task(server.serve())
        while not server.started and not job.done():
            await asyncio.sleep(0.15)
        if job.done():
            return await job
        key = uuid.uuid4().hex
        MARK.write_text(key)
        stop = LOCAL / ("stop-" + key)
        try:
            while not job.done():
                if stop.exists():
                    server.should_exit = True
                await asyncio.sleep(0.25)
            await job
        finally:
            if MARK.exists() and MARK.read_text() == key:
                MARK.unlink()
            stop.unlink(missing_ok=True)

    asyncio.run(main())


def reset():
    import socket

    with socket.socket() as sock:
        if MARK.exists() or sock.connect_ex(("127.0.0.1", 8017)) == 0:
            raise SystemExit("Stop the local demo before resetting")
    db = LOCAL / "demo.db"
    if not db.exists():
        return
    import sqlite3

    with sqlite3.connect(db) as conn:
        if not conn.execute(
            "select 1 from sqlite_master where name='oq_migrations'"
        ).fetchone():
            raise SystemExit("Unrecognised file")
    conn.close()
    backup = LOCAL / ("reset-" + uuid.uuid4().hex)
    backup.mkdir()
    for suffix in ("", "-wal", "-shm"):
        path = LOCAL / ("demo.db" + suffix)
        if path.exists():
            path.rename(backup / path.name)
    print("Archived previous demo", backup)


def verify():
    from scripts.release import fingerprint

    source = fingerprint()
    (ART / "native.json").unlink(missing_ok=True)
    run(NPM, "run", "build", cwd=WEB)
    run(
        NPM,
        "test",
        "--",
        "--reporter=json",
        "--outputFile=../artifacts/components.json",
        cwd=WEB,
    )
    module("pip", "check")
    module("ruff", "check", "backend", "experiments", "scripts", "tests", "run.py")
    module(
        "pytest",
        "-q",
        "--tb=short",
        "--basetemp=.local/tests-" + uuid.uuid4().hex,
        "--junitxml=artifacts/tests.xml",
        "tests",
    )
    module("scripts.schema")
    cli = (
        WEB
        / "node_modules/.bin"
        / ("openapi-typescript.cmd" if os.name == "nt" else "openapi-typescript")
    )
    run(cli, "../docs/openapi.json", "-o", "../artifacts/client.d.ts", cwd=WEB)
    if (ART / "client.d.ts").read_text(encoding="utf8") != (
        WEB / "src/api.d.ts"
    ).read_text(encoding="utf8"):
        raise SystemExit("Generated client is stale")
    module("scripts.validate")
    module("scripts.browser")
    module("scripts.experience")
    module("scripts.validate", "--ui")
    (ART / "native.json").write_text(json.dumps({"source_sha256": source}))
    module("scripts.release")


def full():
    from scripts.release import fingerprint

    source = fingerprint()
    (ART / "integration.json").unlink(missing_ok=True)
    if not shutil.which("docker"):
        raise SystemExit("Docker with Linux containers is required")
    run("docker", "version")
    run("docker", "compose", "build", "app")
    module("scripts.container_smoke")
    module("backend.app.persistence.profile", "verify")
    module("scripts.valhalla", "prepare")
    run(
        "docker",
        "compose",
        "--profile",
        "routing",
        "up",
        "-d",
        "--wait",
        "--force-recreate",
        "valhalla",
    )
    module("scripts.valhalla", "benchmark")
    run(
        "docker",
        "compose",
        "--profile",
        "scale",
        "--profile",
        "routing",
        "stop",
        "db",
        "valhalla",
    )
    module("backend.app.geospatial.osm")
    module("experiments.run", "all")
    module("scripts.load")
    for package in ("speech", "local"):
        if package == "speech":
            module(
                "pip",
                "install",
                "--only-binary=:all:",
                "-r",
                "backend/app/integrations/speech.txt",
            )
        for command in ("prepare", "smoke"):
            module("backend.app.integrations." + package, command)
    (ART / "integration.json").write_text(
        json.dumps(
            {
                "source_sha256": source,
                "postgis": True,
                "valhalla": True,
                "local": True,
                "whisper": True,
                "docker": True,
            }
        )
    )
    module("scripts.release", "--full")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action",
        nargs="?",
        default="demo",
        choices=[
            "setup",
            "demo",
            "start",
            "stop",
            "reset",
            "dev",
            "verify",
            "full",
            "profiles",
            "cases",
            "browser",
            "load",
            "evaluate",
            "roads",
            "migrate",
            "scale",
            "release",
            "_serve",
        ],
    )
    args = parser.parse_args()
    ART.mkdir(exist_ok=True)
    LOCAL.mkdir(exist_ok=True)
    a = args.action
    if a == "_serve":
        serve()
    elif a == "start":
        persistent_demo()
    elif a == "demo" and demo_running():
        if compose_running():
            print(
                "OneQuestion is already running in Docker at http://127.0.0.1:8017. Use python run.py stop before changing profiles."
            )
        elif MARK.exists():
            print(
                "OneQuestion is already running at http://127.0.0.1:8017. Keep the original terminal open."
            )
        else:
            raise SystemExit(
                "Port 8017 is occupied. Check the existing service before starting OneQuestion."
            )
    elif a == "stop":
        if compose_running():
            run("docker", "compose", "stop", "app")
        elif MARK.exists():
            key = MARK.read_text()
            if uuid.UUID(hex=key).hex != key:
                raise SystemExit("Invalid launcher marker")
            (LOCAL / ("stop-" + key)).touch()
            for _ in range(50):
                if not MARK.exists():
                    break
                time.sleep(0.2)
            if MARK.exists():
                raise SystemExit(
                    "Launcher did not acknowledge. Check the original terminal."
                )
        else:
            print("No active launcher")
    elif a == "reset":
        reset()
    else:
        setup(a in {"demo", "dev", "setup", "browser", "scale", "verify", "full"})
        if a == "demo":
            print(
                "Foreground demo. Keep this terminal open while using the browser. For a detached Docker demo use python run.py start.",
                flush=True,
            )
            run(PY, "run.py", "_serve")
        if a == "dev":
            run(NPM, "run", "dev", cwd=WEB)
        if a in ("verify", "full"):
            verify()
        if a in ("full", "profiles"):
            full()
        if a == "cases":
            module("scripts.validate")
        if a == "browser":
            module("scripts.validate")
            module("scripts.browser")
            module("scripts.experience")
            module("scripts.validate", "--ui")
        if a == "load":
            module("scripts.load")
        if a == "evaluate":
            module("experiments.run", "all")
        if a == "roads":
            module("backend.app.geospatial.osm")
        if a == "migrate":
            run(PY, "-c", "from backend.app.api import app")
        if a == "scale":
            module("backend.app.persistence.profile", "run")
        if a == "release":
            module("scripts.release")
