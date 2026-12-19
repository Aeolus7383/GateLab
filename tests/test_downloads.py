import json
from pathlib import Path
import unittest

from playwright.sync_api import Error, expect, sync_playwright

from gatelab.server import temporary_server
from gatelab.store import ASSETS


class WebsiteDownloads(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.origin = cls.enterClassContext(temporary_server())
        p = cls.enterClassContext(sync_playwright())
        try:
            cls.browser = p.chromium.launch(channel="msedge", headless=True)
        except Error:
            cls.browser = p.chromium.launch(headless=True)
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.context = self.browser.new_context(viewport={"width":1280,"height":800})
        self.addCleanup(self.context.close)
        self.page = self.context.new_page()
        self.errors = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.requests = []
        self.manifest = {"files":[{"name":"Report", "url":"/manual.zip"}]}
        self.code = 200
        self.cors = True
        self.context.route("**/*", self.respond)
        self.page.goto(self.origin)
        self.field = self.page.locator("#address")

    def tearDown(self):
        self.assertFalse(self.errors)

    def respond(self, route):
        req = route.request
        if req.url.startswith(self.origin + "/"):
            route.continue_()
            return
        # All external requests are intercepted by this browser test.
        self.requests.append(req)
        if req.url == "https://files.example.test/gatelab-downloads.json":
            headers = {"Access-Control-Allow-Origin":"*" if self.cors else "https://elsewhere.example.test"}
            route.fulfill(status=self.code, content_type="application/json",
                          headers=headers, body=json.dumps(self.manifest))
        elif req.url.startswith("https://files.example.test/manual.zip"):
            route.fulfill(status=200, content_type="application/zip",
                          headers={"Content-Disposition":'attachment; filename="manual.zip"'},
                          body=ASSETS["ridge"].data)
        else:
            route.abort()

    def submit(self, url):
        self.field.fill(url)
        self.page.locator("#submit").click()

    def test_demo_and_layout(self):
        self.page.locator("#demo").click()
        expect(self.page.locator(".file")).to_have_count(2)
        output = Path("artifacts")
        output.mkdir(exist_ok=True)
        self.page.screenshot(path=output / "downloads.png")
        with self.page.expect_download(timeout=6000) as file:
            self.page.locator(".file a").first.click()
        self.assertEqual(file.value.path().read_bytes(), ASSETS["ridge"].data)
        self.page.locator("summary").click()
        for width in (720, 390, 320):
            self.page.set_viewport_size({"width":width, "height":840})
            self.assertTrue(self.page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width)
            if width == 390:
                self.page.screenshot(path=output / "downloads-mobile.png", full_page=True)
        self.page.locator("#clear").click()
        expect(self.page.locator("#results")).to_be_hidden()
        self.assertEqual(self.requests, [])

    def test_remote_opt_in_catalog(self):
        self.context.add_cookies([dict(name="unrelated", value="fake",
                                       url="https://files.example.test", sameSite="None", secure=True)])
        self.submit("files.example.test")
        expect(self.page.locator(".file")).to_have_count(1)
        self.assertEqual(len(self.requests), 1)
        request = self.requests[0]
        self.assertEqual(request.url, "https://files.example.test/gatelab-downloads.json")
        self.assertNotIn("cookie", request.all_headers())
        self.assertNotIn("referer", request.all_headers())
        with self.page.expect_download(timeout=6000) as file:
            self.page.locator(".file a").click()
        self.assertEqual(file.value.suggested_filename, "manual.zip")
        self.assertEqual(file.value.path().read_bytes(), ASSETS["ridge"].data)
        self.assertEqual(len(self.requests), 2)

    def test_direct_link_never_looks_up_manifest(self):
        self.page.locator("#direct").click()
        url = "https://files.example.test/manual.zip?reference=demo"
        with self.page.expect_download(timeout=6000) as file:
            self.submit(url)
        self.assertEqual(file.value.path().read_bytes(), ASSETS["ridge"].data)
        self.assertEqual([r.url for r in self.requests], [url])
        self.assertNotIn("referer", self.requests[0].headers)
        expect(self.field).to_have_value("")

    def test_rejections(self):
        for url in ("javascript:alert(1)", "http://files.example.test/",
                    "https://me:password@files.example.test/", "file:///example", "data:text/plain,abc"):
            self.submit(url)
            expect(self.page.locator("#notice")).to_have_class("problem")
        self.assertFalse(self.requests)
        for code in (401, 403, 404):
            self.code = code
            self.submit("files.example.test")
            expect(self.page.locator("#notice")).to_have_class("problem")
            expect(self.page.locator("#results")).to_be_hidden()
        self.code = 200
        self.cors = False
        self.submit("files.example.test")
        expect(self.page.locator("#notice")).to_contain_text("跨域")
        self.cors = True
        for target in ("//other.example.test/file.zip", "data:text/html,test", "/file?secret=test"):
            self.manifest["files"][0]["url"] = target
            self.submit("files.example.test")
            expect(self.page.locator("#notice")).to_contain_text("格式有误")
        self.assertTrue(all(r.url == "https://files.example.test/gatelab-downloads.json"
                            for r in self.requests))
