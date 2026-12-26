from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    print(b.version)
    page = b.new_page(viewport={"width": 1366, "height": 768})
    page.on("pageerror", lambda e: print(str(e)))
    page.on(
        "console",
        lambda e: (
            print(e.type, e.text[:200]) if e.type in ("warning", "error") else None
        ),
    )
    page.on("requestfailed", lambda r: print("failed", r.url[:100]))
    page.goto("http://127.0.0.1:8017", wait_until="networkidle")

    def snap(name):
        page.wait_for_timeout(300)
        page.screenshot(path="artifacts/" + name + ".png", full_page=True)

    snap("first")
    print(page.locator("body").inner_text()[:500])
    page.locator("[data-answer=yes]").click(timeout=3000)
    page.wait_for_timeout(400)
    print(page.get_by_test_id("recommend").inner_text())
    snap("answer")
    page.get_by_text("Leaflet", exact=True).click()
    page.wait_for_timeout(1400)
    snap("gl")
    page.get_by_role("button", name="Performance").click()
    page.wait_for_timeout(700)
    snap("performance")
    page.get_by_text("Ambiguity heatmap", exact=True).click(timeout=5000)
    snap("heatmap")
    b.close()
