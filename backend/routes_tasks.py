"""Task routes: CRUD, filters, quick status change, reassignment.

Scoping (consistent with calls): admins/managers see all practice tasks;
accountant/staff see only tasks assigned to them and may update status/notes.
"""
import re
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Depends

from database import db
from models import Task, TaskCreate, TaskUpdate, TaskListResponse
from auth import (get_current_user, require_roles, MANAGER_ROLES,
                  ROLE_SUPER_ADMIN, ROLE_PRACTICE_ADMIN, ROLE_RECEPTION_MANAGER, ROLE_ACCOUNTANT)
from audit import log_audit
from task_engine import create_notification

router = APIRouter(prefix="/tasks", tags=["tasks"])


def _task_visibility(user: dict) -> dict:
    if user["role"] == ROLE_SUPER_ADMIN:
        return {}
    if user["role"] in (ROLE_PRACTICE_ADMIN, ROLE_RECEPTION_MANAGER):
        return {"practice_id": user.get("practice_id")}
    return {"practice_id": user.get("practice_id"), "assigned_to": user["id"]}


@router.get("", response_model=TaskListResponse)
async def list_tasks(
    user: dict = Depends(get_current_user),
    status: Optional[str] = None,
    priority: Optional[str] = None,
    assigned_to: Optional[str] = None,
    action_type: Optional[str] = None,
    escalation_type: Optional[str] = None,
    source_call_id: Optional[str] = None,
    contact_id: Optional[str] = None,
    due_from: Optional[str] = None,
    due_to: Optional[str] = None,
    open_only: bool = False,
    search: Optional[str] = None,
    page: int = 1,
    limit: int = 100,
):
    query = _task_visibility(user)
    if status:
        query["status"] = {"$in": status.split(",")}
    elif open_only:
        query["status"] = {"$in": ["new", "assigned", "in_progress", "waiting_on_client", "waiting_on_staff"]}
    if priority:
        query["priority"] = priority
    if assigned_to:
        query["assigned_to"] = assigned_to
    if action_type:
        query["action_type"] = action_type
    if escalation_type:
        query["escalation_type"] = escalation_type
    if source_call_id:
        query["source_call_id"] = source_call_id
    if contact_id:
        query["contact_id"] = contact_id
    if due_from or due_to:
        rng = {}
        if due_from:
            rng["$gte"] = due_from
        if due_to:
            rng["$lte"] = due_to
        query["due_date"] = rng
    if search:
        rx = {"$regex": re.escape(search.strip()), "$options": "i"}
        query["$or"] = [{"title": rx}, {"description": rx}]
    total = await db.tasks.count_documents(query)
    page = max(1, page)
    limit = min(max(1, limit), 300)
    pages = max(1, -(-total // limit))
    docs = (await db.tasks.find(query, {"_id": 0})
            .sort([("due_date", 1), ("created_at", -1)])
            .skip((page - 1) * limit).limit(limit).to_list(limit))
    return TaskListResponse(items=[Task(**d) for d in docs], total=total, page=page, pages=pages)


@router.get("/{task_id}", response_model=Task)
async def get_task(task_id: str, user: dict = Depends(get_current_user)):
    doc = await db.tasks.find_one({"id": task_id, **_task_visibility(user)}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Task not found")
    return Task(**doc)


@router.post("", response_model=Task, status_code=201)
async def create_task(req: TaskCreate, user: dict = Depends(require_roles(*MANAGER_ROLES, ROLE_ACCOUNTANT))):
    practice_id = user.get("practice_id")
    if not practice_id:
        first = await db.practices.find_one({}, {"_id": 0, "id": 1})
        practice_id = first["id"] if first else None
    data = req.model_dump()
    if data.get("assigned_to") and data.get("status") == "new":
        data["status"] = "assigned"
    task = Task(**data, practice_id=practice_id, created_by=user["id"])
    await db.tasks.insert_one(dict(task.model_dump(mode="json")))
    await log_audit(user, "task_created", "task", entity_id=task.id, metadata={"title": task.title})
    if task.assigned_to and task.assigned_to != user["id"]:
        await create_notification(
            db, user_id=task.assigned_to, practice_id=practice_id,
            ntype="task_assigned", title=f"New task: {task.title}",
            body=f"Assigned to you by {user['name']}.",
            entity_type="task", entity_id=task.id)
    return task


@router.patch("/{task_id}", response_model=Task)
async def update_task(task_id: str, req: TaskUpdate, user: dict = Depends(get_current_user)):
    existing = await db.tasks.find_one({"id": task_id, **_task_visibility(user)}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Task not found")
    updates = req.model_dump(exclude_unset=True)
    # accountant/staff may only change status and internal_notes on their own tasks
    if user["role"] not in MANAGER_ROLES:
        disallowed = set(updates.keys()) - {"status", "internal_notes"}
        if disallowed:
            raise HTTPException(status_code=403, detail=f"You may only update status and notes ({', '.join(sorted(disallowed))} not allowed)")
    if updates.get("status") == "completed" and existing.get("status") != "completed":
        updates["completion_date"] = datetime.now(timezone.utc).isoformat()
    reassigned_to = None
    if "assigned_to" in updates and updates["assigned_to"] != existing.get("assigned_to"):
        reassigned_to = updates["assigned_to"]
        if updates["assigned_to"] and existing.get("status") == "new":
            updates["status"] = updates.get("status") or "assigned"
    updates["updated_at"] = datetime.now(timezone.utc).isoformat()
    merged = {**existing, **updates}
    await db.tasks.update_one({"id": task_id}, {"$set": updates})
    await log_audit(user, "task_updated", "task", entity_id=task_id, metadata={"fields": list(updates.keys())})
    if reassigned_to and reassigned_to != user["id"]:
        await create_notification(
            db, user_id=reassigned_to, practice_id=existing["practice_id"],
            ntype="task_assigned", title=f"Task reassigned to you: {existing['title']}",
            body=f"Reassigned by {user['name']}.",
            entity_type="task", entity_id=task_id)
    return Task(**merged)


@router.delete("/{task_id}")
async def delete_task(task_id: str, user: dict = Depends(require_roles(*MANAGER_ROLES))):
    result = await db.tasks.delete_one({"id": task_id, **_task_visibility(user)})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Task not found")
    await log_audit(user, "task_deleted", "task", entity_id=task_id)
    return {"ok": True}
