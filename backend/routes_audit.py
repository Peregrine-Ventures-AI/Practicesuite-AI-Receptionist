"""Audit log viewer endpoints (admin + super_admin). Events recorded since Phase 1."""
from typing import Optional

from fastapi import APIRouter, Depends

from database import db
from auth import require_roles, practice_scope, ADMIN_ROLES

router = APIRouter(prefix="/audit-logs", tags=["audit"])


def _scope(user: dict) -> dict:
    base = practice_scope(user)
    if not base:
        return {}
    # practice admins also see practice-less events raised by their own users (e.g. failed logins)
    return {"$or": [base, {"practice_id": None}]}


@router.get("/meta")
async def audit_meta(user: dict = Depends(require_roles(*ADMIN_ROLES))):
    scope = _scope(user)
    actions = sorted(a for a in await db.audit_logs.distinct("action", scope) if a)
    entity_types = sorted(e for e in await db.audit_logs.distinct("entity_type", scope) if e)
    users = await db.users.find(practice_scope(user), {"_id": 0, "id": 1, "name": 1, "email": 1}).to_list(200)
    return {"actions": actions, "entity_types": entity_types, "users": users}


@router.get("")
async def list_audit_logs(user: dict = Depends(require_roles(*ADMIN_ROLES)),
                          user_id: Optional[str] = None, action: Optional[str] = None,
                          entity_type: Optional[str] = None,
                          date_from: Optional[str] = None, date_to: Optional[str] = None,
                          page: int = 1, limit: int = 50):
    query = _scope(user)
    if user_id:
        query["user_id"] = user_id
    if action:
        query["action"] = action
    if entity_type:
        query["entity_type"] = entity_type
    if date_from or date_to:
        ts = {}
        if date_from:
            ts["$gte"] = date_from
        if date_to:
            ts["$lte"] = date_to + "T23:59:59" if len(date_to) == 10 else date_to
        query["timestamp"] = ts
    limit = max(1, min(limit, 200))
    total = await db.audit_logs.count_documents(query)
    docs = await db.audit_logs.find(query, {"_id": 0}).sort("timestamp", -1) \
        .skip((max(page, 1) - 1) * limit).limit(limit).to_list(limit)
    return {"items": docs, "total": total, "page": page, "pages": max(1, -(-total // limit))}
