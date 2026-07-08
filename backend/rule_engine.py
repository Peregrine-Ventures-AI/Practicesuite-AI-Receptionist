"""Scripts & rules: prompt injection for the AI + post-call rule enforcement.

Two stages:
1. Pre-call: active scripts (tone/wording) and active rules (behavioural
   directives) are injected into the LLM prompt.
2. Post-call: matched rules are ENFORCED on the call record regardless of what
   the LLM produced (forced priority, guaranteed escalation task, assignment).
"""
from datetime import datetime, timezone, timedelta

from models import Task, Priority
from knowledge_retriever import tokens
from task_engine import resolve_assignee, create_notification, DUE_OFFSET_DAYS

PRIORITY_RANK = {"low": 0, "normal": 1, "high": 2, "urgent": 3}


async def load_active_rules(db, practice_id: str) -> list:
    return await db.rules.find(
        {"practice_id": practice_id, "status": "active"}, {"_id": 0}
    ).sort("priority_order", 1).to_list(100)


def _describe_trigger(r: dict) -> str:
    v = r.get("trigger_value") or ""
    return {
        "call_category": f"the call is about '{v.replace('_', ' ')}'",
        "keyword": f"the caller mentions any of: {v}",
        "caller_type": f"the caller is a {v} caller",
        "after_hours": "the call is outside office hours",
    }.get(r["trigger_type"], v)


def _describe_action(r: dict) -> str:
    p = r.get("action_params") or {}
    role = (p.get("role") or "practice admin").replace("_", " ")
    return {
        "escalate_to_role": f"escalate: take a detailed message for the {role}"
                            + (f" and treat the call as {p['priority']} priority" if p.get("priority") else ""),
        "escalate_to_assigned_accountant": "never answer it yourself — take a detailed message and promise a callback from the client's accountant",
        "take_message": "collect full name, phone number, email and reason for calling, then take a message",
        "book_appointment": "offer to book an appointment (only ever from the provided available slots)",
        "answer_from_kb": "answer ONLY from the approved knowledge base articles — never quote figures or policies that are not in them",
        "set_priority": f"treat the call as {p.get('priority', 'high')} priority",
        "create_urgent_task": "treat the matter as urgent and reassure the caller it will be actioned today",
        "use_script": f"follow the '{p.get('script_name', 'relevant')}' script",
    }.get(r["action"], r["action"])


def build_rules_block(rules: list) -> str:
    if not rules:
        return ""
    lines = "\n".join(
        f"{i}. [{r['name']}] IF {_describe_trigger(r)} THEN {_describe_action(r)}"
        for i, r in enumerate(rules, 1))
    return f"BEHAVIOURAL RULES (apply in this priority order during the call):\n{lines}"


async def build_scripts_block(db, practice_id: str, scenario: str) -> str:
    """Always include the greeting script; add up to 2 contextually matched scripts."""
    scripts = await db.scripts.find(
        {"practice_id": practice_id, "status": "active"}, {"_id": 0}).to_list(50)
    if not scripts:
        return ""
    q = tokens(scenario)
    greeting = [s for s in scripts if "general greeting" in s["name"].lower()]
    others = [s for s in scripts if s not in greeting]
    scored = sorted(
        ((len(q & tokens(s["name"] + " " + (s.get("trigger_context") or ""))), s) for s in others),
        key=lambda x: -x[0])
    chosen = greeting + [s for sc, s in scored[:2] if sc > 0]
    if not chosen:
        return ""
    lines = "\n".join(f"- {s['name']}: \"{s['script_text'][:400]}\"" for s in chosen)
    return f"CALL SCRIPTS (use as tone and wording guides, adapt naturally):\n{lines}"


def match_rules_post(rules: list, analysis, req, contact: dict) -> list:
    """Match rules against the completed call for recording + enforcement."""
    category = analysis.category.value if hasattr(analysis.category, "value") else analysis.category
    text = (req.scenario + " " + " ".join(t.text for t in analysis.transcript)).lower()
    caller_type = (contact or {}).get("contact_type") or "unknown"
    matched = []
    for r in rules:
        t = r["trigger_type"]
        v = (r.get("trigger_value") or "").lower()
        hit = False
        if t == "call_category":
            hit = category in [x.strip() for x in v.split(",") if x.strip()]
        elif t == "keyword":
            hit = any(kw.strip() and kw.strip() in text for kw in v.split(","))
        elif t == "caller_type":
            hit = caller_type == v.strip()
        elif t == "after_hours":
            hit = "after hours" in text or "after-hours" in text
        if hit:
            matched.append(r)
    return matched


async def enforce_rules(db, matched: list, record, contact: dict, tasks: list) -> list:
    """Enforce matched rule actions on the record (priority/assignment) and create
    guaranteed escalation tasks. Mutates `record`; returns extra tasks created."""
    extra = []
    for r in matched:
        p = r.get("action_params") or {}
        action = r["action"]

        forced_priority = p.get("priority")
        if action == "set_priority":
            forced_priority = p.get("priority") or "high"
        elif action == "create_urgent_task":
            forced_priority = "urgent"
        current = record.priority.value if hasattr(record.priority, "value") else record.priority
        if forced_priority and PRIORITY_RANK[forced_priority] > PRIORITY_RANK.get(current, 1):
            record.priority = Priority(forced_priority)

        if action not in ("escalate_to_role", "escalate_to_assigned_accountant", "create_urgent_task"):
            continue

        if action == "escalate_to_assigned_accountant":
            assignee = await resolve_assignee(db, record.practice_id, "accountant", contact)
        else:
            role = p.get("role") or ("accountant" if action == "create_urgent_task" else "practice_admin")
            assignee = await resolve_assignee(db, record.practice_id, role, contact)
        if not assignee:
            continue
        if not record.assigned_to:
            record.assigned_to = assignee
        if any(t.assigned_to == assignee for t in list(tasks) + extra):
            continue  # an equivalent task is already going to this person

        task_priority = forced_priority or "high"
        due = (datetime.now(timezone.utc)
               + timedelta(days=DUE_OFFSET_DAYS.get(task_priority, 1))).date().isoformat()
        task = Task(
            title=f"Rule enforced — {r['name']}",
            description=(r.get("condition_description") or None),
            action_type="rule_enforcement",
            contact_id=record.contact_id,
            source_call_id=record.id,
            assigned_to=assignee,
            due_date=due,
            priority=task_priority,
            status="assigned",
            practice_id=record.practice_id,
            created_by=None,
        )
        await db.tasks.insert_one(dict(task.model_dump(mode="json")))
        await create_notification(
            db, user_id=assignee, practice_id=record.practice_id,
            ntype="task_assigned",
            title=f"Rule enforced: {r['name']}",
            body=f"Automatic escalation from a call with {record.caller_name or 'a caller'}.",
            entity_type="task", entity_id=task.id,
        )
        extra.append(task)
    return extra
