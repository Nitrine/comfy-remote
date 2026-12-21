"""폰처럼 이 PC 밖에서 열 때만 비밀번호를 묻는 얇은 문지기

config.toml [server] password_hash 가 비어 있으면 아무것도 안 해요.
이 PC(127.0.0.1)에서 여는 건 항상 통과해요. 같은 PC의 프록시(예: Tailscale serve)를 거친 요청도 마찬가지예요.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from http.cookies import SimpleCookie

COOKIE = "cr_auth"
OPEN_PATHS = {"/login", "/api/login", "/manifest.webmanifest", "/favicon.ico"}
LOOPBACK = {"127.0.0.1", "::1", "localhost", "testclient"}


def hash_password(pw: str, iterations: int = 200_000) -> str:
    salt = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), iterations).hex()
    return f"pbkdf2_sha256${iterations}${salt}${h}"


def check_password(pw: str, stored: str) -> bool:
    try:
        algo, it, salt, h = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        got = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), int(it)).hex()
        return hmac.compare_digest(got, h)
    except (ValueError, TypeError):
        return False


def cookie_token(secret: str, password_hash: str) -> str:
    """비밀번호를 바꾸면 예전 쿠키는 저절로 무효"""
    return hmac.new(secret.encode(), password_hash.encode(), hashlib.sha256).hexdigest()


def is_local(host: str | None) -> bool:
    return (host or "") in LOOPBACK or (host or "").startswith("127.")


class AuthMiddleware:
    """ASGI 미들웨어 (HTTP와 웹소켓 둘 다 막아야 해서 순수 ASGI로)"""

    def __init__(self, app, cfg):
        self.app, self.cfg = app, cfg

    def _ok(self, scope) -> bool:
        cfg = self.cfg
        if not cfg.password_hash or not cfg.secret:
            return True
        client = scope.get("client")
        if is_local(client[0] if client else None):
            return True
        if scope.get("path", "") in OPEN_PATHS:
            return True
        for k, v in scope.get("headers", []):
            if k == b"cookie":
                c = SimpleCookie()
                try:
                    c.load(v.decode("latin-1"))
                except Exception:
                    continue
                m = c.get(COOKIE)
                if m and hmac.compare_digest(m.value, cookie_token(cfg.secret, cfg.password_hash)):
                    return True
        return False

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket") or self._ok(scope):
            return await self.app(scope, receive, send)
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 4401})
            return
        path = scope.get("path", "")
        if path.startswith("/api/") or path == "/ws":
            body = json.dumps({"detail": "로그인이 필요해요"}, ensure_ascii=False).encode()
            await send({"type": "http.response.start", "status": 401,
                        "headers": [(b"content-type", b"application/json; charset=utf-8")]})
        else:
            body = b""
            await send({"type": "http.response.start", "status": 303,
                        "headers": [(b"location", b"/login"), (b"cache-control", b"no-store")]})
        await send({"type": "http.response.body", "body": body})
