"""The only network listener for this app is created by gatelab.server."""

from pathlib import Path
import secrets

from flask import Flask, Response, abort, request, send_from_directory
from werkzeug.exceptions import HTTPException

from .store import ASSETS, COOKIE, SESSION_TTL, Store, make_synthetic_samples

WEB = Path(__file__).parent / "web"


def create_app(store=None, *, dashboard=True):
    app = Flask(__name__, static_folder=None)
    app.config.update(MAX_CONTENT_LENGTH=2048, TRUSTED_HOSTS=["127.0.0.1"])
    app.json.ensure_ascii = False
    store = store or Store()

    @app.before_request
    def local_only():
        if request.host.split(":")[0] != "127.0.0.1":
            abort(400)
        if request.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none"):
            abort(403)
        if request.headers.get("Origin", request.host_url[:-1]) != request.host_url[:-1]:
            abort(403)
        if request.method == "POST" and request.headers.get("X-GateLab") != "1":
            abort(403)

    @app.after_request
    def protect(response):
        # Only the site selector can read an opt-in HTTPS catalog via browser CORS.
        connections = "connect-src 'self' https:; " if request.endpoint == "home" else ""
        response.headers.update({
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "X-Frame-Options": "DENY",
            "Cross-Origin-Resource-Policy": "same-origin",
            "X-Request-Id": secrets.token_hex(5),
            "Content-Security-Policy": (
                connections + "default-src 'self'; base-uri 'none'; form-action 'none'; "
                "frame-ancestors 'none'; object-src 'none'; img-src 'self' data:"
            ),
        })
        return response

    @app.errorhandler(HTTPException)
    def generic_error(error):
        return {"code": "request_denied"}, error.code

    @app.get("/api/catalog")
    def catalog():
        return {"items": [asset.describe(key) for key, asset in ASSETS.items()]}

    @app.post("/api/lab/identity")
    def identity():
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or set(data) != {"role"}:
            abort(400)
        role = data["role"]
        if role not in ("guest", "unpaid", "buyer"):
            abort(400)
        token = store.switch_demo_user(request.cookies.get(COOKIE), role)
        response = app.json.response(role=role)
        response.set_cookie(
            COOKIE, token or "", secure=request.is_secure, httponly=True,
            samesite="Strict", max_age=SESSION_TTL if token else 0,
        )
        return response

    @app.post("/api/resources/<key>/ticket")
    def ticket(key):
        return store.issue(request.cookies.get(COOKIE), key)

    @app.get("/delivery/<key>")
    def delivery(key):
        # No metadata probe or partial transfer in this single-use lab.
        if request.method != "GET":
            abort(405)
        if "Range" in request.headers:
            abort(416)
        asset, status = store.redeem(request.cookies.get(COOKIE), key, request.args)
        if not asset:
            return {"code": "login_required" if status == 401 else "access_denied"}, status
        return Response(asset.data, content_type=asset.content_type, headers={
            "Content-Disposition": f'attachment; filename="{asset.filename}"',
            "Accept-Ranges": "none",
        })

    if dashboard:
        from .checks import fault_examples, list_cases, run_suite

        @app.get("/")
        def home():
            return send_from_directory(WEB, "downloads.html")

        @app.get("/lab")
        def lab():
            return send_from_directory(WEB, "index.html")

        @app.get("/gatelab-downloads.json")
        def demo_catalog():
            return send_from_directory(WEB, "gatelab-downloads.json")

        @app.get("/examples/<filename>")
        def example_file(filename):
            if filename not in ("ridge.zip", "tide.csv"):
                abort(404)
            sample = make_synthetic_samples()[filename.split(".")[0]]
            return Response(sample.data, content_type=sample.content_type, headers={
                "Content-Disposition": f'attachment; filename="{sample.filename}"',
                "X-GateLab-Source": "synthetic-sample",
            })

        @app.get("/ui/<name>")
        def ui(name):
            if name not in ("app.js", "style.css", "logo.svg", "ridge.svg", "tide.svg",
                            "downloads.js", "downloads.css"):
                abort(404)
            return send_from_directory(WEB, name)

        @app.get("/api/lab/checks")
        def cases():
            return {"cases": list_cases()}

        @app.post("/api/lab/checks")
        def check():
            return run_suite()

        @app.get("/api/lab/examples")
        def examples():
            return {"examples": fault_examples()}

        @app.post("/api/lab/samples/<key>")
        def public_sample(key):
            # A separate public teaching fixture. Never fetch a protected resource.
            if key not in ("ridge", "tide") or request.args or request.get_data():
                abort(400)
            sample = make_synthetic_samples()[key]
            return Response(sample.data, content_type=sample.content_type, headers={
                "Content-Disposition": f'attachment; filename="{sample.filename}"',
                "X-GateLab-Source": "synthetic-sample",
            })

    return app
