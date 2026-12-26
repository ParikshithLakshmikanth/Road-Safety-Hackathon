"""Clean Linux image, no native environment or existing incident DB required."""

import json
import os
import subprocess
import time
from pathlib import Path

import httpx
from playwright.sync_api import expect, sync_playwright


def main():
    origin = "http://127.0.0.1:8028"
    cmd = [
        "docker",
        "compose",
        "run",
        "-d",
        "--no-deps",
        "-p",
        "127.0.0.1:8028:8017",
        "-e",
        "OQ_ORIGINS=" + origin,
        "-e",
        "DATABASE_URL=sqlite:////tmp/clean.db",
        "app",
    ]
    cid = subprocess.check_output(cmd, text=True).strip().splitlines()[-1]
    if len(cid) != 64 or not all(c in "0123456789abcdef" for c in cid):
        raise RuntimeError("Unexpected Docker container id")
    try:
        with httpx.Client(trust_env=False, timeout=3) as client:
            for _ in range(60):
                try:
                    if client.get(origin + "/ready").json()["ready"]:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.5)
            else:
                subprocess.run(["docker", "logs", "--tail", "40", cid], check=False)
                raise RuntimeError("Clean container failed to start")
            assert len(client.get(origin + "/api/v1/catalog").json()["items"]) == 50
            assert (
                client.get(origin + "/api/v1/analytics/summary/heldout").json()[
                    "trials"
                ]
                == 4000
            )
        with sync_playwright() as pw:
            b = pw.chromium.launch(channel=os.environ.get("OQ_BROWSER", "chrome"))
            p = b.new_page()
            p.goto(origin, wait_until="networkidle")
            expect(p.get_by_test_id("recommend")).to_have_text("Lower road")
            p.locator("[data-answer=yes]").click(timeout=5000)
            expect(p.get_by_test_id("recommend")).to_have_text("Flyover deck")
            p.screenshot(path="artifacts/clean-container.png")
            launched = []
            errors = []
            p.on("pageerror", lambda error: errors.append(str(error)))
            p.on("requestfailed", lambda req: errors.append(req.url.split("?")[0]))
            for i in range(1, 51):
                sid = f"S{i:02d}"
                p.get_by_role("button", name="Scenarios", exact=True).click()
                with p.expect_response(origin + "/api/v1/incidents") as request:
                    p.locator(f'button[data-case="{sid}"]').click()
                assert (
                    request.value.ok
                    and request.value.json()["state"]["scenario"] == sid
                )
                p.locator(f'[data-scenario="{sid}"][data-revision="0"]').wait_for(
                    timeout=8000
                )
                p.locator(".connected").wait_for(timeout=8000)
                launched.append(sid)
            assert not errors, errors
            Path("docs/container.json").write_text(
                json.dumps(
                    {
                        "simulation": True,
                        "ready": True,
                        "cases": 50,
                        "launched": launched,
                        "client": b.version,
                        "route_change": True,
                        "image": subprocess.check_output(
                            ["docker", "inspect", "--format", "{{.Image}}", cid],
                            text=True,
                        ).strip(),
                    },
                    indent=2,
                )
            )
            print(
                "Verified clean container, 50 cases, analytics and S01 answer",
                b.version,
            )
            b.close()
    finally:
        subprocess.run(["docker", "stop", "--timeout", "6", cid], check=True)
        subprocess.run(["docker", "rm", cid], check=True)


if __name__ == "__main__":
    main()
