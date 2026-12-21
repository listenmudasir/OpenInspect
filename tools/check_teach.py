"""Exercise teaching, inspection, saved models and error handling in Chrome."""

from pathlib import Path
import sys
import tempfile
from threading import Thread
from playwright.sync_api import sync_playwright, expect

from openinspect.workbench import server, png

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from test_teach import sample  # noqa: E402


def check(url):
    def fixture(i):
        return dict(
            name=f"capture-{i}.png",
            mimeType="image/png",
            buffer=png(sample(i, i == 20)),
        )

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path="/usr/bin/google-chrome",
            headless=True,
            chromium_sandbox=True,
        )
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url)
        page.locator("#product").fill("Test assembly")
        page.locator("#fit").set_input_files([fixture(i) for i in range(3)])
        page.locator("#image").wait_for()
        page.locator("#budget").select_option("0.1")
        page.locator("#cal").set_input_files([fixture(i) for i in range(3, 12)])
        page.locator("#train").click()
        expect(page.locator("#batch")).to_be_visible()
        page.locator("#files").set_input_files([fixture(20), fixture(21), fixture(1)])
        expect(page.locator("#queue button")).to_have_count(3)
        expect(page.locator("#status")).to_have_text("ERROR")
        page.locator("#filter").select_option("REVIEW")
        page.locator("#queue button").first.click()
        expect(page.locator("#status")).to_have_text("REVIEW")
        for mode in ["aligned", "reference", "view"]:
            tab = page.locator(f'[data-mode="{mode}"]')
            tab.click()
            expect(tab).to_have_class("active")
        with page.expect_download() as dl:
            page.locator("#export").click()
        assert dl.value.suggested_filename.endswith(".json")
        page.reload()
        page.locator("#library").select_option(index=1)
        expect(page.locator("#name")).to_have_text("Test assembly")
        page.set_viewport_size(dict(width=390, height=850))
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.locator("#new").click()
        page.locator("#example").click()
        expect(page.locator("#queue button")).to_have_count(8, timeout=30000)
        expect(page.locator("#summary")).to_contain_text("0 errors")
        assert not errors, errors
        browser.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        http, url = server(Path(d))
        with http:
            Thread(target=http.serve_forever, daemon=True).start()
            try:
                check(url)
            finally:
                http.shutdown()
    print("Local studio passed")
