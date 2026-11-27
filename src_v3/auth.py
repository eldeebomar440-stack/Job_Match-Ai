"""Lightweight password hashing and signed HTTP-only cookie session management."""
from __future__ import annotations

import os
import secrets
from pathlib import Path
from typing import Any

import bcrypt
from fastapi import Cookie, HTTPException, Response
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from .config import BASE_DIR
from .database import get_user_by_id

SESSION_COOKIE_NAME = 'jobmatch_session'
SESSION_MAX_AGE = 60 * 60 * 24 * 7  # 7 days


def _get_session_secret() -> str:
    env_secret = os.getenv('SESSION_SECRET', '').strip()
    if env_secret:
        return env_secret
    secret_file = BASE_DIR / 'data' / '.session_secret'
    secret_file.parent.mkdir(parents=True, exist_ok=True)
    if secret_file.exists():
        val = secret_file.read_text(encoding='utf-8').strip()
        if val:
            return val
    generated = secrets.token_urlsafe(48)
    secret_file.write_text(generated, encoding='utf-8')
    return generated


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(_get_session_secret(), salt='jobmatch-session-v1')


def hash_password(password: str) -> str:
    pw_bytes = password.encode('utf-8')
    return bcrypt.hashpw(pw_bytes, bcrypt.gensalt()).decode('utf-8')


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode('utf-8'), password_hash.encode('utf-8'))
    except Exception:
        return False


def create_session_token(user_id: int) -> str:
    return _serializer().dumps({'uid': user_id})


def decode_session_token(token: str) -> int | None:
    if not token:
        return None
    try:
        data = _serializer().loads(token, max_age=SESSION_MAX_AGE)
        uid = data.get('uid')
        return int(uid) if uid is not None else None
    except (BadSignature, SignatureExpired, ValueError, TypeError):
        return None


def set_session_cookie(response: Response, user_id: int) -> None:
    token = create_session_token(user_id)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=SESSION_MAX_AGE,
        httponly=True,
        samesite='lax',
        path='/',
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(key=SESSION_COOKIE_NAME, path='/')


def get_optional_user(
    jobmatch_session: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict[str, Any] | None:
    if not jobmatch_session:
        return None
    uid = decode_session_token(jobmatch_session)
    if uid is None:
        return None
    return get_user_by_id(uid)


def get_current_user(
    jobmatch_session: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict[str, Any]:
    user = get_optional_user(jobmatch_session)
    if not user:
        raise HTTPException(status_code=401, detail='Authentication required. Please log in.')
    return user
