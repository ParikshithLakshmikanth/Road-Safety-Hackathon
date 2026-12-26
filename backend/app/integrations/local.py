"""Optional offline Qwen wording and evidence-order smoke test, never dispatch."""

import argparse
import hashlib
import json
import os
import secrets
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from zipfile import ZipFile

import httpx

from .models import Profile, assist

MODEL = Path(".local/qwen.gguf")
MODEL_SHA = "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"
MODEL_URL = (
    "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/"
    "qwen2.5-0.5b-instruct-q4_k_m.gguf"
)
ARCHIVE = Path(".local/llama.zip")
ARCHIVE_SHA = "6581956c33d377e206cb29090cbc36266412b47c2e9a20f710739e7f1ab3957a"
ARCHIVE_URL = (
    "https://github.com/ggml-org/llama.cpp/releases/download/b13712/"
    "llama-b13712-bin-win-cpu-x64.zip"
)


def check(path, digest):
    with path.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != digest:
            raise ValueError("Model or binary checksum mismatch")


def fetch(url, file, limit, expected):
    file.parent.mkdir(exist_ok=True)
    if not file.exists():
        tmp = file.with_suffix(".partial")
        with httpx.Client(trust_env=False, timeout=60) as client:
            for _ in range(5):
                if not url.startswith("https://"):
                    raise ValueError("Expected a secure URL")
                with client.stream("GET", url) as response:
                    if response.is_redirect:
                        url = str(response.next_request.url)
                        continue
                    response.raise_for_status()
                    with tmp.open("wb") as output:
                        for block in response.iter_bytes(65536):
                            if output.tell() + len(block) > limit:
                                raise ValueError("Dependency too large")
                            output.write(block)
                    check(tmp, expected)
                    tmp.replace(file)
                    break
    check(file, expected)


def prepare():
    fetch(MODEL_URL, MODEL, 491400032, MODEL_SHA)
    if os.name == "nt":
        fetch(ARCHIVE_URL, ARCHIVE, 27791311, ARCHIVE_SHA)
        if not Path(".local/llama").exists():
            with ZipFile(ARCHIVE) as bundle:
                bundle.extractall(".local/llama")
    elif not shutil.which("llama-server"):
        raise RuntimeError("Install llama.cpp b13712 and expose llama-server on PATH")
    print("Local profile prepared")


def smoke():
    check(MODEL, MODEL_SHA)
    executable = ".local/llama/llama-server.exe" if os.name == "nt" else "llama-server"
    if os.name == "nt":
        check(ARCHIVE, ARCHIVE_SHA)
        # Recheck native code before running an extracted dependency.
        with ZipFile(ARCHIVE) as bundle:
            for path in Path(".local/llama").iterdir():
                if path.suffix.lower() in {".dll", ".exe"}:
                    check(path, hashlib.sha256(bundle.read(path.name)).hexdigest())
    with tempfile.TemporaryDirectory(dir=".local") as root:
        secret = secrets.token_urlsafe()
        key = Path(root) / "secret"
        key.write_text(secret, encoding="ascii")
        key.chmod(0o600)
        cmd = [
            executable,
            "--offline",
            "--host",
            "127.0.0.1",
            "--port",
            "58003",
            "--threads",
            "2",
            "--ctx-size",
            "2048",
            "--parallel",
            "1",
            "--gpu-layers",
            "0",
            "--alias",
            "oq-qwen",
            "--no-ui",
            "--no-slots",
            "--no-ui-mcp-proxy",
            "--api-key-file",
            str(key),
            "-m",
            str(MODEL),
        ]
        server = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            with httpx.Client(trust_env=False, timeout=2) as client:
                for _ in range(60):
                    if server.poll() is not None:
                        raise RuntimeError(
                            "Local model failed to start. Check port 58003 and binary support."
                        )
                    try:
                        response = client.get(
                            "http://127.0.0.1:58003/v1/models",
                            headers={"Authorization": "Bearer " + secret},
                        )
                        if (
                            response.status_code == 200
                            and response.json()["data"][0]["id"] == "oq-qwen"
                        ):
                            break
                    except httpx.HTTPError:
                        pass
                    time.sleep(0.5)
                else:
                    raise TimeoutError("Local model startup timed out")
            profile = Profile("local", "oq-qwen", secret)
            print(json.dumps(assist(profile)))
            for lang in ("hi", "or", "kn"):
                print(lang, "unreviewed", json.dumps(assist(profile, "wording", lang)))
        finally:
            server.terminate()
            server.wait(timeout=15)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "smoke"])
    if parser.parse_args().action == "prepare":
        prepare()
    else:
        smoke()
