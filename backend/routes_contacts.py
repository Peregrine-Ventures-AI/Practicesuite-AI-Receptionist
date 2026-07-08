"""Contacts module: CRUD, search/filter/pagination, and the matching endpoint."""
import re
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Depends

from database import db
from models import Contact, ContactCreate, ContactUpdate, ContactListResponse, ContactMatchResponse
from auth import get_current_user, require_roles, practice_scope, MANAGER_ROLES, ROLE_SUPER_ADMIN
from audit import log_audit
from contact_matching import prepare_contact_derived_fields, find_contact_match

router = APIRouter(prefix="/contacts", tags=["contacts"])


async def _resolve_practice_id(user: dict) -> str:
    if user.get("practice_id"):
        return user["practice_id"]
    doc = await db.practices.find_one({}, {"_id": 0, "id": 1})  # super_admin convenience
    if not doc:
        raise HTTPException(status_code=400, detail="No practice exists")
    return doc["id"]


@router.get("", response_model=ContactListResponse)
async def list_contacts(
    user: dict = Depends(get_current_user),
    search: Optional[str] = None,
    contact_type: Optional[str] = None,
    client_status: Optional[str] = None,
    page: int = 1,
    limit: int = 25,
):
    query = practice_scope(user)
    if contact_type:
        query["contact_type"] = contact_type
    if client_status:
        query["client_status"] = client_status
    if search:
        rx = {"$regex": re.escape(search.strip()), "$options": "i"}
        query["$or"] = [
            {"first_name": rx}, {"last_name": rx}, {"full_name_lower": rx},
            {"business_name": rx}, {"email": rx}, {"phone": rx}, {"mobile": rx},
        ]
    total = await db.contacts.count_documents(query)
    page = max(1, page)
    limit = min(max(1, limit), 100)
    pages = max(1, -(-total // limit))
    docs = (await db.contacts.find(query, {"_id": 0})
            .sort([("last_name", 1), ("business_name", 1)])
            .skip((page - 1) * limit).limit(limit).to_list(limit))
    return ContactListResponse(items=[Contact(**d) for d in docs], total=total, page=page, pages=pages)


@router.get("/match", response_model=ContactMatchResponse)
async def match_contact(
    user: dict = Depends(get_current_user),
    phone: Optional[str] = None,
    name: Optional[str] = None,
    email: Optional[str] = None,
):
    if not any([phone, name, email]):
        raise HTTPException(status_code=422, detail="Provide at least one of phone, name, email")
    practice_id = None if user["role"] == ROLE_SUPER_ADMIN else user.get("practice_id")
    doc, match_type, matched_on = await find_contact_match(practice_id, phone=phone, name=name, email=email)
    return ContactMatchResponse(
        matched=doc is not None,
        match_type=match_type,
        matched_on=matched_on,
        contact=Contact(**doc) if doc else None,
    )


@router.get("/{contact_id}", response_model=Contact)
async def get_contact(contact_id: str, user: dict = Depends(get_current_user)):
    doc = await db.contacts.find_one({"id": contact_id, **practice_scope(user)}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Contact not found")
    doc["cancellation_count"] = await db.appointments.count_documents(
        {"contact_id": contact_id, "status": "cancelled"})
    return Contact(**doc)


@router.post("", response_model=Contact, status_code=201)
async def create_contact(req: ContactCreate, user: dict = Depends(require_roles(*MANAGER_ROLES))):
    practice_id = await _resolve_practice_id(user)
    contact = Contact(**req.model_dump(), practice_id=practice_id)
    doc = prepare_contact_derived_fields(contact.model_dump(mode="json"))
    await db.contacts.insert_one(dict(doc))
    await log_audit(user, "contact_created", "contact", entity_id=contact.id,
                    metadata={"name": f"{req.first_name or ''} {req.last_name or ''}".strip() or req.business_name})
    return contact


@router.put("/{contact_id}", response_model=Contact)
async def update_contact(contact_id: str, req: ContactUpdate, user: dict = Depends(require_roles(*MANAGER_ROLES))):
    existing = await db.contacts.find_one({"id": contact_id, **practice_scope(user)}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Contact not found")
    updates = req.model_dump(exclude_unset=True)
    merged = {**existing, **updates, "updated_at": datetime.now(timezone.utc).isoformat()}
    merged = prepare_contact_derived_fields(merged)
    await db.contacts.update_one({"id": contact_id}, {"$set": merged})
    await log_audit(user, "contact_updated", "contact", entity_id=contact_id,
                    metadata={"fields": list(updates.keys())})
    return Contact(**merged)


@router.delete("/{contact_id}")
async def delete_contact(contact_id: str, user: dict = Depends(require_roles(*MANAGER_ROLES))):
    result = await db.contacts.delete_one({"id": contact_id, **practice_scope(user)})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Contact not found")
    await db.contacts.update_many({"spouse_partner_id": contact_id}, {"$set": {"spouse_partner_id": None}})
    await log_audit(user, "contact_deleted", "contact", entity_id=contact_id)
    return {"ok": True}
