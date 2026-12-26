"""Local disposable profile. Never target a user-supplied test database by default."""

import argparse
import os
import secrets
import subprocess
import sys
from pathlib import Path

from . import Store


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action",
        choices=["prepare", "verify", "stop", "run", "backup", "restore", "migrate"],
    )
    parser.add_argument("path", nargs="?", type=Path)
    args = parser.parse_args()
    if args.action in {"backup", "restore", "migrate"}:
        if args.action != "migrate" and not args.path:
            parser.error("Supply a path argument")
        db = Store(os.environ["DATABASE_URL"])
        if args.action != "migrate":
            print(getattr(db, args.action)(args.path))
        return
    compose = ["docker", "compose", "--profile", "scale"]
    if args.action == "stop":
        subprocess.run([*compose, "stop", "db"], check=True)
        return
    local = Path(".local")
    local.mkdir(exist_ok=True)
    for name in ("oq_admin", "oq_app"):
        path = local / name
        if not path.exists():
            with path.open("x", encoding="ascii") as output:
                path.chmod(0o600)
                output.write(secrets.token_hex(32))
    password = (local / "oq_app").read_text(encoding="ascii")
    subprocess.run(
        [*compose, "up", "-d", "--wait", "--wait-timeout", "120", "db"], check=True
    )
    url = f"postgresql://oq_app:{password}@127.0.0.1:55437/oq"
    Store(url)
    if args.action == "verify":
        os.environ["OQ_TEST_POSTGRES"] = url
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "--tb=short",
                "--basetemp=.local/pg-test-" + secrets.token_hex(6),
                "tests/test_persistence.py",
            ],
            check=True,
        )
    if args.action == "run":
        os.environ["DATABASE_URL"] = url
        subprocess.run(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "backend.app.api:app",
                "--host",
                "127.0.0.1",
                "--port",
                "8017",
            ],
            check=True,
        )


if __name__ == "__main__":
    main()
