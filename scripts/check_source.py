"""Fail for accidental secret material and private fixtures in browser assets."""

import re
import subprocess
from pathlib import Path

tracked = (
    subprocess.check_output(["git", "ls-files", "-z"]).decode().strip("\0").split("\0")
)
problems = []
for name in tracked:
    f = Path(name)
    if (
        f.name == ".env"
        or ".local" in f.parts
        or f.suffix in {".db", ".sqlite", ".pem", ".key", ".pfx"}
    ):
        problems.append(name)
    if not f.exists() or f.suffix in {".gz", ".osm"}:
        continue
    content = f.read_bytes()
    for pattern in (
        rb"-----BEGIN [A-Z ]*PRIVATE KEY-----",
        rb"(sk-[a-zA-Z0-9_-]{32,}|gh[pousr]_[a-zA-Z0-9]{32,}|AKIA[A-Z0-9]{16})",
        rb"postgresql://[^:@/]+:[a-zA-Z0-9]{20,}@",
    ):
        if re.search(pattern, content):
            problems.append(name)
for f in Path("frontend/dist").rglob("*.js"):
    if any(
        word in f.read_bytes()
        for word in (
            b'"branch_seconds"',
            b'"oracle":',
            b'"truth":',
            b"oq_admin",
            b"OQ_PROVIDER_TOKEN",
        )
    ):
        problems.append(str(f))
if problems:
    raise SystemExit("Review potentially sensitive files " + str(set(problems)))
print(f"Checked {len(tracked)} tracked paths and production JS. Pattern scan only.")
