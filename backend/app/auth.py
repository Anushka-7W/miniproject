"""Admin authentication: scrypt password hashing, server-side sessions, lockout, role checks."""
import hashlib
import hmac
import os
import re
import secrets
import time
from datetime import datetime, timedelta
from typing import Dict, Optional, Tuple

from fastapi import HTTPException, Request

import config
from app import store

_N, _R, _P = 2 ** 14, 8, 1
_FAILS: Dict[str, Tuple[int, float]] = {}      # key -> (failure count, locked_until epoch)
_DUMMY_HASH: Optional[str] = None


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return f"scrypt${_N}${_R}${_P}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, n, r, p, salt, dk = stored.split("$")
        calc = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt),
                              n=int(n), r=int(r), p=int(p), dklen=len(dk) // 2)
        return hmac.compare_digest(calc.hex(), dk)
    except Exception:
        return False


def create_user(username: str, password: str, role: str = "admin", update: bool = False) -> None:
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,64}", username):
        raise ValueError("Username must be 3-64 characters: letters, digits, . _ -")
    if len(password) < 12:
        raise ValueError("Password must be at least 12 characters.")
    if role not in ("admin", "viewer"):
        raise ValueError("Role must be 'admin' or 'viewer'.")
    with store.connect() as c:
        exists = c.execute("SELECT 1 FROM admin_users WHERE username=?", (username,)).fetchone()
        if exists and not update:
            raise ValueError("User already exists (use --update to change password/role).")
        if exists:
            c.execute("UPDATE admin_users SET password_hash=?, role=?, active=1 WHERE username=?",
                      (hash_password(password), role, username))
        else:
            c.execute("INSERT INTO admin_users(username, password_hash, role, active, created_at) VALUES(?,?,?,1,?)",
                      (username, hash_password(password), role, datetime.now().isoformat(timespec="seconds")))


def list_users():
    with store.connect() as c:
        return [dict(r) for r in c.execute("SELECT username, role, active, created_at FROM admin_users").fetchall()]


def authenticate(username: str, password: str) -> Optional[dict]:
    global _DUMMY_HASH
    with store.connect() as c:
        row = c.execute("SELECT * FROM admin_users WHERE username=? AND active=1", (username,)).fetchone()
    if row is None:                                   # equalise timing for unknown users
        _DUMMY_HASH = _DUMMY_HASH or hash_password("dummy-password-for-timing")
        verify_password(password, _DUMMY_HASH)
        return None
    return {"username": row["username"], "role": row["role"]} if verify_password(password, row["password_hash"]) else None


# ---- lockout -----------------------------------------------------------------
def is_locked(key: str) -> bool:
    _, until = _FAILS.get(key, (0, 0.0))
    return until > time.time()


def record_failure(key: str) -> None:
    count, until = _FAILS.get(key, (0, 0.0))
    count += 1
    if count >= config.ADMIN_MAX_FAILED_LOGINS:
        _FAILS[key] = (0, time.time() + config.ADMIN_LOCKOUT_MINUTES * 60)
    else:
        _FAILS[key] = (count, until)


def clear_failures(key: str) -> None:
    _FAILS.pop(key, None)


# ---- sessions ----------------------------------------------------------------
def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(username: str) -> Tuple[str, datetime]:
    token = secrets.token_urlsafe(32)
    now = datetime.now()
    expires = now + timedelta(minutes=config.ADMIN_SESSION_TTL_MINUTES)
    with store.connect() as c:
        c.execute("DELETE FROM admin_sessions WHERE expires_at < ?", (now.isoformat(timespec="seconds"),))
        c.execute("INSERT INTO admin_sessions(token_hash, username, created_at, expires_at) VALUES(?,?,?,?)",
                  (_hash(token), username, now.isoformat(timespec="seconds"), expires.isoformat(timespec="seconds")))
    return token, expires


def delete_session(token: str) -> None:
    with store.connect() as c:
        c.execute("DELETE FROM admin_sessions WHERE token_hash=?", (_hash(token),))


def _user_for_token(token: str) -> Optional[dict]:
    with store.connect() as c:
        row = c.execute(
            "SELECT u.username, u.role FROM admin_sessions s JOIN admin_users u ON u.username=s.username "
            "WHERE s.token_hash=? AND s.expires_at > ? AND u.active=1",
            (_hash(token), datetime.now().isoformat(timespec="seconds"))).fetchone()
    return {"username": row["username"], "role": row["role"]} if row else None


# ---- FastAPI dependencies ----------------------------------------------------
def current_admin(request: Request) -> dict:
    token = request.cookies.get(config.ADMIN_COOKIE_NAME)
    user = _user_for_token(token) if token else None
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required")
    if request.method not in ("GET", "HEAD", "OPTIONS") and \
            request.headers.get("x-requested-with") != "admin-dashboard":
        raise HTTPException(status_code=403, detail="Missing CSRF header")
    return user


def require_admin_role(request: Request) -> dict:
    user = current_admin(request)
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Your role cannot perform this action")
    return user