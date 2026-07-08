"""Contact matching service.

Given phone/name/email, returns the best matching contact + match type.
Used by GET /api/contacts/match and (Phase 2) the live call pipeline.
"""
import re

from database import db


def normalize_phone(phone: str) -> str:
    """Digits only; +61 / 61 prefix converted to leading 0."""
    if not phone:
        return ""
    digits = re.sub(r"\D", "", phone)
    if digits.startswith("61") and len(digits) >= 10:
        digits = "0" + digits[2:]
    return digits


def prepare_contact_derived_fields(doc: dict) -> dict:
    """Maintain derived fields used by the matcher."""
    doc["phone_normalized"] = normalize_phone(doc.get("phone") or "")
    doc["mobile_normalized"] = normalize_phone(doc.get("mobile") or "")
    full = f"{doc.get('first_name') or ''} {doc.get('last_name') or ''}".strip().lower()
    doc["full_name_lower"] = full
    doc["business_name_lower"] = (doc.get("business_name") or "").strip().lower()
    doc["email_lower"] = (doc.get("email") or "").strip().lower()
    return doc


MATCH_TYPE_BY_CONTACT_TYPE = {
    "client": "existing_client",
    "lead": "lead",
    "supplier": "supplier",
    "unknown": "unknown",
}


async def find_contact_match(practice_id, phone=None, name=None, email=None):
    """Priority: phone > email > name. Returns (contact_doc|None, match_type, matched_on)."""
    base = {"practice_id": practice_id} if practice_id else {}
    projection = {"_id": 0}

    if phone:
        n = normalize_phone(phone)
        if n:
            doc = await db.contacts.find_one(
                {**base, "$or": [{"phone_normalized": n}, {"mobile_normalized": n}]}, projection)
            if doc:
                return doc, MATCH_TYPE_BY_CONTACT_TYPE.get(doc.get("contact_type"), "unknown"), "phone"

    if email:
        doc = await db.contacts.find_one({**base, "email_lower": email.strip().lower()}, projection)
        if doc:
            return doc, MATCH_TYPE_BY_CONTACT_TYPE.get(doc.get("contact_type"), "unknown"), "email"

    if name:
        n = name.strip().lower()
        doc = await db.contacts.find_one(
            {**base, "$or": [{"full_name_lower": n}, {"business_name_lower": n}]}, projection)
        if doc:
            return doc, MATCH_TYPE_BY_CONTACT_TYPE.get(doc.get("contact_type"), "unknown"), "name"

    return None, "unknown", None
