import json
from pathlib import Path
import unittest

from playwright.sync_api import Error, expect, sync_playwright

from gatelab.checks import CASES
from gatelab.server import temporary_server
from gatelab.store import ASSETS


class BrowserTests(unittest.TestCase):
    def test_workbench(self):
        output = Path("artifacts")
        output.mkdir(exist_ok=True)
        with temporary_server() as url, sync_playwright() as p:
            try:
                browser = p.chromium.launch(channel="msedge", headless=True)
            except Error:
                browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1366, "height": 928}, accept_downloads=True)
            errors = []
            external = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.on("request", lambda r: external.append(r.url) if
                    r.url.startswith(("http:", "https:")) and not r.url.startswith(url + "/") else None)
            page.goto(url + "/lab")
            status = page.locator("#status")
            expect(status).to_have_text("HTTP 403")
            expect(page.locator("#size")).to_have_text("0 B")
            expect(page.locator("#save")).to_be_hidden()
            page.screenshot(path=output / "unpaid.png")
            with page.expect_download() as sample_download:
                page.locator("#sample").click()
            sample_zip = sample_download.value.path().read_bytes()
            self.assertEqual(sample_download.value.suggested_filename, "ridge.zip")
            self.assertEqual(sample_zip, ASSETS["ridge"].data)
            sample_download.value.save_as(output / "ridge.zip")
            expect(page.locator("#outcome")).to_have_text("已发起样本下载")
            expect(page.locator('[value="unpaid"]')).to_be_checked()
            page.screenshot(path=output / "sample.png")
            page.locator("#trace").click()
            sample_trace = page.locator("#dialogBody").inner_text()
            self.assertIn("HTTP 403", sample_trace)
            self.assertIn("POST /api/lab/samples/ridge", sample_trace)
            self.assertNotIn("/delivery/", sample_trace)
            page.keyboard.press("Escape")
            page.locator("label:has(input[value='tide'])").click()
            with page.expect_download() as csv_download:
                page.locator("#sample").click()
            self.assertEqual(csv_download.value.suggested_filename, "tide.csv")
            self.assertEqual(csv_download.value.path().read_bytes(), ASSETS["tide"].data)
            csv_download.value.save_as(output / "tide.csv")
            page.locator("#reset").click()
            expect(status).to_have_text("HTTP 403")
            page.locator("#guide").click()
            expect(page.locator("dialog")).to_be_visible()
            page.keyboard.press("Escape")
            page.locator("#examples").click()
            expect(page.locator("#dialogBody pre")).to_have_count(3)
            expect(page.locator("#dialogBody")).not_to_contain_text("未检出")
            page.keyboard.press("Escape")

            def simulate(value, code):
                page.locator(f"label:has(input[value='{value}'])").click()
                expect(status).to_have_text("")
                page.locator("#simulate").click()
                expect(status).to_have_text(f"HTTP {code}")

            simulate("guest", 401)
            simulate("buyer", 200)
            expect(page.locator("#sample")).to_be_hidden()
            page.locator("#trace").click()
            detail = page.locator("#dialogBody").inner_text()
            self.assertIn("GET /delivery/ridge", detail)
            self.assertNotIn("sig=", detail)
            self.assertNotIn("gatelab_session", detail)
            page.locator("#close").click()
            page.screenshot(path=output / "buyer.png")
            with page.expect_download() as download:
                page.locator("#save").click()
            self.assertEqual(download.value.suggested_filename, "ridge.zip")
            self.assertEqual(download.value.path().read_bytes(), sample_zip)

            simulate("tide", 403)
            expect(page.locator("#save")).to_be_hidden()
            page.locator("#reset").click()
            expect(page.locator('[value="unpaid"]')).to_be_checked()
            expect(page.locator('[value="ridge"]')).to_be_checked()
            expect(status).to_have_text("HTTP 403")
            page.locator("#run").click()
            expect(page.locator(".badge.pass")).to_have_count(len(CASES))
            page.locator(".case").first.click()
            expect(page.locator(".more").first).to_be_visible()
            page.locator("[data-filter=fail]").click()
            expect(page.locator(".case")).to_have_count(0)
            page.locator("[data-filter=pass]").click()
            expect(page.locator(".case")).to_have_count(len(CASES))
            with page.expect_download() as report:
                page.locator("#export").click()
            report.value.save_as(output / "gatelab-report.json")
            raw = (output / "gatelab-report.json").read_text(encoding="utf-8")
            self.assertEqual(json.loads(raw)["passed"], len(CASES))
            for secret in ["gatelab_session", "sig=", "nonce=", "/delivery/"]:
                self.assertNotIn(secret, raw)

            page.evaluate("window.scrollTo({top:0,behavior:'instant'})")
            for width in (1024, 781, 680, 390, 320):
                page.set_viewport_size({"width":width, "height":860})
                self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width)
                self.assertTrue(page.evaluate(
                    "document.querySelector('.tableWrap').scrollWidth <= document.querySelector('.tableWrap').clientWidth"
                ), width)
                if width == 390:
                    page.screenshot(path=output / "mobile.png", full_page=True)
            self.assertFalse(errors)
            self.assertFalse(external)
            browser.close()


if __name__ == "__main__":
    unittest.main()
