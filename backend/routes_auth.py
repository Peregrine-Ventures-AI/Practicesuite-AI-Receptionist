"""Auth routes: login, me, logout. JWT Bearer tokens (see auth.py docstring)."""
from fastapi import APIRouter, HTTPException, Depends

from database import db
from models import LoginRequest, LoginResponse, UserPublic
from auth import (verify_password, create_access_token, get_current_user,
                  check_lockout, record_failed_login, clear_failed_logins)
from audit import log_audit

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=LoginResponse)
async def login(req: LoginRequest):
    email = req.email.strip().lower()
    await check_lockout(email)
    user = await db.users.find_one({"email": email}, {"_id": 0})
    if not user or not verify_password(req.password, user["password_hash"]):
        await record_failed_login(email)
        await log_audit(None, "login_failed", "user", metadata={"email": email})
        raise HTTPException(status_code=401, detail="Invalid email or password")
    await clear_failed_logins(email)
    await log_audit(user, "login_success", "user", entity_id=user["id"])
    token = create_access_token(user)
    user.pop("password_hash", None)
    return LoginResponse(token=token, user=UserPublic(**user))


@router.get("/me", response_model=UserPublic)
async def me(user: dict = Depends(get_current_user)):
    return UserPublic(**user)


@router.post("/logout")
async def logout(user: dict = Depends(get_current_user)):
    # Stateless JWT: client discards the token. Recorded for the audit trail.
    await log_audit(user, "logout", "user", entity_id=user["id"])
    return {"ok": True}
