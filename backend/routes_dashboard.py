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


async def _wa_message_count(base: dict, since_iso: str) -> int:
    match = {"practice_id": base["practice_id"]} if base.get("practice_id") else {}
    res = await db.wa_conversations.aggregate([
        {"$match": match},
        {"$unwind": "$messages"},
        {"$match": {"messages.timestamp": {"$gte": since_iso}}},
        {"$count": "n"},
    ]).to_list(1)
    return res[0]["n"] if res else 0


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
        "callback_requests": await count({"outcome": "callback_requested"}),
        "unresolved": await count({"outcome": {"$in": ["escalated", "callback_requested"]}}),
        "outbound_calls": await count({"direction": "outbound"}),
        "whatsapp_messages": await _wa_message_count(base, since_iso),
    }


async def _appt_metrics(scope: dict, since_iso: str) -> dict:
    return {
        "appointments_booked": await db.appointments.count_documents(
            {**scope, "created_at": {"$gte": since_iso}, "status": {"$ne": "cancelled"}}),
        "appointments_cancelled": await db.appointments.count_documents(
            {**scope, "status": "cancelled", "updated_at": {"$gte": since_iso}}),
        "appointments_rescheduled": await db.appointments.count_documents(
            {**scope, "status": "rescheduled", "updated_at": {"$gte": since_iso}}),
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

    appt_scope = dict(base)
    if "assigned_to" in appt_scope:
        appt_scope.pop("assigned_to")
        appt_scope["staff_id"] = user["id"]

    today_metrics = {**(await _call_metrics(base, today_start.isoformat())),
                     **(await _appt_metrics(appt_scope, today_start.isoformat()))}
    week_metrics = {**(await _call_metrics(base, week_start.isoformat())),
                    **(await _appt_metrics(appt_scope, week_start.isoformat()))}

    return {
        "today": today_metrics,
        "week": week_metrics,
        "open_tasks": open_tasks,
        "urgent_open_tasks": urgent_open_tasks,
    }
