"""Auth utilities: bcrypt hashing, JWT bearer tokens, RBAC dependencies, brute-force protection.

Mechanism (documented for testers): JWT Bearer tokens. POST /api/auth/login returns
{token, user}; send `Authorization: Bearer <token>` on all protected endpoints.
Access token TTL: 24h. No refresh flow in Phase 1.
"""
import os
from datetime import datetime, timezone, timedelta

import bcrypt
import jwt
from fastapi import Request, HTTPException, Depends

from database import db

JWT_ALGORITHM = "HS256"
TOKEN_TTL_HOURS = 24

ROLE_SUPER_ADMIN = "super_admin"
ROLE_PRACTICE_ADMIN = "practice_admin"
ROLE_RECEPTION_MANAGER = "reception_manager"
ROLE_ACCOUNTANT = "accountant"
ROLE_STAFF = "staff"
ALL_ROLES = [ROLE_SUPER_ADMIN, ROLE_PRACTICE_ADMIN, ROLE_RECEPTION_MANAGER, ROLE_ACCOUNTANT, ROLE_STAFF]

# Roles allowed to manage (create/edit/delete) calls, contacts, scripts
MANAGER_ROLES = [ROLE_SUPER_ADMIN, ROLE_PRACTICE_ADMIN, ROLE_RECEPTION_MANAGER]
# Roles allowed to change practice config / integrations / users
ADMIN_ROLES = [ROLE_SUPER_ADMIN, ROLE_PRACTICE_ADMIN]

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_MINUTES = 15


def get_jwt_secret() -> str:
    return os.environ['JWT_SECRET']


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))


def create_access_token(user: dict) -> str:
    payload = {
        "sub": user["id"],
        "email": user["email"],
        "role": user["role"],
        "practice_id": user.get("practice_id"),
        "exp": datetime.now(timezone.utc) + timedelta(hours=TOKEN_TTL_HOURS),
        "type": "access",
    }
    return jwt.encode(payload, get_jwt_secret(), algorithm=JWT_ALGORITHM)


async def get_current_user(request: Request) -> dict:
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Not authenticated")
    token = auth_header[7:]
    try:
        payload = jwt.decode(token, get_jwt_secret(), algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")
    if payload.get("type") != "access":
        raise HTTPException(status_code=401, detail="Invalid token type")
    user = await db.users.find_one({"id": payload["sub"]}, {"_id": 0, "password_hash": 0})
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    if user.get("active") is False:
        raise HTTPException(status_code=401, detail="Account deactivated")
    return user


def require_roles(*roles):
    """Dependency factory enforcing role membership at the API level."""
    async def dependency(user: dict = Depends(get_current_user)) -> dict:
        if user["role"] not in roles:
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        return user
    return dependency


def practice_scope(user: dict) -> dict:
    """Mongo filter limiting queries to the user's practice. Super admin sees all."""
    if user["role"] == ROLE_SUPER_ADMIN:
        return {}
    return {"practice_id": user.get("practice_id")}


# ---- Brute force protection (5 fails -> 15 min lockout, keyed by email) ----

async def check_lockout(email: str):
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=LOCKOUT_MINUTES)).isoformat()
    count = await db.login_attempts.count_documents({"identifier": email, "timestamp": {"$gte": cutoff}})
    if count >= MAX_FAILED_ATTEMPTS:
        raise HTTPException(status_code=429, detail="Too many failed login attempts. Try again in 15 minutes.")


async def record_failed_login(email: str):
    await db.login_attempts.insert_one({"identifier": email, "timestamp": datetime.now(timezone.utc).isoformat()})


async def clear_failed_logins(email: str):
    await db.login_attempts.delete_many({"identifier": email})
