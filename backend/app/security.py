import hashlib
import hmac
import secrets
from datetime import timedelta

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .db import database, settings, transaction
from .models import AuditLog, RateLimit, Owner, now

bearer = HTTPBearer(auto_error=False)


def hash_password(password):
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600000)
    return f"{salt}:{digest.hex()}"


def verify_password(password, stored):
    salt, digest = stored.split(":")
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600000)
    return hmac.compare_digest(digest, candidate.hex())


def token(user):
    return jwt.encode({"sub": str(user.id), "exp": now() + timedelta(hours=8),
                       "iat": now(), "iss": "form-force", "ver": user.token_version}, settings.jwt_secret, algorithm="HS256")


def current_owner(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db=Depends(database)):
    if credentials:
        try:
            data = jwt.decode(credentials.credentials, settings.jwt_secret,
                              algorithms=["HS256"], issuer="form-force", options={"require": ["sub", "exp"]})
            user = db.get(Owner, int(data["sub"]))
            if (user and data.get("ver") == user.token_version and
                    (settings.demo_mode or user.email != "owner@formforce.demo")):
                return user
        except (jwt.InvalidTokenError, ValueError):
            pass
    raise HTTPException(401, "Sign in to continue")


def audit(db, user, action, resource):
    db.add(AuditLog(gym_id=user.gym_id, user_id=user.id, action=action, resource=str(resource)))


def rate_limit(key, limit, seconds):
    digest = hashlib.sha256(key.encode()).hexdigest()
    window = int(now().timestamp()) // seconds * seconds
    with transaction() as db:
        insert = pg_insert if db.bind.dialect.name == "postgresql" else sqlite_insert
        stmt = insert(RateLimit).values(key=digest, window=window, attempts=1)
        count = db.execute(stmt.on_conflict_do_update(
            index_elements=["key", "window"],
            set_={"attempts": RateLimit.attempts + 1},
        ).returning(RateLimit.attempts)).scalar_one()
        if count == 1:
            db.execute(delete(RateLimit).where(RateLimit.key == digest, RateLimit.window < window - seconds))
    if count > limit:
        raise HTTPException(429, "Too many requests. Try again shortly.")


def login_limit(request: Request):
    rate_limit("login:" + (request.client.host if request.client else "unknown"), 20, 60)
