"""Dashboard summary metrics (role-scoped, computed for today and this week, UTC)."""
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, Depends

from database import db
from auth import get_current_user, ROLE_SUPER_ADMIN, ROLE_PRACTICE_ADMIN, ROLE_RECEPTION_MANAGER

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

OPEN_STATUSES = ["new", "assigned", "in_progress", "waiting_on_client", "waiting_on_staff"]


def _call_scope(user: dict) -> dict:
    if user["role"] == ROLE_SUPER_ADMIN:
        return {}
    if user["role"] in (ROLE_PRACTICE_ADMIN, ROLE_RECEPTION_MANAGER):
        return {"practice_id": user.get("practice_id")}
    return {"practice_id": user.get("practice_id"), "assigned_to": user["id"]}


async def _call_metrics(base: dict, since_iso: str) -> dict:
    q = {**base, "created_at": {"$gte": since_iso}}

    async def count(extra):
        return await db.calls.count_documents({**q, **extra})

    total = await count({})
    answered = await count({"answered": {"$ne": False}})
    # Client calls: matched contact of type client
    client_ids = [c["id"] async for c in db.contacts.find(
        {"contact_type": "client", **({"practice_id": base["practice_id"]} if base.get("practice_id") else {})},
        {"_id": 0, "id": 1})]
    return {
        "total_calls": total,
        "answered_calls": answered,
        "missed_calls": total - answered,
        "new_leads": await count({"category": "new_client_enquiry"}),
        "existing_client_calls": await count({"contact_id": {"$in": client_ids}}),
        "appointments_booked": await count({"outcome": "appointment_booked"}),
        "callback_requests": await count({"outcome": "callback_requested"}),
        "unresolved": await count({"outcome": {"$in": ["escalated", "callback_requested"]}}),
        "outbound_calls": await count({"direction": "outbound"}),
        "whatsapp_messages": 0,  # placeholder until the WhatsApp phase
    }


@router.get("/summary")
async def dashboard_summary(user: dict = Depends(get_current_user)):
    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_start = today_start - timedelta(days=today_start.weekday())

    base = _call_scope(user)
    task_scope = dict(base)
    if "assigned_to" not in task_scope and user["role"] not in (ROLE_SUPER_ADMIN, ROLE_PRACTICE_ADMIN, ROLE_RECEPTION_MANAGER):
        task_scope["assigned_to"] = user["id"]

    open_tasks = await db.tasks.count_documents({**task_scope, "status": {"$in": OPEN_STATUSES}})
    urgent_open_tasks = await db.tasks.count_documents(
        {**task_scope, "status": {"$in": OPEN_STATUSES}, "priority": "urgent"})

    return {
        "today": await _call_metrics(base, today_start.isoformat()),
        "week": await _call_metrics(base, week_start.isoformat()),
        "open_tasks": open_tasks,
        "urgent_open_tasks": urgent_open_tasks,
    }
