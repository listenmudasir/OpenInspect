"""Exercise real image inspection, reporting and private file import in Chromium."""

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright, expect

root = Path(__file__).resolve().parents[1]


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def check(p, url, local):
    p.set_default_timeout(20000)
    expect.set_options(timeout=15000)
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.goto(url, wait_until="domcontentloaded")
    expect(p.locator("#progress")).to_have_text("8 / 8", timeout=60000)
    print(p.locator("#totals").inner_text(), flush=True)
    expect(p.locator("#verdict")).to_have_text("REVIEW")
    expect(p.locator("#findings button").first).to_be_visible()
    p.locator("#findings button").first.click()
    p.locator("#fit").click()
    for mode in ["reference", "difference", "truth", "capture"]:
        p.locator(f'[data-mode="{mode}"]').click()
        expect(p.locator(f'[data-mode="{mode}"]')).to_have_attribute(
            "aria-pressed", "true"
        )
    p.locator("#strip button").nth(4).click()
    expect(p.locator("#verdict")).to_have_text("CLEAR")
    expect(p.locator("#truth")).to_contain_text("Defect not flagged")
    p.locator("#strip button").nth(0).click()
    expect(p.locator("#verdict")).to_have_text("REVIEW")

    def download(selector):
        with p.expect_download() as event:
            p.locator(selector).click()
        return Path(event.value.path()).read_bytes()

    p.locator("#export").click()
    data = json.loads(download("#json"))
    assert (
        len(data["records"]) == 8 and data["records"][0]["overlap"]["intersection"] > 0
    )
    assert len(download("#csv").splitlines()) == 9
    assert download("#png").startswith(b"\x89PNG")
    p.locator("#close").click()
    cfg = download("#save")

    def drag(tool, dx, dy):
        p.locator(tool).click()
        rect = p.locator("#view").bounding_box()
        x = rect["x"] + rect["width"] / 2 - 80
        y = rect["y"] + rect["height"] / 2
        p.mouse.move(x, y)
        p.mouse.down()
        p.mouse.move(x + dx, y + dy, steps=5)
        p.mouse.up()

    drag("#measure", 100, 0)
    p.fill("#known", "10")
    p.locator("#calibration button").click()
    expect(p.locator("#ruler")).to_contain_text("10.00 mm")
    expect(p.locator("#verdict")).to_have_text("REVIEW")
    drag("#roi", 200, 180)
    expect(p.locator("#verdict")).to_have_text("PENDING")
    expect(p.locator("#progress")).to_have_text("0 / 8")
    p.locator("#run").click()
    expect(p.locator("#progress")).to_have_text("1 / 8")
    preset = {"name": "saved.json", "mimeType": "application/json", "buffer": cfg}
    p.locator("#preset").set_input_files(preset)
    expect(p.locator("#verdict")).to_have_text("REVIEW")
    expect(p.locator("#scale")).to_have_value("")
    print("layers, exports, calibration, ROI, settings passed", flush=True)
    for w in [390, 320, 1430]:
        p.set_viewport_size({"width": w, "height": 920})
        p.wait_for_timeout(250)
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
    if local:
        p.locator("#import").click()
        samples = root / "docs/studio/samples"
        p.locator("#reference").set_input_files(str(samples / "0735.JPG"))
        p.locator("#captures").set_input_files(
            [
                str(samples / "013.JPG"),
                str(root / "examples/images/J8-t001.png"),
                str(samples / "0735.JPG"),
            ]
        )
        p.locator("#load").click()
        expect(p.locator("#progress")).to_have_text("1 / 3")
        p.locator("#preset").set_input_files(preset)
        expect(p.locator("#notice")).to_contain_text("different reference")
        p.locator("#batch").click()
        expect(p.locator("#progress")).to_have_text("3 / 3")
        print(p.locator("#rows").inner_text(), flush=True)
        expect(p.locator("#rows tr").nth(1)).to_contain_text("ERROR")
        expect(p.locator("#rows tr").nth(2)).to_contain_text("CLEAR")
        p.locator("#strip button").nth(1).click()
        expect(p.locator("#verdict")).to_have_text("ERROR")
        expect(p.locator("#result")).to_contain_text("size differs")
        expect(p.locator("#findings button")).to_have_count(0)
    assert not errors, errors
    print("Browser checks passed")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--chrome", help="Chrome executable instead of Playwright Chromium"
    )
    cli.add_argument(
        "--live", action="store_true", help="Check the public page without file import"
    )
    args = cli.parse_args()
    with ThreadingHTTPServer(
        ("127.0.0.1", 0), partial(QuietHandler, directory=str(root / "docs"))
    ) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        url = (
            "https://listenmudasir.github.io/OpenInspect/"
            if args.live
            else f"http://127.0.0.1:{server.server_port}/"
        )
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                executable_path=args.chrome, chromium_sandbox=True
            )
            try:
                check(
                    browser.new_page(viewport={"width": 1430, "height": 920}),
                    url,
                    not args.live,
                )
            finally:
                browser.close()
                server.shutdown()
