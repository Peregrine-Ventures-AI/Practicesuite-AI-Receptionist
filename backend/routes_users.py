"""User management routes."""
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Depends

from database import db
from models import UserPublic, UserCreate, UserUpdate
from auth import (get_current_user, require_roles, hash_password,
                  ROLE_SUPER_ADMIN, ADMIN_ROLES)
from audit import log_audit

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=List[UserPublic])
async def list_users(user: dict = Depends(get_current_user), practice_id: Optional[str] = None):
    if user["role"] == ROLE_SUPER_ADMIN:
        query = {"practice_id": practice_id} if practice_id else {}
    else:
        query = {"practice_id": user.get("practice_id")}
    docs = await db.users.find(query, {"_id": 0, "password_hash": 0}).to_list(500)
    return [UserPublic(**d) for d in docs]


@router.post("", response_model=UserPublic, status_code=201)
async def create_user(req: UserCreate, user: dict = Depends(require_roles(*ADMIN_ROLES))):
    email = req.email.strip().lower()
    if await db.users.find_one({"email": email}):
        raise HTTPException(status_code=409, detail="A user with this email already exists")
    if user["role"] != ROLE_SUPER_ADMIN:
        if req.role == ROLE_SUPER_ADMIN:
            raise HTTPException(status_code=403, detail="Cannot create a super admin")
        practice_id = user.get("practice_id")
    else:
        practice_id = req.practice_id
    doc = {
        "id": str(uuid.uuid4()),
        "email": email,
        "password_hash": hash_password(req.password),
        "name": req.name,
        "role": req.role,
        "title": req.title,
        "practice_id": practice_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    await db.users.insert_one(dict(doc))
    await log_audit(user, "user_created", "user", entity_id=doc["id"], metadata={"email": email, "role": req.role})
    doc.pop("password_hash")
    return UserPublic(**doc)


@router.put("/{user_id}", response_model=UserPublic)
async def update_user(user_id: str, req: UserUpdate, user: dict = Depends(require_roles(*ADMIN_ROLES))):
    target = await db.users.find_one({"id": user_id}, {"_id": 0, "password_hash": 0})
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    if user["role"] != ROLE_SUPER_ADMIN:
        if target.get("practice_id") != user.get("practice_id") or target["role"] == ROLE_SUPER_ADMIN:
            raise HTTPException(status_code=403, detail="You can only manage users in your own practice")
        if req.role == ROLE_SUPER_ADMIN:
            raise HTTPException(status_code=403, detail="Cannot grant super admin")
    if user_id == user["id"] and req.active is False:
        raise HTTPException(status_code=409, detail="You cannot deactivate your own account")
    updates = req.model_dump(exclude_unset=True, exclude={"password"})
    if req.password:
        updates["password_hash"] = hash_password(req.password)
    if updates:
        await db.users.update_one({"id": user_id}, {"$set": updates})
        await log_audit(user, "user_updated", "user", entity_id=user_id,
                        metadata={"fields": [k for k in updates if k != "password_hash"] +
                                  (["password"] if req.password else [])})
    updated = await db.users.find_one({"id": user_id}, {"_id": 0, "password_hash": 0})
    return UserPublic(**updated)
