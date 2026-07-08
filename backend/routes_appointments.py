"""Appointments: types config, staff availability, slots engine, CRUD + lifecycle."""
import uuid
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Depends

from database import db
from models import (AppointmentType, AppointmentTypeCreate, AppointmentTypeUpdate,
                    StaffAvailability, AvailabilityBlock, AvailabilityBlockCreate,
                    Appointment, AppointmentCreate, AppointmentUpdate, AppointmentListItem,
                    AppointmentListResponse, RescheduleRequest, SlotResponse)
from auth import (get_current_user, require_roles, ADMIN_ROLES, MANAGER_ROLES,
                  ROLE_SUPER_ADMIN, ROLE_PRACTICE_ADMIN, ROLE_RECEPTION_MANAGER, ROLE_ACCOUNTANT)
from audit import log_audit
from availability import get_available_slots, _overlaps, BLOCKING_STATUSES

router = APIRouter(tags=["appointments"])

AVAILABILITY_MANAGERS = [*ADMIN_ROLES, ROLE_RECEPTION_MANAGER]


async def _practice_for(user: dict) -> dict:
    pid = user.get("practice_id")
    doc = await db.practices.find_one({"id": pid} if pid else {}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=400, detail="No practice found")
    return doc


def _appt_visibility(user: dict) -> dict:
    if user["role"] == ROLE_SUPER_ADMIN:
        return {}
    if user["role"] in (ROLE_PRACTICE_ADMIN, ROLE_RECEPTION_MANAGER):
        return {"practice_id": user.get("practice_id")}
    return {"practice_id": user.get("practice_id"), "staff_id": user["id"]}


# ---------------- Appointment types ----------------

@router.get("/appointment-types", response_model=List[AppointmentType])
async def list_appointment_types(user: dict = Depends(get_current_user), active_only: bool = False):
    practice = await _practice_for(user)
    query = {"practice_id": practice["id"]}
    if active_only:
        query["active"] = True
    docs = await db.appointment_types.find(query, {"_id": 0}).sort("name", 1).to_list(100)
    return [AppointmentType(**d) for d in docs]


@router.post("/appointment-types", response_model=AppointmentType, status_code=201)
async def create_appointment_type(req: AppointmentTypeCreate, user: dict = Depends(require_roles(*ADMIN_ROLES))):
    practice = await _practice_for(user)
    at = AppointmentType(**req.model_dump(), practice_id=practice["id"])
    await db.appointment_types.insert_one(dict(at.model_dump(mode="json")))
    await log_audit(user, "appointment_type_created", "appointment_type", entity_id=at.id, metadata={"name": at.name})
    return at


@router.put("/appointment-types/{type_id}", response_model=AppointmentType)
async def update_appointment_type(type_id: str, req: AppointmentTypeUpdate,
                                  user: dict = Depends(require_roles(*ADMIN_ROLES))):
    practice = await _practice_for(user)
    existing = await db.appointment_types.find_one({"id": type_id, "practice_id": practice["id"]}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Appointment type not found")
    updates = {k: v for k, v in req.model_dump(exclude_unset=True).items() if v is not None}
    await db.appointment_types.update_one({"id": type_id}, {"$set": updates})
    await log_audit(user, "appointment_type_updated", "appointment_type", entity_id=type_id,
                    metadata={"fields": list(updates.keys())})
    return AppointmentType(**{**existing, **updates})


@router.delete("/appointment-types/{type_id}")
async def delete_appointment_type(type_id: str, user: dict = Depends(require_roles(*ADMIN_ROLES))):
    practice = await _practice_for(user)
    in_use = await db.appointments.count_documents({"appointment_type_id": type_id})
    if in_use:
        await db.appointment_types.update_one(
            {"id": type_id, "practice_id": practice["id"]}, {"$set": {"active": False}})
        await log_audit(user, "appointment_type_deactivated", "appointment_type", entity_id=type_id)
        return {"ok": True, "deactivated": True, "detail": "Type is in use; deactivated instead of deleted"}
    result = await db.appointment_types.delete_one({"id": type_id, "practice_id": practice["id"]})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Appointment type not found")
    await log_audit(user, "appointment_type_deleted", "appointment_type", entity_id=type_id)
    return {"ok": True, "deactivated": False}


# ---------------- Staff availability ----------------

@router.get("/availability", response_model=List[StaffAvailability])
async def list_availability(user: dict = Depends(get_current_user)):
    practice = await _practice_for(user)
    docs = await db.staff_availability.find({"practice_id": practice["id"]}, {"_id": 0}).to_list(100)
    return [StaffAvailability(**d) for d in docs]


@router.put("/availability/{staff_id}", response_model=StaffAvailability)
async def upsert_availability(staff_id: str, body: dict, user: dict = Depends(require_roles(*AVAILABILITY_MANAGERS))):
    practice = await _practice_for(user)
    weekly = body.get("weekly") or {}
    existing = await db.staff_availability.find_one({"practice_id": practice["id"], "staff_id": staff_id}, {"_id": 0})
    if existing:
        await db.staff_availability.update_one({"id": existing["id"]}, {"$set": {"weekly": weekly}})
        doc = {**existing, "weekly": weekly}
    else:
        doc = StaffAvailability(practice_id=practice["id"], staff_id=staff_id, weekly=weekly).model_dump()
        await db.staff_availability.insert_one(dict(doc))
    await log_audit(user, "availability_updated", "availability", entity_id=staff_id)
    return StaffAvailability(**doc)


@router.get("/availability/blocks", response_model=List[AvailabilityBlock])
async def list_blocks(user: dict = Depends(get_current_user), staff_id: Optional[str] = None,
                      date_from: Optional[str] = None, date_to: Optional[str] = None):
    practice = await _practice_for(user)
    query = {"practice_id": practice["id"]}
    if staff_id:
        query["staff_id"] = staff_id
    if date_from or date_to:
        rng = {}
        if date_from:
            rng["$gte"] = date_from
        if date_to:
            rng["$lte"] = date_to
        query["date"] = rng
    docs = await db.availability_blocks.find(query, {"_id": 0}).sort("date", 1).to_list(300)
    return [AvailabilityBlock(**d) for d in docs]


@router.post("/availability/blocks", response_model=AvailabilityBlock, status_code=201)
async def create_block(req: AvailabilityBlockCreate, user: dict = Depends(require_roles(*AVAILABILITY_MANAGERS))):
    practice = await _practice_for(user)
    block = AvailabilityBlock(**req.model_dump(), practice_id=practice["id"])
    await db.availability_blocks.insert_one(dict(block.model_dump()))
    await log_audit(user, "availability_block_created", "availability_block", entity_id=block.id,
                    metadata={"staff_id": req.staff_id, "date": req.date})
    return block


@router.delete("/availability/blocks/{block_id}")
async def delete_block(block_id: str, user: dict = Depends(require_roles(*AVAILABILITY_MANAGERS))):
    practice = await _practice_for(user)
    result = await db.availability_blocks.delete_one({"id": block_id, "practice_id": practice["id"]})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Block not found")
    await log_audit(user, "availability_block_deleted", "availability_block", entity_id=block_id)
    return {"ok": True}


# ---------------- Slots ----------------

@router.get("/appointments/slots", response_model=SlotResponse)
async def appointment_slots(appointment_type_id: str, date: str,
                            staff_id: Optional[str] = None, user: dict = Depends(get_current_user),
                            exclude_appointment_id: Optional[str] = None):
    practice = await _practice_for(user)
    appt_type = await db.appointment_types.find_one(
        {"id": appointment_type_id, "practice_id": practice["id"]}, {"_id": 0})
    if not appt_type:
        raise HTTPException(status_code=404, detail="Appointment type not found")
    slots = await get_available_slots(db, practice, appt_type, date, staff_id=staff_id,
                                      exclude_appointment_id=exclude_appointment_id)
    return SlotResponse(date=date, timezone=practice.get("timezone") or "Australia/Sydney", slots=slots)


# ---------------- Appointments CRUD + lifecycle ----------------

async def _enrich(docs: list) -> List[AppointmentListItem]:
    contact_ids = list({d["contact_id"] for d in docs if d.get("contact_id")})
    staff_ids = list({d["staff_id"] for d in docs if d.get("staff_id")})
    type_ids = list({d["appointment_type_id"] for d in docs})
    creator_ids = list({d["created_by"] for d in docs if d.get("created_by") and d["created_by"] != "ai"})
    contacts = {c["id"]: c async for c in db.contacts.find({"id": {"$in": contact_ids}}, {"_id": 0})}
    users = {u["id"]: u async for u in db.users.find({"id": {"$in": list(set(staff_ids + creator_ids))}}, {"_id": 0, "password_hash": 0})}
    types = {t["id"]: t async for t in db.appointment_types.find({"id": {"$in": type_ids}}, {"_id": 0})}
    items = []
    for d in docs:
        c = contacts.get(d.get("contact_id"))
        t = types.get(d["appointment_type_id"])
        items.append(AppointmentListItem(
            **d,
            contact_name=(f"{c.get('first_name') or ''} {c.get('last_name') or ''}".strip() or c.get("business_name")) if c else None,
            staff_name=users.get(d.get("staff_id"), {}).get("name"),
            type_name=t.get("name") if t else None,
            type_color=t.get("color") if t else None,
            created_by_name="AI Receptionist" if d.get("created_by") == "ai" else users.get(d.get("created_by"), {}).get("name"),
        ))
    return items


@router.get("/appointments", response_model=AppointmentListResponse)
async def list_appointments(
    user: dict = Depends(get_current_user),
    staff_id: Optional[str] = None,
    appointment_type_id: Optional[str] = None,
    status: Optional[str] = None,
    contact_id: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    page: int = 1,
    limit: int = 50,
):
    query = _appt_visibility(user)
    for f, v in [("staff_id", staff_id), ("appointment_type_id", appointment_type_id), ("contact_id", contact_id)]:
        if v:
            query[f] = v
    if status:
        query["status"] = {"$in": status.split(",")}
    if date_from or date_to:
        rng = {}
        if date_from:
            rng["$gte"] = date_from
        if date_to:
            rng["$lte"] = date_to + "T23:59:59.999999+00:00"
        query["start"] = rng
    total = await db.appointments.count_documents(query)
    page = max(1, page)
    limit = min(max(1, limit), 500)
    pages = max(1, -(-total // limit))
    docs = (await db.appointments.find(query, {"_id": 0})
            .sort("start", 1).skip((page - 1) * limit).limit(limit).to_list(limit))
    return AppointmentListResponse(items=await _enrich(docs), total=total, page=page, pages=pages)


async def _check_conflict(practice_id: str, staff_id: str, start_iso: str, end_iso: str, exclude_id: str = None):
    query = {"practice_id": practice_id, "staff_id": staff_id, "status": {"$in": BLOCKING_STATUSES},
             "start": {"$lt": end_iso}, "end": {"$gt": start_iso}}
    if exclude_id:
        query["id"] = {"$ne": exclude_id}
    if await db.appointments.find_one(query):
        raise HTTPException(status_code=409, detail="That time conflicts with an existing appointment")


async def _build_appointment(req: AppointmentCreate, practice: dict, created_by: str) -> Appointment:
    appt_type = await db.appointment_types.find_one(
        {"id": req.appointment_type_id, "practice_id": practice["id"]}, {"_id": 0})
    if not appt_type:
        raise HTTPException(status_code=404, detail="Appointment type not found")
    start_dt = datetime.fromisoformat(req.start)
    end = req.end or (start_dt + timedelta(minutes=appt_type["duration_minutes"])).isoformat()
    meeting_link = req.meeting_link
    if req.location.startswith("video") and not meeting_link:
        meeting_link = f"https://meet.practicesuite.mock/{uuid.uuid4().hex[:10]}"
    return Appointment(**{**req.model_dump(), "end": end, "meeting_link": meeting_link},
                       practice_id=practice["id"], created_by=created_by)


@router.post("/appointments", response_model=Appointment, status_code=201)
async def create_appointment(req: AppointmentCreate,
                             user: dict = Depends(require_roles(*MANAGER_ROLES, ROLE_ACCOUNTANT))):
    practice = await _practice_for(user)
    if user["role"] == ROLE_ACCOUNTANT:
        req.staff_id = user["id"]  # accountants manage their own appointments
    appt = await _build_appointment(req, practice, created_by=user["id"])
    await _check_conflict(practice["id"], appt.staff_id, appt.start, appt.end)
    await db.appointments.insert_one(dict(appt.model_dump(mode="json")))
    await log_audit(user, "appointment_created", "appointment", entity_id=appt.id,
                    metadata={"start": appt.start, "staff_id": appt.staff_id})
    return appt


@router.get("/appointments/{appointment_id}", response_model=AppointmentListItem)
async def get_appointment(appointment_id: str, user: dict = Depends(get_current_user)):
    doc = await db.appointments.find_one({"id": appointment_id, **_appt_visibility(user)}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Appointment not found")
    return (await _enrich([doc]))[0]


@router.patch("/appointments/{appointment_id}", response_model=Appointment)
async def update_appointment(appointment_id: str, req: AppointmentUpdate, user: dict = Depends(get_current_user)):
    existing = await db.appointments.find_one({"id": appointment_id, **_appt_visibility(user)}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Appointment not found")
    updates = req.model_dump(exclude_unset=True)
    if not updates:
        return Appointment(**existing)
    updates["updated_at"] = datetime.now(timezone.utc).isoformat()
    await db.appointments.update_one({"id": appointment_id}, {"$set": updates})
    action = "appointment_updated"
    if updates.get("status") == "no_show":
        action = "appointment_no_show"
    elif updates.get("status") == "confirmed":
        action = "appointment_confirmed"
    elif updates.get("status") == "completed":
        action = "appointment_completed"
    await log_audit(user, action, "appointment", entity_id=appointment_id, metadata={"fields": list(updates.keys())})
    return Appointment(**{**existing, **updates})


@router.post("/appointments/{appointment_id}/cancel", response_model=Appointment)
async def cancel_appointment(appointment_id: str, user: dict = Depends(get_current_user)):
    existing = await db.appointments.find_one({"id": appointment_id, **_appt_visibility(user)}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Appointment not found")
    if existing["status"] in ("cancelled", "completed"):
        raise HTTPException(status_code=409, detail=f"Appointment already {existing['status']}")
    updates = {"status": "cancelled", "updated_at": datetime.now(timezone.utc).isoformat()}
    await db.appointments.update_one({"id": appointment_id}, {"$set": updates})
    await log_audit(user, "appointment_cancelled", "appointment", entity_id=appointment_id)
    return Appointment(**{**existing, **updates})


@router.post("/appointments/{appointment_id}/reschedule", response_model=Appointment)
async def reschedule_appointment(appointment_id: str, req: RescheduleRequest, user: dict = Depends(get_current_user)):
    existing = await db.appointments.find_one({"id": appointment_id, **_appt_visibility(user)}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Appointment not found")
    if existing["status"] in ("cancelled", "completed", "rescheduled"):
        raise HTTPException(status_code=409, detail=f"Cannot reschedule a {existing['status']} appointment")
    practice = await db.practices.find_one({"id": existing["practice_id"]}, {"_id": 0})
    appt_type = await db.appointment_types.find_one({"id": existing["appointment_type_id"]}, {"_id": 0})
    staff_id = req.staff_id or existing["staff_id"]
    start_dt = datetime.fromisoformat(req.start)
    end = (start_dt + timedelta(minutes=appt_type["duration_minutes"])).isoformat()
    await _check_conflict(practice["id"], staff_id, req.start, end, exclude_id=appointment_id)
    new_appt = Appointment(
        **{**{k: existing[k] for k in ("contact_id", "appointment_type_id", "location", "meeting_link", "notes")},
           "staff_id": staff_id, "start": req.start, "end": end, "status": "scheduled"},
        practice_id=existing["practice_id"], created_by=user["id"],
        source_call_id=existing.get("source_call_id"), rescheduled_from=appointment_id,
    )
    await db.appointments.insert_one(dict(new_appt.model_dump(mode="json")))
    await db.appointments.update_one(
        {"id": appointment_id},
        {"$set": {"status": "rescheduled", "updated_at": datetime.now(timezone.utc).isoformat()}})
    await log_audit(user, "appointment_rescheduled", "appointment", entity_id=appointment_id,
                    metadata={"new_appointment_id": new_appt.id, "new_start": req.start})
    return new_appt
