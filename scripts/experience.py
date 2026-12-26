"""Chrome inspection, accessibility gates, movement, multi-tab and restart."""

import json
import os
import uuid
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from .browser import ART, BASE, btn, select_case, serve


def main():
    db = ART / ("fault-" + uuid.uuid4().hex + ".db")
    worker = serve(db)
    out = {"simulation": True, "screens": [], "languages": [], "faults": [], "maps": []}
    issues = []
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch(channel=os.environ.get("OQ_BROWSER", "chrome"))
            out["browser"] = b.version
            p = b.new_page()
            p.set_default_timeout(10000)
            p.on("pageerror", lambda e: issues.append(str(e)))
            p.on(
                "console",
                lambda e: issues.append(e.text[:240]) if e.type == "error" else None,
            )
            p.goto(BASE, wait_until="networkidle")
            p.locator(".connected").wait_for()

            def capture(name):
                p.wait_for_timeout(250)
                p.screenshot(path=str(ART / (name + ".png")), full_page=True)
                out["screens"].append(name)

            for w, h in [(1920, 1080), (1024, 768), (390, 844), (1366, 768)]:
                p.set_viewport_size({"width": w, "height": h})
                capture("screen-" + str(w))
                assert p.locator("body").evaluate(
                    "(e)=>e.scrollWidth<=window.innerWidth"
                ), w
            p.locator("html").evaluate("e=>e.style.zoom='150%'")
            capture("zoom")
            p.locator("html").evaluate("e=>e.style.zoom=''")
            def scan_axe(view_name):
                p.add_script_tag(path="frontend/node_modules/axe-core/axe.min.js")
                found = p.evaluate(
                    """async()=> (await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa']}})).violations.map(v=>[v.id,v.impact,v.nodes.map(n=>n.target)])"""
                )
                return [[view_name, *item] for item in found]

            violations = scan_axe("command")
            print("a11y", violations, flush=True)
            out["axe"] = violations
            for lang in ["or", "hi", "kn", "en"]:
                p.get_by_label("Caller language").select_option(lang)
                expect(p.locator(".question h3")).to_have_attribute("lang", lang)
                out["languages"].append(lang)
            for engine in ["Leaflet", "MapLibre"]:
                if engine == "MapLibre":
                    btn(p, "Leaflet").click()
                p.locator(".unitpin").first.wait_for()
                start = p.locator(".unitpin").first.bounding_box()["x"]
                p.locator(".pin.upper").first.click()
                btn(p, "Start shared path").click()
                p.locator('[data-phase="moving"]').wait_for()
                p.get_by_label("Simulation speed").select_option("10")
                btn(p, "Step").click()
                p.get_by_text("00:10", exact=True).wait_for()
                assert p.locator(".unitpin").first.bounding_box()["x"] > start + 5
                p.locator("[data-answer=yes]").click()
                expect(p.get_by_test_id("recommend")).to_have_text("Flyover deck")
                capture("moving-" + engine)
                btn(p, "Compare").click()
                btn(p, "Play comparison").click()
                p.wait_for_timeout(550)
                assert float(p.get_by_label("Comparison seconds").input_value()) > 0
                capture("compare-" + engine)
                btn(p, "Decision").click()
                btn(p, "Reset").click()
                p.locator('[data-phase="review"]').wait_for()
                out["maps"].append(engine)
            btn(p, "Scenarios").click()
            previews = p.locator(".casegrid .roadPreview")
            assert previews.count() == 50
            assert (
                len(set(previews.evaluate_all("nodes=>nodes.map(n=>n.innerHTML)")))
                == 50
            )
            capture("library")
            violations.extend(scan_axe("library"))
            btn(p, "Inspect real OSM crossing").click()
            p.locator(".corridorView").wait_for(timeout=45000)
            capture("osm")
            out["osm"] = True
            btn(p, "Performance").click()
            btn(p, "Ambiguity heatmap").wait_for()
            capture("policies")
            violations.extend(scan_axe("policies"))
            btn(p, "Ambiguity heatmap").click()
            p.locator(".leaflet-container").wait_for()
            capture("heat")
            violations.extend(scan_axe("heatmap"))
            p.locator("nav").get_by_text("Replay").click()
            p.locator(".event").first.wait_for()
            violations.extend(scan_axe("replay"))
            out["axe"] = violations
            out["guided"] = []
            for sid in ("S01", "S02", "S06", "S21", "S22", "S45", "S50"):
                btn(p, "Scenarios").click()
                with p.expect_response(
                    lambda res: (
                        res.url == BASE + "/api/v1/incidents"
                        and res.request.method == "POST"
                    )
                ) as launch:
                    btn(p, sid).click()
                assert (
                    launch.value.ok and launch.value.json()["state"]["scenario"] == sid
                )
                p.locator(f'[data-scenario="{sid}"][data-revision="0"]').wait_for()
                p.locator(".connected").wait_for()
                if sid == "S21":
                    expect(
                        p.get_by_text("No question suggested", exact=True)
                    ).to_be_visible()
                out["guided"].append(sid)
            print("console", issues, flush=True)
            assert not issues
            select_case(p, "S50")
            btn(p, "Start shared path").click()
            p.locator('[data-revision="1"]').wait_for()
            btn(p, "Step").click()
            p.locator('[data-revision="2"]').wait_for()
            p.reload()
            p.locator('[data-revision="2"]').wait_for()
            out["faults"].append("refresh")
            # Duplicate a project tab with its own copy of the incident capability.
            with p.expect_popup() as child:
                p.evaluate('window.open(location.href,"duplicate")')
            second = child.value
            second.locator('[data-revision="2"]').wait_for()
            btn(p, "Incident").click()
            btn(p, "Stale telemetry").click()
            second.locator('[data-revision="3"]').wait_for()
            expect(second.locator(".primary")).to_be_disabled()
            out["faults"].append("stale broadcast")
            worker.terminate()
            worker.wait(timeout=8)
            for page in [p, second]:
                page.locator(".down").wait_for()
                expect(page.locator(".primary")).to_be_disabled()
            capture("disconnected")
            worker = serve(db)
            for page in [p, second]:
                page.locator(".connected").wait_for(timeout=18000)
                page.locator('[data-revision="3"]').wait_for()
            btn(p, "Resynchronise").click()
            second.locator('[data-revision="4"]').wait_for()
            out["faults"].append("two-client restart")
            second.close()
            btn(p, "Reset").click()
            p.locator('[data-revision="5"]').wait_for()

            def slow(route):
                import time

                if route.request.method == "POST":
                    time.sleep(0.3)
                route.continue_()

            p.route("**/api/v1/incidents/*", slow)
            p.locator("[data-answer=yes]").dblclick()
            p.locator('[data-revision="6"]').wait_for()
            p.wait_for_timeout(500)
            assert p.locator(".workspace").get_attribute("data-revision") == "6"
            out["faults"].append("slow duplicate click")
            p.unroute("**/api/v1/incidents/*", slow)
            btn(p, "Scenarios").click()
            worker.terminate()
            worker.wait(timeout=8)
            p.locator(".down").wait_for()
            btn(p, "S21").click()
            expect(p.get_by_role("alert")).to_contain_text("Couldn’t open S21")
            expect(p.get_by_role("alert")).to_contain_text("python run.py start")
            capture("scenario-offline")
            p.screenshot(path=str(ART / "scenario-offline-viewport.png"))
            worker = serve(db)
            btn(p, "Retry S21").click()
            p.locator('[data-scenario="S21"]').wait_for()
            p.locator(".connected").wait_for()
            expect(p.get_by_role("alert")).to_have_count(0)
            out["faults"].append("guided launch after outage")

            # Drop the response only after the actual server has committed S22.
            accepted = []

            def lose_reply(route):
                response = route.fetch()
                assert response.ok
                accepted.append(response.json()["state"]["id"])
                route.abort("connectionreset")

            btn(p, "Scenarios").click()
            p.route("**/api/v1/incidents", lose_reply, times=1)
            btn(p, "S22").click()
            with p.expect_response(BASE + "/api/v1/incidents") as retried:
                btn(p, "Retry S22").click()
            assert accepted == [retried.value.json()["state"]["id"]]
            p.locator('[data-scenario="S22"]').wait_for()
            p.locator(".connected").wait_for()
            out["faults"].append("lost launch acknowledgement")

            # A previous profile's incident cannot resume against a new DB.
            worker.terminate()
            worker.wait(timeout=8)
            worker = serve(ART / ("fresh-" + uuid.uuid4().hex + ".db"))
            p.reload()
            expect(p.get_by_role("alert")).to_contain_text("saved incident")
            btn(p, "S06").click()
            p.locator('[data-scenario="S06"]').wait_for()
            p.locator(".connected").wait_for()
            out["faults"].append("profile change")
            b.close()
            out["expected_disconnect_messages"] = len(issues)
            assert not violations, violations
            out["passed"] = True
    finally:
        Path("docs/experience.json").write_text(json.dumps(out, indent=2))
        worker.terminate()
        worker.wait(timeout=10)


if __name__ == "__main__":
    main()
