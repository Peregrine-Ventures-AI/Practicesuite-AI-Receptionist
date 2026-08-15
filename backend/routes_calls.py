"""Call routes: simulation (auth + rate limited), listing, retrieval.

Visibility rules:
- super_admin: all calls, all practices
- practice_admin / reception_manager: all calls in own practice
- accountant / staff: only calls assigned to them (assigned_to == user id)
"""
import os
import re
import time
from collections import defaultdict, deque
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Depends

from database import db
from models import (SimulateCallRequest, CallRecord, CallUpdate, CallInboxItem,
                    CallListResponse, SimulateCallResponse)
from practice_config import DEFAULT_PRACTICE, PracticeConfig, StaffMember
from call_pipeline import CallSimulationPipeline, PipelineError
from llm_config import current_llm
from auth import get_current_user, require_roles, MANAGER_ROLES, ROLE_SUPER_ADMIN, ROLE_PRACTICE_ADMIN, ROLE_RECEPTION_MANAGER
from audit import log_audit
from contact_matching import find_contact_match
from task_engine import resolve_assignee, create_tasks_from_call, notify_for_call
from ai_booking import prepare_slot_offer, finalize_booking
from knowledge_retriever import KnowledgeRetriever
from rule_engine import (load_active_rules, build_rules_block, build_scripts_block,
                         match_rules_post, enforce_rules)

router = APIRouter(tags=["calls"])

pipeline = CallSimulationPipeline(
    api_key=os.environ['EMERGENT_LLM_KEY'],
    provider=os.environ['LLM_PROVIDER'],
    model=os.environ['LLM_MODEL'],
    practice=DEFAULT_PRACTICE,
)

# Simple in-memory rate limiter: 10 simulations per minute per user
RATE_LIMIT = 10
RATE_WINDOW_SECONDS = 60
_request_times: dict = defaultdict(deque)


def _check_rate_limit(user_id: str):
    now = time.time()
    q = _request_times[user_id]
    while q and now - q[0] > RATE_WINDOW_SECONDS:
        q.popleft()
    if len(q) >= RATE_LIMIT:
        raise HTTPException(status_code=429, detail="Rate limit exceeded: max 10 simulations per minute")
    q.append(now)


def _call_visibility(user: dict) -> dict:
    if user["role"] == ROLE_SUPER_ADMIN:
        return {}
    if user["role"] in (ROLE_PRACTICE_ADMIN, ROLE_RECEPTION_MANAGER):
        return {"practice_id": user.get("practice_id")}
    return {"practice_id": user.get("practice_id"), "assigned_to": user["id"]}


async def load_practice_config(practice_doc: dict) -> PracticeConfig:
    """Build the LLM PracticeConfig from the DB practice document (static fallback)."""
    if not practice_doc:
        return DEFAULT_PRACTICE
    settings = practice_doc.get("settings") or {}
    users = await db.users.find(
        {"practice_id": practice_doc["id"], "role": {"$ne": "super_admin"}}, {"_id": 0}).to_list(50)
    staff = [StaffMember(name=u["name"].split(" ")[0], role=u.get("title") or u["role"].replace("_", " "))
             for u in users] or DEFAULT_PRACTICE.staff
    return PracticeConfig(
        name=practice_doc.get("name") or DEFAULT_PRACTICE.name,
        location=practice_doc.get("address") or DEFAULT_PRACTICE.location,
        hours=practice_doc.get("opening_hours") or DEFAULT_PRACTICE.hours,
        services=settings.get("services") or DEFAULT_PRACTICE.services,
        staff=staff,
        terminology_note=DEFAULT_PRACTICE.terminology_note,
        greeting=settings.get("greeting") or "",
        ai_name=settings.get("ai_name") or "",
    )


@router.post("/simulate/call", response_model=SimulateCallResponse)
async def simulate_call(req: SimulateCallRequest, user: dict = Depends(require_roles(*MANAGER_ROLES))):
    _check_rate_limit(user["id"])

    practice_id = user.get("practice_id")
    if not practice_id:
        first = await db.practices.find_one({}, {"_id": 0, "id": 1})
        practice_id = first["id"] if first else None
    practice_doc = await db.practices.find_one({"id": practice_id}, {"_id": 0}) if practice_id else None
    practice_cfg = await load_practice_config(practice_doc)

    contact = None
    if req.caller_phone or req.caller_name:
        contact, _, _ = await find_contact_match(practice_id, phone=req.caller_phone, name=req.caller_name)

    # Inject REAL availability so any booking in the transcript matches the calendar
    appt_type, offered, slot_block = await prepare_slot_offer(db, practice_doc, req.scenario)

    # Ground the AI: approved knowledge, active scripts, behavioural rules
    kb_articles = await KnowledgeRetriever(db).retrieve(practice_id, req.scenario) if practice_id else []
    kb_block = KnowledgeRetriever.build_prompt_block(kb_articles)
    scripts_block = await build_scripts_block(db, practice_id, req.scenario) if practice_id else ""
    rules = await load_active_rules(db, practice_id) if practice_id else []
    rules_block = build_rules_block(rules)
    extra_context = "\n\n".join(b for b in (slot_block, kb_block, scripts_block, rules_block) if b)

    try:
        llm = await current_llm(db, practice_id)
        analysis = await pipeline.simulate(req, practice_cfg, extra_context=extra_context or None, llm=llm)
    except PipelineError as e:
        raise HTTPException(status_code=502, detail=str(e))

    outcome = analysis.outcome.value if hasattr(analysis.outcome, "value") else analysis.outcome
    assigned_to = None
    if outcome in ("escalated", "callback_requested", "message_taken"):
        assigned_to = await resolve_assignee(db, practice_id, "accountant", contact)

    record = CallRecord(
        **analysis.model_dump(exclude={"booked_slot_id", "kb_sources_used"}),
        scenario=req.scenario,
        caller_name=req.caller_name,
        caller_phone=req.caller_phone,
        direction=req.direction,
        practice_id=practice_id,
        contact_id=contact["id"] if contact else None,
        assigned_to=assigned_to,
        model_used=f"{llm[0]}/{llm[1]}",
    )
    # Record which approved KB articles were retrieved / actually used by the AI
    used = set(analysis.kb_sources_used or [])
    record.kb_sources = [{"id": a["id"], "title": a["title"], "used": f"KB{i}" in used}
                         for i, a in enumerate(kb_articles, 1)]
    matched_rules = match_rules_post(rules, analysis, req, contact)
    record.rules_applied = [{"id": r["id"], "name": r["name"], "action": r["action"]}
                            for r in matched_rules]

    # Book the LLM-chosen slot (creates lead contact for unknown callers)
    appointment = await finalize_booking(db, analysis, record, req, practice_doc, appt_type, offered)
    tasks = await create_tasks_from_call(db, record, contact, practice_doc)
    # Rule ENFORCEMENT: forced priority/assignment + guaranteed escalation tasks,
    # applied regardless of what the LLM produced
    tasks += await enforce_rules(db, matched_rules, record, contact, tasks)
    await db.calls.insert_one(dict(record.model_dump(mode="json")))
    await notify_for_call(db, record)
    await log_audit(user, "call_simulated", "call", entity_id=record.id, metadata={"scenario": req.scenario})
    if appointment:
        await log_audit(user, "appointment_created", "appointment", entity_id=appointment.id,
                        metadata={"created_by": "ai", "source_call_id": record.id, "start": appointment.start})
    return SimulateCallResponse(call=record, tasks=tasks, appointment=appointment)


OPEN_TASK_STATUSES = ["new", "assigned", "in_progress", "waiting_on_client", "waiting_on_staff"]


async def _confidence_threshold(user: dict) -> float:
    query = {"id": user["practice_id"]} if user.get("practice_id") else {}
    p = await db.practices.find_one(query, {"_id": 0, "settings.ai.confidence_threshold": 1})
    return (((p or {}).get("settings") or {}).get("ai") or {}).get("confidence_threshold", 0.6)


@router.get("/calls", response_model=CallListResponse)
async def list_calls(
    user: dict = Depends(get_current_user),
    contact_id: Optional[str] = None,
    category: Optional[str] = None,
    outcome: Optional[str] = None,
    direction: Optional[str] = None,
    priority: Optional[str] = None,
    sentiment: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    requires_action: bool = False,
    search: Optional[str] = None,
    page: int = 1,
    limit: int = 25,
):
    query = _call_visibility(user)
    for field, value in [("contact_id", contact_id), ("category", category), ("outcome", outcome),
                         ("direction", direction), ("priority", priority), ("sentiment", sentiment)]:
        if value:
            query[field] = value
    if date_from or date_to:
        rng = {}
        if date_from:
            rng["$gte"] = date_from
        if date_to:
            rng["$lte"] = date_to + "T23:59:59.999999+00:00"
        query["created_at"] = rng
    if search:
        rx = {"$regex": re.escape(search.strip()), "$options": "i"}
        query["$or"] = [{"caller_name": rx}, {"caller_phone": rx}]
    if requires_action:
        open_call_ids = await db.tasks.distinct(
            "source_call_id", {"status": {"$in": OPEN_TASK_STATUSES}, "source_call_id": {"$ne": None}})
        query["id"] = {"$in": open_call_ids}

    total = await db.calls.count_documents(query)
    page = max(1, page)
    limit = min(max(1, limit), 200)
    pages = max(1, -(-total // limit))
    docs = (await db.calls.find(query, {"_id": 0})
            .sort("created_at", -1).skip((page - 1) * limit).limit(limit).to_list(limit))

    # Enrichment: contact names/types, assignee names, open task counts
    call_ids = [d["id"] for d in docs]
    contact_ids = list({d["contact_id"] for d in docs if d.get("contact_id")})
    user_ids = list({d["assigned_to"] for d in docs if d.get("assigned_to")})
    contacts = {c["id"]: c async for c in db.contacts.find({"id": {"$in": contact_ids}}, {"_id": 0})}
    users = {u["id"]: u async for u in db.users.find({"id": {"$in": user_ids}}, {"_id": 0, "password_hash": 0})}
    task_counts = {}
    async for row in db.tasks.aggregate([
        {"$match": {"source_call_id": {"$in": call_ids}, "status": {"$in": OPEN_TASK_STATUSES}}},
        {"$group": {"_id": "$source_call_id", "count": {"$sum": 1}}},
    ]):
        task_counts[row["_id"]] = row["count"]

    items = []
    threshold = await _confidence_threshold(user)
    for d in docs:
        d.pop("low_confidence_review", None)  # computed field — never trust stored copies
        contact = contacts.get(d.get("contact_id"))
        assignee = users.get(d.get("assigned_to"))
        contact_name = None
        if contact:
            contact_name = f"{contact.get('first_name') or ''} {contact.get('last_name') or ''}".strip() or contact.get("business_name")
        items.append(CallInboxItem(
            **d,
            open_tasks_count=task_counts.get(d["id"], 0),
            contact_name=contact_name,
            contact_type=contact.get("contact_type") if contact else None,
            assigned_to_name=assignee.get("name") if assignee else None,
            low_confidence_review=(d.get("confidence_score") or 0) < threshold,
        ))
    return CallListResponse(items=items, total=total, page=page, pages=pages)


@router.get("/calls/{call_id}", response_model=CallRecord)
async def get_call(call_id: str, user: dict = Depends(get_current_user)):
    doc = await db.calls.find_one({"id": call_id, **_call_visibility(user)}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Call not found")
    record = CallRecord.model_validate(doc)
    record.low_confidence_review = (record.confidence_score or 0) < await _confidence_threshold(user)
    return record


@router.patch("/calls/{call_id}", response_model=CallRecord)
async def update_call(call_id: str, req: CallUpdate, user: dict = Depends(get_current_user)):
    existing = await db.calls.find_one({"id": call_id, **_call_visibility(user)}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Call not found")
    updates = req.model_dump(exclude_unset=True)
    if not updates:
        return CallRecord.model_validate(existing)
    if "contact_id" in updates and updates["contact_id"] != existing.get("contact_id"):
        await log_audit(user, "call_linked_contact", "call", entity_id=call_id,
                        metadata={"contact_id": updates["contact_id"]})
    await db.calls.update_one({"id": call_id}, {"$set": updates})
    await log_audit(user, "call_updated", "call", entity_id=call_id, metadata={"fields": list(updates.keys())})
    return CallRecord.model_validate({**existing, **updates})


@router.get("/calls/{call_id}/audit")
async def call_audit_history(call_id: str, user: dict = Depends(get_current_user)):
    doc = await db.calls.find_one({"id": call_id, **_call_visibility(user)}, {"_id": 0, "id": 1})
    if not doc:
        raise HTTPException(status_code=404, detail="Call not found")
    task_ids = await db.tasks.distinct("id", {"source_call_id": call_id})
    logs = (await db.audit_logs.find(
        {"$or": [
            {"entity_type": "call", "entity_id": call_id},
            {"entity_type": "task", "entity_id": {"$in": task_ids}},
        ]}, {"_id": 0}).sort("timestamp", -1).to_list(200))
    return logs
