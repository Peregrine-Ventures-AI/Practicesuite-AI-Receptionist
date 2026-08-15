"""Settings endpoints: profile/hours, AI receptionist, routing, compliance, notifications.

GET endpoints are readable by any authenticated user (the frontend needs e.g. the
confidence threshold on call detail); PUT endpoints are admin-only except personal
notification preferences. Nested settings use dot-notation $set so sections never
clobber each other.
"""
from fastapi import APIRouter, HTTPException, Depends

from database import db
from auth import get_current_user, require_roles, ADMIN_ROLES, ALL_ROLES
from audit import log_audit
from task_engine import DEFAULT_TASK_ROUTING
from llm_config import SUPPORTED_LLM_MODELS, is_supported, default_llm

router = APIRouter(prefix="/settings", tags=["settings"])

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
DEFAULT_HOURS = {d: ({"open": "08:30", "close": "17:30", "closed": False} if i < 5
                     else {"open": "", "close": "", "closed": True}) for i, d in enumerate(DAYS)}

DEFAULT_AI = {
    "voice_provider": "simulated", "voice_id": "", "language": "en-AU",
    "hold_message": "Thanks for holding — I'll be right with you.",
    "transfer_message": "One moment while I transfer you to the right person.",
    "max_call_duration_minutes": 15,
    "call_recording_enabled": True, "transcripts_enabled": True,
    "confidence_threshold": 0.6, "escalation_threshold": 0.4,
    "after_hours_script": "",
}

DEFAULT_COMPLIANCE = {
    "retention_days": 1825,
    "recording_consent_enabled": True,
    "consent_message": "This call may be recorded for quality and training purposes.",
    "privacy_notice": "KV Tax & Accounting handles personal information in accordance with the "
                      "Australian Privacy Principles. Call records are retained only as long as required.",
}

DEFAULT_NOTIFICATION_PREFS = {"in_app": True, "email": False, "sms": False, "whatsapp": False}


async def _practice(user: dict) -> dict:
    query = {"id": user["practice_id"]} if user.get("practice_id") else {}
    doc = await db.practices.find_one(query, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="No practice exists")
    return doc


def _compile_hours(detail: dict) -> str:
    """Human/AI-readable opening hours string from the per-day editor."""
    parts = []
    for d in DAYS:
        v = detail.get(d) or {}
        if not v.get("closed") and v.get("open") and v.get("close"):
            parts.append(f"{d[:3].capitalize()} {v['open']}-{v['close']}")
    return ", ".join(parts) or "By appointment"


# ---------------- Practice profile + hours ----------------

@router.get("/profile")
async def get_profile(user: dict = Depends(get_current_user)):
    p = await _practice(user)
    s = p.get("settings") or {}
    return {
        "name": p.get("name"), "trading_name": p.get("trading_name"), "abn": p.get("abn"),
        "phone": p.get("phone"), "email": p.get("email"), "website": p.get("website"),
        "address": p.get("address"), "timezone": p.get("timezone") or "Australia/Sydney",
        "opening_hours": p.get("opening_hours"),
        "opening_hours_detail": {**DEFAULT_HOURS, **(s.get("opening_hours_detail") or {})},
        "public_holidays": s.get("public_holidays") or [],
        "after_hours_behaviour": s.get("after_hours_behaviour") or "take_message",
    }


@router.put("/profile")
async def update_profile(body: dict, user: dict = Depends(require_roles(*ADMIN_ROLES))):
    p = await _practice(user)
    updates = {}
    for key in ("name", "trading_name", "abn", "phone", "email", "website", "address", "timezone"):
        if key in body:
            updates[key] = (str(body[key]).strip() or None) if body[key] is not None else None
    if not updates.get("name") and "name" in updates:
        raise HTTPException(status_code=422, detail="Practice name cannot be empty")
    if "opening_hours_detail" in body:
        detail = {d: {**DEFAULT_HOURS[d], **(body["opening_hours_detail"].get(d) or {})} for d in DAYS}
        updates["settings.opening_hours_detail"] = detail
        updates["opening_hours"] = _compile_hours(detail)
    if "public_holidays" in body:
        # canonical shape: [{date: "YYYY-MM-DD", name: str}] — the availability engine
        # iterates h.get("date"), so never store plain strings
        holidays = []
        for h in body["public_holidays"]:
            if isinstance(h, dict) and str(h.get("date") or "").strip():
                holidays.append({"date": str(h["date"]).strip(), "name": str(h.get("name") or "").strip()})
            elif isinstance(h, str) and h.strip():
                holidays.append({"date": h.strip(), "name": ""})
        updates["settings.public_holidays"] = holidays
    if "after_hours_behaviour" in body:
        if body["after_hours_behaviour"] not in ("take_message", "after_hours_script", "voicemail_with_callback"):
            raise HTTPException(status_code=422, detail="Invalid after-hours behaviour")
        updates["settings.after_hours_behaviour"] = body["after_hours_behaviour"]
    if updates:
        await db.practices.update_one({"id": p["id"]}, {"$set": updates})
        await log_audit(user, "settings_profile_updated", "practice", entity_id=p["id"],
                        metadata={"fields": list(updates.keys())})
    return await get_profile(user)


# ---------------- AI receptionist ----------------

@router.get("/ai")
async def get_ai_settings(user: dict = Depends(get_current_user)):
    p = await _practice(user)
    s = p.get("settings") or {}
    env_provider, env_model = default_llm()
    return {"ai_name": s.get("ai_name") or "Ava", "greeting": s.get("greeting") or "",
            "llm_provider": env_provider, "llm_model": env_model,
            **{**DEFAULT_AI, **(s.get("ai") or {})},
            "available_models": SUPPORTED_LLM_MODELS}


@router.put("/ai")
async def update_ai_settings(body: dict, user: dict = Depends(require_roles(*ADMIN_ROLES))):
    p = await _practice(user)
    updates = {}
    if "ai_name" in body:
        updates["settings.ai_name"] = str(body["ai_name"]).strip() or "Ava"
    if "greeting" in body:
        updates["settings.greeting"] = str(body["greeting"]).strip()
    if "llm_model" in body or "llm_provider" in body:
        provider = str(body.get("llm_provider") or "").strip()
        model = str(body.get("llm_model") or "").strip()
        if not is_supported(provider, model):
            raise HTTPException(status_code=422,
                                detail=f"Unsupported AI model: {provider}/{model}. "
                                       f"Supported: {SUPPORTED_LLM_MODELS}")
        updates["settings.ai.llm_provider"] = provider
        updates["settings.ai.llm_model"] = model
    ai = {}
    for key, default in DEFAULT_AI.items():
        if key not in body:
            continue
        value = body[key]
        if key in ("confidence_threshold", "escalation_threshold"):
            value = min(1.0, max(0.0, float(value)))
        elif key == "max_call_duration_minutes":
            value = min(120, max(1, int(value)))
        elif isinstance(default, bool):
            value = bool(value)
        else:
            value = str(value).strip()
        ai[key] = value
    for k, v in ai.items():
        updates[f"settings.ai.{k}"] = v
    if updates:
        await db.practices.update_one({"id": p["id"]}, {"$set": updates})
        await log_audit(user, "settings_ai_updated", "practice", entity_id=p["id"],
                        metadata={"fields": list(updates.keys())})
    return await get_ai_settings(user)


# ---------------- Call routing ----------------

ROUTE_TARGET_ROLES = ("practice_admin", "reception_manager", "accountant", "staff")


@router.get("/routing")
async def get_routing(user: dict = Depends(get_current_user)):
    p = await _practice(user)
    routing = {**DEFAULT_TASK_ROUTING, **((p.get("settings") or {}).get("task_routing") or {})}
    return {"routing": routing, "default_routing": DEFAULT_TASK_ROUTING}


@router.put("/routing")
async def update_routing(body: dict, user: dict = Depends(require_roles(*ADMIN_ROLES))):
    p = await _practice(user)
    incoming = body.get("routing") or {}
    routing = {}
    for action in DEFAULT_TASK_ROUTING:
        target = str(incoming.get(action) or DEFAULT_TASK_ROUTING[action]).strip()
        if target not in ROUTE_TARGET_ROLES:
            target_user = await db.users.find_one({"id": target, "practice_id": p["id"]}, {"_id": 0, "id": 1})
            if not target_user:
                raise HTTPException(status_code=422,
                                    detail=f"'{target}' is not a valid role or staff member for {action}")
        routing[action] = target
    await db.practices.update_one({"id": p["id"]}, {"$set": {"settings.task_routing": routing}})
    await log_audit(user, "settings_routing_updated", "practice", entity_id=p["id"],
                    metadata={"routing": routing})
    return {"routing": routing, "default_routing": DEFAULT_TASK_ROUTING}


# ---------------- Data & compliance ----------------

@router.get("/compliance")
async def get_compliance(user: dict = Depends(get_current_user)):
    p = await _practice(user)
    return {**DEFAULT_COMPLIANCE, **((p.get("settings") or {}).get("compliance") or {})}


@router.put("/compliance")
async def update_compliance(body: dict, user: dict = Depends(require_roles(*ADMIN_ROLES))):
    p = await _practice(user)
    updates = {}
    if "retention_days" in body:
        updates["settings.compliance.retention_days"] = min(36500, max(30, int(body["retention_days"])))
    if "recording_consent_enabled" in body:
        updates["settings.compliance.recording_consent_enabled"] = bool(body["recording_consent_enabled"])
    if "consent_message" in body:
        updates["settings.compliance.consent_message"] = str(body["consent_message"]).strip()[:500]
    if "privacy_notice" in body:
        updates["settings.compliance.privacy_notice"] = str(body["privacy_notice"]).strip()[:2000]
    if updates:
        await db.practices.update_one({"id": p["id"]}, {"$set": updates})
        await log_audit(user, "settings_compliance_updated", "practice", entity_id=p["id"],
                        metadata={"fields": list(updates.keys())})
    return await get_compliance(user)


# ---------------- Personal notification preferences ----------------

@router.get("/notifications")
async def get_notification_prefs(user: dict = Depends(get_current_user)):
    doc = await db.users.find_one({"id": user["id"]}, {"_id": 0, "notification_prefs": 1})
    return {**DEFAULT_NOTIFICATION_PREFS, **((doc or {}).get("notification_prefs") or {})}


@router.put("/notifications")
async def update_notification_prefs(body: dict, user: dict = Depends(require_roles(*ALL_ROLES))):
    prefs = {k: bool(body.get(k, DEFAULT_NOTIFICATION_PREFS[k])) for k in DEFAULT_NOTIFICATION_PREFS}
    prefs["in_app"] = True  # in-app is the live channel and cannot be disabled
    await db.users.update_one({"id": user["id"]}, {"$set": {"notification_prefs": prefs}})
    await log_audit(user, "notification_prefs_updated", "user", entity_id=user["id"], metadata=prefs)
    return prefs
