"""Task engine: converts call suggested_actions into assigned tasks + notifications.

Notification creation is channel-agnostic: `create_notification` writes a record;
future channels (websocket push, email, SMS) hook into that single function.
"""
import uuid
from datetime import datetime, timezone, timedelta

from models import Task

# Routing map: action_type -> route. Stored per-practice in settings.task_routing
# (editable in the Settings phase); this is the default.
DEFAULT_TASK_ROUTING = {
    "escalate_to_accountant": "accountant",
    "review_tax_question": "accountant",
    "review_urgent": "accountant",
    "follow_up_invoice": "practice_admin",
    "callback": "reception_manager",
    "send_email": "reception_manager",
    "request_documents": "reception_manager",
    "book_appointment": "reception_manager",
    "update_client_record": "reception_manager",
}

DUE_OFFSET_DAYS = {"urgent": 0, "high": 1, "normal": 3, "low": 7}

# Formalised escalation taxonomy (Phase 5): action_type -> escalation_type
ESCALATION_BY_ACTION = {
    "escalate_to_accountant": "accountant_escalation",
    "review_tax_question": "accountant_escalation",
    "review_urgent": "urgent_callback",
    "callback": "general_callback",
    "follow_up_invoice": "billing_follow_up",
    "request_documents": "missing_documents",
    "send_email": "admin_follow_up",
    "book_appointment": "admin_follow_up",
    "update_client_record": "admin_follow_up",
}


async def _first_user_with_role(db, practice_id: str, role: str):
    return await db.users.find_one({"practice_id": practice_id, "role": role}, {"_id": 0})


async def resolve_assignee(db, practice_id: str, route: str, contact: dict = None):
    """Resolve a routing key (role name OR specific user id) to a user id."""
    direct = await db.users.find_one(
        {"id": route, "practice_id": practice_id, "active": {"$ne": False}}, {"_id": 0, "id": 1})
    if direct:
        return direct["id"]
    if route == "accountant":
        if contact and contact.get("assigned_accountant_id"):
            user = await db.users.find_one(
                {"id": contact["assigned_accountant_id"], "practice_id": practice_id}, {"_id": 0})
            if user:
                return user["id"]
        user = await _first_user_with_role(db, practice_id, "accountant")
        return user["id"] if user else None
    user = await _first_user_with_role(db, practice_id, route)
    return user["id"] if user else None


async def create_notification(db, *, user_id: str, practice_id: str, ntype: str,
                              title: str, body: str, entity_type: str, entity_id: str):
    """Channel-agnostic notification record. In-app polling reads these;
    websocket/email/SMS channels can be added here without touching callers."""
    await db.notifications.insert_one({
        "id": str(uuid.uuid4()),
        "user_id": user_id,
        "practice_id": practice_id,
        "type": ntype,
        "title": title,
        "body": body,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "read": False,
        "created_at": datetime.now(timezone.utc).isoformat(),
    })


async def create_tasks_from_call(db, call, contact: dict = None, practice: dict = None) -> list:
    """Create tasks from a call's suggested_actions, auto-assigned per routing rules."""
    routing = (practice or {}).get("settings", {}).get("task_routing") or DEFAULT_TASK_ROUTING
    tasks = []
    caller = call.caller_name or (contact or {}).get("first_name") or "caller"
    for sa in call.suggested_actions:
        action_type = sa.action_type.value if hasattr(sa.action_type, "value") else sa.action_type
        priority = sa.priority.value if hasattr(sa.priority, "value") else sa.priority
        route = routing.get(action_type, "reception_manager")
        assignee = await resolve_assignee(db, call.practice_id, route, contact)
        due = (datetime.now(timezone.utc) + timedelta(days=DUE_OFFSET_DAYS.get(priority, 3))).date().isoformat()
        task = Task(
            title=sa.title,
            description=sa.notes or None,
            action_type=action_type,
            contact_id=call.contact_id,
            source_call_id=call.id,
            assigned_to=assignee,
            due_date=due,
            priority=priority,
            status="assigned" if assignee else "new",
            escalation_type=ESCALATION_BY_ACTION.get(action_type),
            preferred_contact_method=(contact or {}).get("preferred_contact_method") or "phone",
            practice_id=call.practice_id,
            created_by=None,
        )
        await db.tasks.insert_one(dict(task.model_dump(mode="json")))
        tasks.append(task)
        if assignee:
            await create_notification(
                db, user_id=assignee, practice_id=call.practice_id,
                ntype="task_assigned",
                title=f"New task: {sa.title}",
                body=f"Auto-created from a call with {caller} ({priority} priority).",
                entity_type="task", entity_id=task.id,
            )
    return tasks


async def notify_for_call(db, call):
    """Call-level notifications: urgent/complaint -> admins+manager; escalated -> assignee."""
    category = call.category.value if hasattr(call.category, "value") else call.category
    priority = call.priority.value if hasattr(call.priority, "value") else call.priority
    outcome = call.outcome.value if hasattr(call.outcome, "value") else call.outcome
    caller = call.caller_name or "Unknown caller"

    if priority == "urgent" or category == "complaint":
        admins = await db.users.find(
            {"practice_id": call.practice_id, "role": {"$in": ["practice_admin", "reception_manager"]}},
            {"_id": 0}).to_list(20)
        label = "Complaint" if category == "complaint" else "Urgent call"
        for admin in admins:
            await create_notification(
                db, user_id=admin["id"], practice_id=call.practice_id,
                ntype="urgent_call",
                title=f"{label}: {caller}",
                body=call.summary[:180],
                entity_type="call", entity_id=call.id,
            )

    if outcome == "escalated" and call.assigned_to:
        await create_notification(
            db, user_id=call.assigned_to, practice_id=call.practice_id,
            ntype="call_escalated",
            title=f"Call escalated to you: {caller}",
            body=call.summary[:180],
            entity_type="call", entity_id=call.id,
        )
