"""Drive real UI controls against an isolated SQLite journal and a private Chrome context."""

import argparse
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

import httpx
from playwright.sync_api import expect, sync_playwright

BASE = "http://127.0.0.1:8022"
ART = Path("artifacts")
OUT = Path("docs/browser.json")


def serve(db):
    env = {**os.environ, "DATABASE_URL": "sqlite:///" + str(db), "OQ_ORIGINS": BASE}
    with (ART / "browser-server.log").open("ab") as log:
        worker = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "backend.app.api:app",
                "--port",
                "8022",
                "--no-access-log",
            ],
            env=env,
            stdout=log,
            stderr=log,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    with httpx.Client(trust_env=False) as client:
        for _ in range(120):
            if worker.poll() != None:
                raise RuntimeError("Server unavailable, see browser-server.log")
            try:
                if client.get(BASE + "/ready").json()["ready"]:
                    return worker
            except httpx.HTTPError:
                pass
            time.sleep(0.15)
    worker.terminate()
    raise RuntimeError("Server startup timeout")


def btn(p, label):
    return p.get_by_role("button", name=label, exact=True)


def select_case(p, sid):
    btn(p, "Scenarios").click()
    p.locator(f'[data-case="{sid}"]').click()
    p.locator(f'[data-scenario="{sid}"][data-revision="0"]').wait_for()
    p.locator(".connected").wait_for()


def walk(p, sid, branch, gl):
    trace = json.loads(
        (ART / "traces" / f"{sid}-{branch}.json").read_text(encoding="utf8")
    )
    select_case(p, sid)
    if gl:
        btn(p, "Leaflet").click()
        p.locator(".maplibregl-marker .unitpin").first.wait_for()
        assert p.locator(".map").get_attribute("data-renderer") == "MapLibre"
    btn(p, "Compare").click()
    expect(p.get_by_text("Counterfactual lab")).to_be_visible()
    assert "Total arrival" in p.locator(".inspect").inner_text()
    btn(p, "Decision").click()
    initial = p.get_by_test_id("recommend").inner_text()
    for step in trace["events"][1:]:
        cmd = step["command"]
        k = cmd["kind"]
        if k in ("change", "review", "withdraw", "stale", "recover"):
            btn(p, "Incident").click()
            if k == "review":
                p.get_by_placeholder("Record a reason").fill(cmd["reason"])
                btn(p, "Record review").click()
            elif k == "change":
                btn(p, cmd["value"]).click()
            elif k == "withdraw":
                btn(p, "Withdraw " + cmd["value"]).click()
            else:
                btn(p, "Stale telemetry" if k == "stale" else "Resynchronise").click()
        elif k == "language":
            p.get_by_label("Caller language").select_option(cmd["language"])
        elif k == "script":
            btn(p, "Scripted" if branch == "script" else "Alternate").click()
        elif k == "share":
            btn(p, "Start shared path").click()
        elif k == "approve":
            p.locator(".primary").click()
        elif k == "override":
            btn(p, "Engine").click()
            p.locator(".inspect button").nth(1 + cmd["action"]).click()
            p.get_by_placeholder("Record a reason").fill(cmd["reason"])
            btn(p, "Override and commit").click()
        elif k == "escalate":
            btn(p, "Escalate").click()
        elif k == "tick":
            if cmd["seconds"] == 600:
                btn(p, "Advance to arrival").click()
            else:
                p.get_by_label("Simulation speed").select_option(str(cmd["seconds"]))
                btn(p, "Step").click()
        else:
            raise AssertionError(k)
        p.locator(
            f'[data-revision="{step["revision"]}"][data-phase="{step["phase"]}"]'
        ).wait_for()
        btn(p, "Decision").click()
        if step["phase"] == "discovered":
            if sid == "S01":
                p.screenshot(path=str(ART / "recovery-review.png"))
            expect(
                p.get_by_text("Wrong approach confirmed", exact=True)
            ).to_be_visible()
            expect(p.locator(".primary")).to_contain_text("recovery")
        if k == "script" and sid == "S01" and branch == "script":
            assert initial != p.get_by_test_id("recommend").inner_text()
        if k == "script":
            observed = p.locator(".chance strong").all_text_contents()
            assert len(observed) == len(step["belief"])
            assert all(
                abs(int(v[:-1]) - 100 * prob) <= 0.501
                for v, prob in zip(observed, step["belief"])
            )
    assert p.locator(".workspace").get_attribute("data-phase") == trace["phase"]
    p.locator("nav").get_by_text("Replay").click()
    expect(p.locator(".event")).to_have_count(len(trace["events"]))
    p.locator(".event").first.click()
    p.locator('[data-revision="0"]').wait_for()
    btn(p, "Return to live").click()
    btn(p, "Reset").click()
    expect(p.locator(".workspace")).to_have_attribute("data-phase", "review")
    expect(p.get_by_test_id("recommend")).to_have_text(initial)


def main(start=1, end=50):
    ART.mkdir(exist_ok=True)
    db = ART / ("ui-" + uuid.uuid4().hex + ".db")
    worker = serve(db)
    report = {} if start == 1 else json.loads(OUT.read_text())
    errors = []
    try:
        with sync_playwright() as engine:
            browser = engine.chromium.launch(
                channel=os.environ.get("OQ_BROWSER", "chrome")
            )
            page = browser.new_page(viewport={"width": 1366, "height": 768})
            page.set_default_timeout(6500)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on(
                "console",
                lambda e: errors.append(e.text[:200]) if e.type == "error" else None,
            )
            page.on("requestfailed", lambda r: errors.append(r.url.split("?")[0]))
            page.on(
                "response",
                lambda r: (
                    errors.append(str(r.status) + " " + r.url[:130])
                    if r.status >= 400
                    else None
                ),
            )
            frames = []
            page.on(
                "websocket",
                lambda ws: ws.on(
                    "framereceived", lambda e: frames.append(json.loads(e)["revision"])
                ),
            )
            page.goto(BASE)
            page.locator(".connected").wait_for()
            for i in range(start, end + 1):
                sid = f"S{i:02}"
                entry = {"chrome": browser.version}
                report[sid] = entry
                for branch in ["script", "alt"]:
                    try:
                        walk(page, sid, branch, i <= 6 and branch == "alt")
                        assert not errors, errors
                        entry[branch] = True
                    except Exception as exc:
                        entry[branch] = False
                        entry["error"] = str(exc)[:650]
                        page.screenshot(path=str(ART / f"failure-{sid}-{branch}.png"))
                        OUT.write_text(json.dumps(report, indent=2))
                        raise
                entry["renderers"] = ["Leaflet", "MapLibre"] if i <= 6 else ["Leaflet"]
                print(sid, "paired", len(frames), "WS events", flush=True)
                OUT.write_text(json.dumps(report, indent=2))
            assert len(frames) >= (end - start + 1) * 2
            browser.close()
    finally:
        worker.terminate()
        worker.wait(timeout=10)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--start", type=int, default=1)
    cli.add_argument("--end", type=int, default=50)
    main(**vars(cli.parse_args()))
