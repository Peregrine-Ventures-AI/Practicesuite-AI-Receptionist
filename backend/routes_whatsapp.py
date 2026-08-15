"""WhatsApp module routes — fully structured but SIMULATED (no Business API).

Conversations, staff replies, AI-suggested replies (KB-grounded, manual send),
templates with approval status, compliance settings, simulate-inbound.
"""
from datetime import datetime, timezone
from typing import Optional, List

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel

from database import db
from models import (WAConversation, WAConversationListItem, WAMessage, WATemplate, Task)
from auth import get_current_user, require_roles, practice_scope, MANAGER_ROLES, ADMIN_ROLES
from audit import log_audit
from contact_matching import normalize_phone
from task_engine import resolve_assignee, create_notification
from whatsapp_ai import suggest_reply, generate_inbound
from llm_config import current_llm

router = APIRouter(prefix="/whatsapp", tags=["whatsapp"])

DEFAULT_SETTINGS = {
    "require_template_approval": True,
    "note": "All WhatsApp messaging is SIMULATED — not connected to the WhatsApp Business API.",
}


async def _resolve_practice_id(user: dict) -> str:
    if user.get("practice_id"):
        return user["practice_id"]
    doc = await db.practices.find_one({}, {"_id": 0, "id": 1})
    if not doc:
        raise HTTPException(status_code=400, detail="No practice exists")
    return doc["id"]


async def _get_convo(convo_id: str, user: dict) -> dict:
    doc = await db.wa_conversations.find_one({"id": convo_id, **practice_scope(user)}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return doc


async def _effective_opt_in(convo: dict) -> bool:
    if convo.get("contact_id"):
        contact = await db.contacts.find_one({"id": convo["contact_id"]}, {"_id": 0, "whatsapp_opt_in": 1})
        if contact is not None:
            return contact.get("whatsapp_opt_in", True)
    return convo.get("consent_opt_in", True)


async def _enrich(docs: list) -> list:
    contact_ids = [d["contact_id"] for d in docs if d.get("contact_id")]
    contacts = {c["id"]: c async for c in db.contacts.find({"id": {"$in": contact_ids}}, {"_id": 0})}
    users = {u["id"]: u["name"] async for u in db.users.find({}, {"_id": 0, "id": 1, "name": 1})}
    out = []
    for d in docs:
        c = contacts.get(d.get("contact_id"))
        name = None
        opt_in = d.get("consent_opt_in", True)
        if c:
            name = (f"{c.get('first_name') or ''} {c.get('last_name') or ''}".strip()
                    or c.get("business_name"))
            opt_in = c.get("whatsapp_opt_in", True)
        out.append(WAConversationListItem(**d, contact_name=name,
                                          assigned_to_name=users.get(d.get("assigned_to")),
                                          opt_in=opt_in))
    return out


# ---------------- Conversations ----------------

@router.get("/conversations", response_model=List[WAConversationListItem])
async def list_conversations(user: dict = Depends(get_current_user),
                             status: Optional[str] = None, search: Optional[str] = None):
    query = practice_scope(user)
    if status:
        query["status"] = status
    docs = await db.wa_conversations.find(query, {"_id": 0}).sort("last_message_at", -1).to_list(200)
    items = await _enrich(docs)
    if search:
        s = search.lower()
        items = [i for i in items if s in (i.contact_name or "").lower() or s in i.phone]
    return items


@router.get("/conversations/{convo_id}", response_model=WAConversationListItem)
async def get_conversation(convo_id: str, user: dict = Depends(get_current_user)):
    return (await _enrich([await _get_convo(convo_id, user)]))[0]


class MessageIn(BaseModel):
    text: str
    template_id: Optional[str] = None


@router.post("/conversations/{convo_id}/messages", response_model=WAConversationListItem)
async def send_message(convo_id: str, body: MessageIn, user: dict = Depends(get_current_user)):
    convo = await _get_convo(convo_id, user)
    if not body.text.strip():
        raise HTTPException(status_code=422, detail="Message text is required")
    if not await _effective_opt_in(convo):
        raise HTTPException(status_code=409,
                            detail="This contact has opted out of WhatsApp messages — outbound messaging is blocked.")
    if body.template_id:
        practice = await db.practices.find_one({"id": convo["practice_id"]}, {"_id": 0})
        settings = (practice.get("settings") or {}).get("whatsapp") or DEFAULT_SETTINGS
        template = await db.wa_templates.find_one({"id": body.template_id}, {"_id": 0})
        if settings.get("require_template_approval", True) and (not template or template["approval_status"] != "approved"):
            raise HTTPException(status_code=409,
                                detail="Template is not approved — approval is required by the compliance settings.")
    now = datetime.now(timezone.utc).isoformat()
    msg = WAMessage(direction="outbound", sender=user["name"], text=body.text.strip(),
                    timestamp=now, status="simulated")
    await db.wa_conversations.update_one(
        {"id": convo_id},
        {"$push": {"messages": dict(msg.model_dump())},
         "$set": {"last_message_at": now,
                  "status": "open" if convo["status"] in ("pending_staff", "pending_ai") else convo["status"]}})
    await log_audit(user, "wa_message_sent", "wa_conversation", entity_id=convo_id,
                    metadata={"template_id": body.template_id})
    return (await _enrich([await db.wa_conversations.find_one({"id": convo_id}, {"_id": 0})]))[0]


@router.post("/conversations/{convo_id}/suggest")
async def ai_suggest(convo_id: str, user: dict = Depends(get_current_user)):
    """KB-grounded draft reply. Never sent automatically — staff must click send."""
    convo = await _get_convo(convo_id, user)
    if not await _effective_opt_in(convo):
        raise HTTPException(status_code=409, detail="Contact has opted out — no reply should be sent.")
    practice = await db.practices.find_one({"id": convo["practice_id"]}, {"_id": 0})
    contact = await db.contacts.find_one({"id": convo["contact_id"]}, {"_id": 0}) if convo.get("contact_id") else None
    try:
        suggestion = await suggest_reply(db, practice, convo, contact)
    except Exception as e:  # noqa: BLE001 — surface a clean error to the UI
        raise HTTPException(status_code=502, detail=f"AI suggestion failed: {e}")
    await log_audit(user, "wa_ai_suggested", "wa_conversation", entity_id=convo_id)
    return {"suggestion": suggestion}


class ConvoUpdate(BaseModel):
    status: Optional[str] = None
    assigned_to: Optional[str] = None
    tags: Optional[List[str]] = None


@router.patch("/conversations/{convo_id}", response_model=WAConversationListItem)
async def update_conversation(convo_id: str, body: ConvoUpdate, user: dict = Depends(get_current_user)):
    await _get_convo(convo_id, user)
    updates = body.model_dump(exclude_unset=True)
    if updates.get("status") not in (None, "open", "pending_ai", "pending_staff", "resolved"):
        raise HTTPException(status_code=422, detail="Invalid status")
    if updates:
        await db.wa_conversations.update_one({"id": convo_id}, {"$set": updates})
        await log_audit(user, "wa_conversation_updated", "wa_conversation", entity_id=convo_id,
                        metadata={"fields": list(updates.keys())})
    return (await _enrich([await db.wa_conversations.find_one({"id": convo_id}, {"_id": 0})]))[0]


class EscalateIn(BaseModel):
    title: Optional[str] = None


@router.post("/conversations/{convo_id}/escalate")
async def escalate_to_task(convo_id: str, body: EscalateIn, user: dict = Depends(get_current_user)):
    convo = await _get_convo(convo_id, user)
    contact = await db.contacts.find_one({"id": convo["contact_id"]}, {"_id": 0}) if convo.get("contact_id") else None
    name = ((f"{contact.get('first_name', '')} {contact.get('last_name', '')}".strip() if contact else None)
            or convo["phone"])
    last_inbound = next((m for m in reversed(convo.get("messages") or []) if m["direction"] == "inbound"), None)
    assignee = convo.get("assigned_to") or await resolve_assignee(
        db, convo["practice_id"], "reception_manager", contact)
    task = Task(
        title=body.title or f"WhatsApp follow-up: {name}",
        description=(last_inbound or {}).get("text"),
        action_type="callback", escalation_type="admin_follow_up",
        contact_id=convo.get("contact_id"), assigned_to=assignee,
        due_date=datetime.now(timezone.utc).date().isoformat(),
        priority="normal", status="assigned" if assignee else "new",
        practice_id=convo["practice_id"], created_by=user["id"])
    await db.tasks.insert_one(dict(task.model_dump(mode="json")))
    await db.wa_conversations.update_one({"id": convo_id}, {"$push": {"linked_task_ids": task.id}})
    if assignee:
        await create_notification(db, user_id=assignee, practice_id=convo["practice_id"],
                                  ntype="task_assigned", title=f"WhatsApp escalation: {name}",
                                  body=(last_inbound or {}).get("text", "")[:180],
                                  entity_type="task", entity_id=task.id)
    await log_audit(user, "wa_escalated_to_task", "wa_conversation", entity_id=convo_id,
                    metadata={"task_id": task.id})
    return {"task": task,
            "conversation": (await _enrich([await db.wa_conversations.find_one({"id": convo_id}, {"_id": 0})]))[0]}


class SimulateIn(BaseModel):
    contact_id: Optional[str] = None
    phone: Optional[str] = None
    topic: str


@router.post("/simulate", response_model=WAConversationListItem)
async def simulate_inbound(body: SimulateIn, user: dict = Depends(require_roles(*MANAGER_ROLES))):
    pid = await _resolve_practice_id(user)
    contact, phone = None, body.phone
    if body.contact_id:
        contact = await db.contacts.find_one({"id": body.contact_id, "practice_id": pid}, {"_id": 0})
        if not contact:
            raise HTTPException(status_code=404, detail="Contact not found")
        phone = contact.get("mobile") or contact.get("phone") or phone
    if not phone:
        raise HTTPException(status_code=422, detail="A contact with a phone number, or a phone number, is required")

    convo = await db.wa_conversations.find_one(
        {"practice_id": pid, **({"contact_id": contact["id"]} if contact else {"phone": phone})}, {"_id": 0})
    now = datetime.now(timezone.utc).isoformat()
    name = (f"{contact.get('first_name', '')} {contact.get('last_name', '')}".strip() if contact else None)
    text = await generate_inbound(body.topic, name, llm=await current_llm(db, pid))
    msg = WAMessage(direction="inbound", sender="client", text=text, timestamp=now, status="simulated")

    if convo:
        await db.wa_conversations.update_one(
            {"id": convo["id"]},
            {"$push": {"messages": dict(msg.model_dump())},
             "$set": {"last_message_at": now, "status": "pending_staff"}})
        convo_id = convo["id"]
    else:
        new_convo = WAConversation(practice_id=pid, contact_id=contact["id"] if contact else None,
                                   phone=phone, status="pending_staff",
                                   messages=[msg], last_message_at=now)
        await db.wa_conversations.insert_one(dict(new_convo.model_dump(mode="json")))
        convo_id = new_convo.id

    managers = await db.users.find(
        {"practice_id": pid, "role": {"$in": ["practice_admin", "reception_manager"]}}, {"_id": 0}).to_list(20)
    for m in managers:
        await create_notification(db, user_id=m["id"], practice_id=pid, ntype="whatsapp_message",
                                  title=f"New WhatsApp message from {name or phone}",
                                  body=text[:180], entity_type="wa_conversation", entity_id=convo_id)
    await log_audit(user, "wa_inbound_simulated", "wa_conversation", entity_id=convo_id,
                    metadata={"topic": body.topic})
    return (await _enrich([await db.wa_conversations.find_one({"id": convo_id}, {"_id": 0})]))[0]


# ---------------- Templates ----------------

class TemplateIn(BaseModel):
    name: str
    body: str
    approval_status: Optional[str] = None


@router.get("/templates", response_model=List[WATemplate])
async def list_templates(user: dict = Depends(get_current_user)):
    docs = await db.wa_templates.find(practice_scope(user), {"_id": 0}).sort("name", 1).to_list(100)
    return [WATemplate(**d) for d in docs]


@router.post("/templates", response_model=WATemplate, status_code=201)
async def create_template(body: TemplateIn, user: dict = Depends(require_roles(*MANAGER_ROLES))):
    pid = await _resolve_practice_id(user)
    approval = body.approval_status if (body.approval_status and user["role"] in ADMIN_ROLES) else "draft"
    template = WATemplate(practice_id=pid, name=body.name.strip(), body=body.body, approval_status=approval)
    await db.wa_templates.insert_one(dict(template.model_dump(mode="json")))
    await log_audit(user, "wa_template_created", "wa_template", entity_id=template.id,
                    metadata={"name": template.name})
    return template


@router.put("/templates/{template_id}", response_model=WATemplate)
async def update_template(template_id: str, body: TemplateIn,
                          user: dict = Depends(require_roles(*MANAGER_ROLES))):
    existing = await db.wa_templates.find_one({"id": template_id, **practice_scope(user)}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Template not found")
    updates = {"name": body.name.strip(), "body": body.body,
               "updated_at": datetime.now(timezone.utc).isoformat()}
    if body.approval_status is not None and body.approval_status != existing["approval_status"]:
        if user["role"] not in ADMIN_ROLES:
            raise HTTPException(status_code=403, detail="Only practice admins can change template approval status")
        updates["approval_status"] = body.approval_status
    await db.wa_templates.update_one({"id": template_id}, {"$set": updates})
    await log_audit(user, "wa_template_updated", "wa_template", entity_id=template_id,
                    metadata={"fields": list(updates.keys())})
    return WATemplate(**{**existing, **updates})


@router.delete("/templates/{template_id}")
async def delete_template(template_id: str, user: dict = Depends(require_roles(*MANAGER_ROLES))):
    result = await db.wa_templates.delete_one({"id": template_id, **practice_scope(user)})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Template not found")
    await log_audit(user, "wa_template_deleted", "wa_template", entity_id=template_id)
    return {"ok": True}


# ---------------- Compliance settings ----------------

@router.get("/settings")
async def get_settings(user: dict = Depends(get_current_user)):
    pid = await _resolve_practice_id(user)
    practice = await db.practices.find_one({"id": pid}, {"_id": 0})
    return (practice.get("settings") or {}).get("whatsapp") or DEFAULT_SETTINGS


@router.put("/settings")
async def update_settings(body: dict, user: dict = Depends(require_roles(*ADMIN_ROLES))):
    pid = await _resolve_practice_id(user)
    settings = {
        "require_template_approval": bool(body.get("require_template_approval", True)),
        "note": str(body.get("note") or DEFAULT_SETTINGS["note"])[:500],
    }
    await db.practices.update_one({"id": pid}, {"$set": {"settings.whatsapp": settings}})
    await log_audit(user, "wa_settings_updated", "practice", entity_id=pid, metadata=settings)
    return settings
