"""AI booking: injects REAL availability into the LLM prompt and books the
LLM's chosen slot after the call. Guarantees transcript <-> calendar consistency.
"""
import logging
import uuid
from datetime import datetime, timedelta

from models import Appointment
from availability import get_available_slots, practice_tz
from contact_matching import prepare_contact_derived_fields

logger = logging.getLogger(__name__)

# scenario keyword -> seeded appointment type name (first match wins)
TYPE_KEYWORDS = [
    ("tax return", "Tax Return Appointment"),
    ("bas", "BAS Review"),
    ("smsf", "SMSF Review"),
    ("bookkeep", "Bookkeeping Catch-up"),
    ("advis", "Advisory Meeting"),
    ("urgent", "Urgent Callback"),
    ("ato", "Urgent Callback"),
]
DEFAULT_TYPE = "New Client Consultation"
MAX_OFFERED = 5


async def pick_appointment_type(db, practice_id: str, scenario: str) -> dict:
    lower = scenario.lower()
    name = next((t for kw, t in TYPE_KEYWORDS if kw in lower), DEFAULT_TYPE)
    doc = await db.appointment_types.find_one(
        {"practice_id": practice_id, "name": name, "active": True}, {"_id": 0})
    if not doc:
        doc = await db.appointment_types.find_one(
            {"practice_id": practice_id, "active": True}, {"_id": 0})
    return doc


async def prepare_slot_offer(db, practice_doc: dict, scenario: str):
    """Returns (appt_type, offered {slot_id: slot}, prompt_block)."""
    if not practice_doc:
        return None, {}, ""
    appt_type = await pick_appointment_type(db, practice_doc["id"], scenario)
    if not appt_type:
        return None, {}, ""
    tz = practice_tz(practice_doc)
    slots = []
    for d in range(0, 10):
        date_str = (datetime.now(tz) + timedelta(days=d)).date().isoformat()
        slots = await get_available_slots(db, practice_doc, appt_type, date_str)
        if slots:
            break
    if not slots:
        block = ("APPOINTMENT BOOKING CONTEXT: No appointment slots are currently available. "
                 "If the caller wants an appointment, take a callback request instead and set booked_slot_id to null.")
        return appt_type, {}, block
    # spread choices across the day
    step = max(1, len(slots) // MAX_OFFERED)
    chosen = slots[::step][:MAX_OFFERED]
    offered = {f"slot_{i + 1}": s for i, s in enumerate(chosen)}
    lines = "\n".join(f"  {sid}: {s['label']} with {s['staff_name']}" for sid, s in offered.items())
    block = f"""APPOINTMENT BOOKING CONTEXT:
If (and only if) the caller wants to book an appointment, it will be a "{appt_type['name']}" ({appt_type['duration_minutes']} min). The ONLY available times are:
{lines}
Rules: the AI must only ever offer/confirm times from this exact list — NEVER invent other times or staff. If the caller books one, the transcript must reflect that exact time and staff member, and "booked_slot_id" must be set to its id (e.g. "slot_2") with outcome "appointment_booked". If none suit or no booking is wanted, set booked_slot_id to null."""
    return appt_type, offered, block


def _split_name(full: str):
    parts = (full or "").strip().split(" ", 1)
    return parts[0] or None, (parts[1] if len(parts) > 1 else None)


async def _ensure_contact(db, record, req, entities) -> str:
    """Create a lead contact from the caller/extracted entities. Returns contact id."""
    name = req.caller_name or (entities.names[0] if entities.names else None)
    phone = req.caller_phone or (entities.phones[0] if entities.phones else None)
    email = entities.emails[0] if entities.emails else None
    first, last = _split_name(name or "Unknown Caller")
    now = datetime.now().astimezone().isoformat()
    doc = {
        "id": str(uuid.uuid4()), "practice_id": record.practice_id,
        "first_name": first, "last_name": last, "business_name": None,
        "abn": None, "acn": None, "phone": None, "mobile": phone, "email": email,
        "contact_type": "lead", "client_status": "prospect", "entity_type": "individual",
        "spouse_partner_id": None, "assigned_accountant_id": None,
        "preferred_contact_method": "phone",
        "notes": "Auto-created from AI-handled call.",
        "created_at": now, "updated_at": now,
    }
    prepare_contact_derived_fields(doc)
    await db.contacts.insert_one(dict(doc))
    return doc["id"]


async def finalize_booking(db, analysis, record, req, practice_doc, appt_type, offered: dict):
    """Book the LLM-chosen slot (with safety fallback). Returns Appointment or None.
    Mutates record.contact_id (lead auto-create) and record.appointment_id."""
    if not offered or not appt_type:
        return None
    slot_id = analysis.booked_slot_id
    if not slot_id:
        return None
    slot = offered.get(slot_id)
    if not slot:
        slot = offered[next(iter(offered))]
        logger.warning("LLM returned unknown booked_slot_id %r — falling back to first offered slot", slot_id)

    if not record.contact_id:
        record.contact_id = await _ensure_contact(db, record, req, analysis.extracted_entities)

    location = (appt_type.get("location_options") or ["phone"])[0]
    meeting_link = f"https://meet.practicesuite.mock/{uuid.uuid4().hex[:10]}" if location.startswith("video") else None
    appt = Appointment(
        practice_id=record.practice_id,
        contact_id=record.contact_id,
        staff_id=slot["staff_id"],
        appointment_type_id=appt_type["id"],
        start=slot["start"],
        end=slot["end"],
        status="scheduled",
        location=location,
        meeting_link=meeting_link,
        notes=f"Booked by AI receptionist during call. Scenario: {req.scenario[:120]}",
        created_by="ai",
        source_call_id=record.id,
    )
    await db.appointments.insert_one(dict(appt.model_dump(mode="json")))
    record.appointment_id = appt.id
    return appt
