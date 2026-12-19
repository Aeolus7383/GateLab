import unittest
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
from threading import Barrier

import jwt
import requests
from flask import Response

from gatelab.checks import CASES, Fixture, fault_examples, inspect_response, run_suite
from gatelab.app import create_app
from gatelab.server import local_tls, temporary_server
from gatelab.store import ASSETS, COOKIE, Store


class LabTests(unittest.TestCase):
    def test_free_samples_do_not_grant_purchase_or_read_private_storage(self):
        store = Store()
        app = create_app(store)
        app.config.update(TESTING=True, SERVER_NAME="127.0.0.1")
        client = app.test_client()
        Fixture.switch(client, "unpaid")
        session = next(iter(store.sessions.values()))
        headers = {"X-GateLab":"1"}
        for key, asset in list(ASSETS.items()):
            with self.subTest(key=key):
                self.assertEqual(Fixture.ticket(client, key).status_code, 403)
                with patch.dict(ASSETS, {}, clear=True):
                    sample = client.post("/api/lab/samples/" + key, headers=headers)
                self.assertEqual(sample.status_code, 200)
                self.assertEqual(sample.data, asset.data)
                self.assertEqual(sample.headers["X-GateLab-Source"], "synthetic-sample")
                self.assertEqual(Fixture.ticket(client, key).status_code, 403)
                self.assertFalse(session.owned)
                self.assertFalse(session.outstanding)
                self.assertIs(next(iter(store.sessions.values())), session)
        for path in ("other", "ridge?url=other"):
            self.assertEqual(client.post("/api/lab/samples/" + path, headers=headers).status_code, 400)
        self.assertEqual(client.post("/api/lab/samples/ridge", headers=headers,
                                     json={"path":"other"}).status_code, 400)
        self.assertEqual(client.get("/api/lab/samples/ridge").status_code, 405)
        self.assertEqual(Fixture().user("unpaid").post("/api/lab/samples/ridge",
                                                       headers=headers).status_code, 404)

    def test_regression_suite(self):
        report = run_suite()
        self.assertEqual(len(CASES), 16)
        for result in report["cases"]:
            with self.subTest(result["name"]):
                self.assertTrue(result["passed"], result["errors"])
                if result["expected"] != 200:
                    self.assertEqual(result["fileBytes"], 0)

    def test_denial_with_unexpected_bytes_is_a_failure(self):
        # Fault injection only in an isolated response object, never in an HTTP route.
        error_json = b'{"code":"purchase_required"}\n'
        for extra in (b" ", ASSETS["ridge"].data[:16], ASSETS["tide"].data):
            bad = Response(error_json + extra, 403, content_type="application/json")
            bad.headers["Cache-Control"] = "private, no-store"
            outcome = inspect_response(CASES[0], bad)
            self.assertFalse(outcome["passed"])
            self.assertIsNone(outcome["fileBytes"])

    def test_offline_faults_detected(self):
        examples = fault_examples()
        self.assertEqual(len(examples), 3)
        for row in examples:
            self.assertEqual(row["actual"], 403)
            self.assertFalse(row["passed"])
            self.assertTrue(row["errors"])

    def test_unexpected_redirect_header_is_a_failure(self):
        f = Fixture()
        response = f.ticket(f.user("unpaid"))
        response.headers["Location"] = "/unexpected"
        self.assertFalse(inspect_response(CASES[0], response)["passed"])

    def test_catalog_has_only_public_fields(self):
        items = Fixture().user("guest").get("/api/catalog").json["items"]
        self.assertEqual({i["id"] for i in items}, set(ASSETS))
        for item in items:
            self.assertEqual(set(item), {"id", "filename", "size", "title"})

    def test_wrong_signature_and_audience_rejected(self):
        f = Fixture()
        client, _ = f.issued()
        current = next(iter(f.store.sessions.values()))
        for key, audience in ((f.store.session_key, "other-app"), (b"k" * 32, "gatelab-download")):
            token = jwt.encode(dict(jti=current.sid, iss="gatelab-local", aud=audience,
                                    iat=f.now, exp=current.expires), key, algorithm="HS256")
            client.set_cookie(COOKIE, token, domain="127.0.0.1")
            self.assertEqual(f.ticket(client).status_code, 401)

    def test_logout_revokes_server_session(self):
        f = Fixture()
        client, url = f.issued()
        old_cookie = client.get_cookie(COOKIE, domain="127.0.0.1").value
        f.switch(client, "guest")
        client.set_cookie(COOKIE, old_cookie, domain="127.0.0.1")
        self.assertEqual(client.get(url).status_code, 401)

    def test_demo_boundary(self):
        client = Fixture().app.test_client()
        self.assertEqual(client.get("/", headers={"Host": "example.invalid"}).status_code, 400)
        self.assertEqual(client.post("/api/lab/identity", json={"role":"buyer"}).status_code, 403)
        self.assertEqual(client.post("/api/lab/identity", json={"role":"buyer"}, headers={
            "X-GateLab":"1", "Origin":"https://example.invalid",
        }).status_code, 403)
        self.assertEqual(client.post("/api/lab/identity", json={"role":"admin"},
                                     headers={"X-GateLab":"1"}).status_code, 400)

    def test_one_outstanding_link(self):
        f = Fixture()
        client, first = f.issued()
        second = f.ticket(client).json["url"]
        self.assertEqual(client.get(first).status_code, 403)
        self.assertEqual(client.get(second).data, ASSETS["ridge"].data)


def local_session(cert=True):
    client = requests.Session()
    client.trust_env = False
    client.verify = cert
    client.headers.update({"X-GateLab":"1"})
    return client


class NetworkTests(unittest.TestCase):
    def test_real_requests_http_and_https(self):
        with TemporaryDirectory() as tmp:
            tls, cert = local_tls(tmp)
            for context, verify in ((None, True), (tls, str(cert))):
                with self.subTest(tls=bool(context)), temporary_server(context) as origin:
                    with local_session(verify) as client:
                        ticket = origin + "/api/resources/ridge/ticket"
                        identity = origin + "/api/lab/identity"
                        options = {"timeout":5, "allow_redirects":False}
                        res = client.post(ticket, **options)
                        self.assertEqual(res.status_code, 401)
                        res = client.post(identity, json={"role":"unpaid"}, **options)
                        cookies = res.headers["Set-Cookie"]
                        self.assertIn("HttpOnly", cookies)
                        self.assertIn("SameSite=Strict", cookies)
                        self.assertEqual("Secure" in cookies, bool(context))
                        res = client.post(ticket, **options)
                        self.assertEqual(res.status_code, 403)
                        self.assertEqual(res.content, b'{"code":"purchase_required"}\n')
                        self.assertNotIn("Content-Disposition", res.headers)
                        self.assertNotIn("Location", res.headers)
                        self.assertEqual(res.headers["Cache-Control"], "private, no-store")
                        client.post(identity, json={"role":"buyer"}, **options)
                        res = client.post(ticket, **options)
                        self.assertEqual(res.status_code, 200)
                        path = res.json()["url"]
                        self.assertTrue(path.startswith("/delivery/ridge?"))
                        report = client.post(origin + "/api/lab/checks", **options)
                        self.assertEqual(report.json()["passed"], len(CASES))
                        self.assertNotIn("sig=", report.text)
                        self.assertNotIn(path, report.text)
                        self.assertNotIn(client.cookies[COOKIE], report.text)
                        res = client.get(origin + path, **options)
                        self.assertEqual(res.status_code, 200)
                        self.assertEqual(res.content, ASSETS["ridge"].data)
                        self.assertEqual(res.headers["Cache-Control"], "private, no-store")
                        self.assertEqual(client.get(origin + path, **options).status_code, 403)

    def test_concurrent_delivery_is_atomic(self):
        with temporary_server() as origin, local_session() as buyer:
            options = {"timeout":5, "allow_redirects":False}
            buyer.post(origin + "/api/lab/identity", json={"role":"buyer"}, **options)
            response = buyer.post(origin + "/api/resources/ridge/ticket", **options)
            path = response.json()["url"]
            self.assertTrue(path.startswith("/delivery/ridge?"))
            barrier = Barrier(2)

            def claim():
                with local_session() as client:
                    client.cookies.update(buyer.cookies)
                    barrier.wait(timeout=5)
                    return client.get(origin + path, **options)

            with ThreadPoolExecutor(max_workers=2) as executor:
                results = [executor.submit(claim) for _ in range(2)]
                received = sorted((r.result().status_code, r.result().content) for r in results)
            self.assertEqual(received, [(200, ASSETS["ridge"].data), (403, b'{"code":"access_denied"}\n')])


if __name__ == "__main__":
    unittest.main()
