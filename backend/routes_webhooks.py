"""Provider-ready voice webhooks (real routes, HMAC-verified).

POST /api/webhooks/voice/{provider}/{event} for call-started | call-ended |
transcript | recording. If a webhook secret is configured for the provider,
X-Webhook-Signature (HMAC-SHA256 hex of the raw body) is required — 401 on
missing/mismatched signature. Payloads map into the existing call structure.
"""
import hmac
import hashlib
import json
import logging

from fastapi import APIRouter, HTTPException, Request

from database import db
from models import CallRecord, ExtractedEntities
from audit import log_audit
from contact_matching import find_contact_match
from crypto_store import decrypt_secret

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/webhooks", tags=["webhooks"])

VOICE_PROVIDERS = ("elevenlabs", "retell")
SPEAKER_MAP = {"ai": "AI", "agent": "AI", "assistant": "AI", "bot": "AI",
               "caller": "Caller", "user": "Caller", "client": "Caller", "customer": "Caller"}
VALID_OUTCOMES = {"resolved", "appointment_booked", "message_taken", "escalated",
                  "callback_requested", "no_action", "answered", "no_answer", "voicemail_left"}
VALID_CATEGORIES = {"new_client_enquiry", "existing_client_enquiry", "tax_return_appointment",
                    "bas_appointment", "bookkeeping_enquiry", "payroll_enquiry", "smsf_enquiry",
                    "compliance_enquiry", "ato_debt_enquiry", "document_request",
                    "invoice_payment_enquiry", "complaint", "urgent_matter", "supplier_call", "spam", "other"}
VALID_SENTIMENTS = {"positive", "neutral", "negative", "frustrated"}


async def _verify_and_parse(provider: str, request: Request) -> tuple:
    """Returns (payload, practice_id). Raises 401 on bad signature, 404/422 on bad input."""
    if provider not in VOICE_PROVIDERS:
        raise HTTPException(status_code=404, detail="Unknown voice provider")
    raw = await request.body()

    integration = await db.integrations.find_one(
        {"provider": provider, "config_enc.webhook_secret": {"$exists": True}}, {"_id": 0})
    if integration:
        secret = decrypt_secret(integration["config_enc"]["webhook_secret"])
        signature = request.headers.get("X-Webhook-Signature", "")
        expected = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
        if not signature or not hmac.compare_digest(signature.lower(), expected.lower()):
            raise HTTPException(status_code=401, detail="Invalid or missing webhook signature")

    try:
        payload = json.loads(raw or b"{}")
    except json.JSONDecodeError:
        raise HTTPException(status_code=422, detail="Body must be valid JSON")
    if not payload.get("external_call_id"):
        raise HTTPException(status_code=422, detail="external_call_id is required")

    practice_id = (integration or {}).get("practice_id")
    if not practice_id:
        first = await db.practices.find_one({}, {"_id": 0, "id": 1})
        practice_id = first["id"] if first else None
    return payload, practice_id


def _clean_transcript(raw_turns) -> list:
    turns = []
    for t in raw_turns or []:
        speaker = SPEAKER_MAP.get(str(t.get("speaker", "")).lower())
        text = str(t.get("text") or "").strip()
        if speaker and text:
            turns.append({"speaker": speaker, "text": text})
    return turns[:40]


async def _find_call(provider: str, external_call_id: str):
    return await db.calls.find_one(
        {"source_provider": provider, "external_call_id": external_call_id}, {"_id": 0})


@router.post("/voice/{provider}/call-started")
async def webhook_call_started(provider: str, request: Request):
    payload, practice_id = await _verify_and_parse(provider, request)
    existing = await _find_call(provider, payload["external_call_id"])
    if existing:
        return {"ok": True, "call_id": existing["id"], "note": "call already registered"}

    contact = None
    if payload.get("caller_phone") or payload.get("caller_name"):
        contact, _, _ = await find_contact_match(
            practice_id, phone=payload.get("caller_phone"), name=payload.get("caller_name"))
    record = CallRecord(
        transcript=[],
        summary=f"Live call in progress via {provider} (external webhook).",
        action_summary=[], category="other", outcome="no_action", sentiment="neutral",
        priority="normal", confidence_score=0.0, duration_seconds=1,
        extracted_entities=ExtractedEntities(), suggested_actions=[],
        scenario=f"Live {payload.get('direction', 'inbound')} call via {provider}",
        caller_name=payload.get("caller_name"), caller_phone=payload.get("caller_phone"),
        direction=payload.get("direction", "inbound"), practice_id=practice_id,
        contact_id=contact["id"] if contact else None,
        source_provider=provider, external_call_id=payload["external_call_id"],
        tags=["live", "webhook"])
    await db.calls.insert_one(dict(record.model_dump(mode="json")))
    await log_audit(None, "webhook_call_started", "call", entity_id=record.id,
                    metadata={"provider": provider, "external_call_id": payload["external_call_id"]})
    return {"ok": True, "call_id": record.id}


@router.post("/voice/{provider}/call-ended")
async def webhook_call_ended(provider: str, request: Request):
    payload, practice_id = await _verify_and_parse(provider, request)
    updates = {"answered": True}
    transcript = _clean_transcript(payload.get("transcript"))
    if transcript:
        updates["transcript"] = transcript
    if payload.get("summary"):
        updates["summary"] = str(payload["summary"])[:2000]
    else:
        updates["summary"] = f"Call completed via {provider} — transcript received by webhook."
    if isinstance(payload.get("duration_seconds"), (int, float)):
        updates["duration_seconds"] = max(1, int(payload["duration_seconds"]))
    if payload.get("outcome") in VALID_OUTCOMES:
        updates["outcome"] = payload["outcome"]
    if payload.get("category") in VALID_CATEGORIES:
        updates["category"] = payload["category"]
    if payload.get("sentiment") in VALID_SENTIMENTS:
        updates["sentiment"] = payload["sentiment"]

    existing = await _find_call(provider, payload["external_call_id"])
    if existing:
        await db.calls.update_one({"id": existing["id"]}, {"$set": updates})
        call_id = existing["id"]
    else:
        contact = None
        if payload.get("caller_phone") or payload.get("caller_name"):
            contact, _, _ = await find_contact_match(
                practice_id, phone=payload.get("caller_phone"), name=payload.get("caller_name"))
        record = CallRecord(
            transcript=transcript, summary=updates["summary"], action_summary=[],
            category=updates.get("category", "other"), outcome=updates.get("outcome", "resolved"),
            sentiment=updates.get("sentiment", "neutral"), priority="normal",
            confidence_score=0.0, duration_seconds=updates.get("duration_seconds", 1),
            extracted_entities=ExtractedEntities(), suggested_actions=[],
            scenario=f"Live {payload.get('direction', 'inbound')} call via {provider}",
            caller_name=payload.get("caller_name"), caller_phone=payload.get("caller_phone"),
            direction=payload.get("direction", "inbound"), practice_id=practice_id,
            contact_id=contact["id"] if contact else None,
            source_provider=provider, external_call_id=payload["external_call_id"],
            tags=["live", "webhook"])
        await db.calls.insert_one(dict(record.model_dump(mode="json")))
        call_id = record.id
    await log_audit(None, "webhook_call_ended", "call", entity_id=call_id,
                    metadata={"provider": provider, "external_call_id": payload["external_call_id"]})
    return {"ok": True, "call_id": call_id}


@router.post("/voice/{provider}/transcript")
async def webhook_transcript(provider: str, request: Request):
    payload, _ = await _verify_and_parse(provider, request)
    existing = await _find_call(provider, payload["external_call_id"])
    if not existing:
        raise HTTPException(status_code=404, detail="No call found for this external_call_id — send call-started first")
    transcript = _clean_transcript(payload.get("transcript"))
    if not transcript:
        raise HTTPException(status_code=422, detail="transcript array with {speaker, text} turns is required")
    await db.calls.update_one({"id": existing["id"]}, {"$set": {"transcript": transcript}})
    await log_audit(None, "webhook_transcript", "call", entity_id=existing["id"],
                    metadata={"provider": provider, "turns": len(transcript)})
    return {"ok": True, "call_id": existing["id"], "turns": len(transcript)}


@router.post("/voice/{provider}/recording")
async def webhook_recording(provider: str, request: Request):
    payload, _ = await _verify_and_parse(provider, request)
    existing = await _find_call(provider, payload["external_call_id"])
    if not existing:
        raise HTTPException(status_code=404, detail="No call found for this external_call_id — send call-started first")
    url = str(payload.get("recording_url") or "").strip()
    if not url:
        raise HTTPException(status_code=422, detail="recording_url is required")
    await db.calls.update_one({"id": existing["id"]}, {"$set": {"recording_url": url}})
    await log_audit(None, "webhook_recording", "call", entity_id=existing["id"],
                    metadata={"provider": provider})
    return {"ok": True, "call_id": existing["id"]}
