"""Global topbar search across contacts, calls and tasks (practice + role scoped)."""
import re

from fastapi import APIRouter, Depends, Query

from database import db
from auth import get_current_user, practice_scope, MANAGER_ROLES

router = APIRouter(prefix="/search", tags=["search"])


@router.get("")
async def global_search(user: dict = Depends(get_current_user),
                        q: str = Query(min_length=2, max_length=80)):
    rx = {"$regex": re.escape(q.strip()), "$options": "i"}
    scope = practice_scope(user)

    contacts = await db.contacts.find(
        {**scope, "$or": [{"first_name": rx}, {"last_name": rx}, {"business_name": rx},
                          {"email": rx}, {"phone": rx}, {"mobile": rx}]},
        {"_id": 0, "id": 1, "first_name": 1, "last_name": 1, "business_name": 1,
         "phone": 1, "mobile": 1, "contact_type": 1}).limit(5).to_list(5)

    call_query = {**scope, "$or": [{"caller_name": rx}, {"caller_phone": rx}, {"summary": rx}]}
    if user["role"] not in MANAGER_ROLES:
        call_query["assigned_to"] = user["id"]
    calls = await db.calls.find(
        call_query, {"_id": 0, "id": 1, "caller_name": 1, "caller_phone": 1,
                     "summary": 1, "category": 1, "created_at": 1}
    ).sort("created_at", -1).limit(5).to_list(5)

    task_query = {**scope, "$or": [{"title": rx}, {"description": rx}]}
    if user["role"] not in MANAGER_ROLES:
        task_query["assigned_to"] = user["id"]
    tasks = await db.tasks.find(
        task_query, {"_id": 0, "id": 1, "title": 1, "status": 1, "priority": 1, "due_date": 1}
    ).sort("created_at", -1).limit(5).to_list(5)

    return {
        "contacts": [{**c, "name": (f"{c.get('first_name') or ''} {c.get('last_name') or ''}".strip()
                                    or c.get("business_name") or "Unnamed")} for c in contacts],
        "calls": calls,
        "tasks": tasks,
    }
