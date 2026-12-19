"""Private fixtures and the lab's server-side authorization state."""

from dataclasses import dataclass, field
from hashlib import sha256
from io import BytesIO
import hmac
import secrets
from threading import Lock
import time
from typing import Callable
from urllib.parse import urlencode
from zipfile import ZipFile, ZipInfo

import jwt


@dataclass(frozen=True)
class Asset:
    title: str
    filename: str
    content_type: str
    data: bytes

    def describe(self, key):
        return dict(id=key, title=self.title, filename=self.filename, size=len(self.data))


def make_synthetic_samples():
    """Generate only the two built-in teaching files, without reading storage."""
    # Fixed timestamps and uncompressed records make exact comparisons reproducible.
    stream = BytesIO()
    with ZipFile(stream, "w") as bundle:
        rows = ["x,y,height_m\n"] + [
            f"{x},{y},{900 + (x * 7 + y * y) % 131}\n"
            for x in range(32) for y in range(32)
        ]
        bundle.writestr(ZipInfo("synthetic-terrain.csv"), "".join(rows))
    tides = ["hour,synthetic_tide_mm\n"] + [
        f"{hour},{(hour * 67 + 40) % 1200}\n" for hour in range(720)
    ]
    return {
        "ridge": Asset("山脊地形数据集", "ridge.zip", "application/zip", stream.getvalue()),
        "tide": Asset("沿海潮汐观测表", "tide.csv", "text/csv", "".join(tides).encode()),
    }


ASSETS = make_synthetic_samples()
COOKIE = "gatelab_session"
SESSION_TTL = 900
TICKET_TTL = 60


@dataclass
class Session:
    sid: str
    expires: int
    owned: set[str]
    # At most one outstanding ticket per resource in this local model.
    outstanding: dict[str, str] = field(default_factory=dict)


class Store:
    def __init__(self, clock: Callable[[], float] = time.time):
        self.clock = clock
        self.lock = Lock()
        self.sessions: dict[str, Session] = {}
        self.session_key = secrets.token_bytes(32)
        self.link_key = secrets.token_bytes(32)

    def _lookup(self, token):
        if not token:
            return None
        try:
            claims = jwt.decode(
                token, self.session_key, algorithms=["HS256"],
                audience="gatelab-download", issuer="gatelab-local",
                options={"require": ["jti", "iat", "exp", "iss", "aud"]},
            )
        except jwt.InvalidTokenError:
            return None
        session = self.sessions.get(claims["jti"])
        if session and session.expires > self.clock():
            return session
        return None

    def switch_demo_user(self, old_token, role):
        """Test fixture only. No real accounts, payment provider or credentials."""
        with self.lock:
            old = self._lookup(old_token)
            if old:
                self.sessions.pop(old.sid)
            now = int(self.clock())
            self.sessions = {k: v for k, v in self.sessions.items() if v.expires > now}
            if role == "guest":
                return None
            sid = secrets.token_urlsafe(24)
            owned = {"ridge"} if role == "buyer" else set()
            self.sessions[sid] = Session(sid, now + SESSION_TTL, owned)
            return jwt.encode({
                "jti": sid, "iss": "gatelab-local", "aud": "gatelab-download",
                "iat": now, "exp": now + SESSION_TTL,
            }, self.session_key, algorithm="HS256")

    def _signature(self, sid, key, exp, nonce):
        message = f"GET\n{sid}\n{key}\n{exp}\n{nonce}".encode()
        return hmac.new(self.link_key, message, sha256).hexdigest()

    def issue(self, token, key):
        with self.lock:
            session = self._lookup(token)
            if not session:
                return {"code": "login_required"}, 401
            if key not in ASSETS or key not in session.owned:
                return {"code": "purchase_required"}, 403
            exp = min(int(self.clock()) + TICKET_TTL, session.expires)
            nonce = secrets.token_urlsafe(18)
            session.outstanding[key] = nonce
            sig = self._signature(session.sid, key, exp, nonce)
            query = urlencode({"exp": exp, "nonce": nonce, "sig": sig})
            return {"url": f"/delivery/{key}?{query}", "expires": exp}, 200

    def redeem(self, token, key, query):
        # Authorize and consume the grant in one critical section. Only then read data.
        with self.lock:
            session = self._lookup(token)
            if not session:
                return None, 401
            if key not in ASSETS or key not in session.owned:
                return None, 403
            if set(query) != {"exp", "nonce", "sig"} or any(
                len(query.getlist(k)) != 1 for k in query
            ):
                return None, 403
            exp, nonce, sig = query["exp"], query["nonce"], query["sig"]
            if not (exp.isascii() and exp.isdigit() and len(exp) <= 12
                    and sig.isascii() and session.outstanding.get(key) == nonce):
                return None, 403
            expected = self._signature(session.sid, key, exp, nonce)
            if not hmac.compare_digest(sig, expected) or int(exp) <= self.clock():
                return None, 403
            del session.outstanding[key]
            return ASSETS[key], 200
