"""Signed tokens, role checks and rate limiting for the API."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from collections import defaultdict, deque

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from config.settings import get_settings

TOKEN_TTL = 12 * 3600
bearer = HTTPBearer(auto_error=False)


def issue_token(user_id: int, role: str) -> str:
    body = base64.urlsafe_b64encode(json.dumps({"uid": user_id, "role": role, "exp": int(time.time()) + TOKEN_TTL}).encode())
    sig = hmac.new(get_settings().secret_key.encode(), body, hashlib.sha256).hexdigest()
    return f"{body.decode()}.{sig}"


def verify_token(token: str) -> dict | None:
    try:
        body, sig = token.rsplit(".", 1)
        good = hmac.new(get_settings().secret_key.encode(), body.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, good):
            return None
        data = json.loads(base64.urlsafe_b64decode(body))
        return data if data["exp"] > time.time() else None
    except Exception:
        return None


def current_user(cred: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict | None:
    return verify_token(cred.credentials) if cred else None


def require_user(user: dict | None = Depends(current_user)) -> dict:
    if not user:
        raise HTTPException(401, "Authentication required")
    return user


def require_admin(user: dict = Depends(require_user)) -> dict:
    if user.get("role") != "admin":
        raise HTTPException(403, "Administrator access required")
    return user


class RateLimiter:
    def __init__(self) -> None:
        self.hits: dict[str, deque] = defaultdict(deque)

    def check(self, key: str, limit: int | None = None, window: int = 60) -> bool:
        limit = limit or get_settings().rate_limit_per_minute
        q, now = self.hits[key], time.time()
        while q and q[0] < now - window:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        return True


limiter = RateLimiter()


def rate_limited(request: Request) -> None:
    ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "anon").split(",")[0]
    if not limiter.check(f"{ip}:{request.url.path}"):
        raise HTTPException(429, "Too many requests – please wait a minute.")
