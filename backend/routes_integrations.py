"""Integrations configuration surface — ALL MOCKED but API-ready.

Credentials are Fernet-encrypted at rest and only ever returned masked.
Saving credentials sets status "configured_unverified" — never "connected".
"""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Depends

from database import db
from auth import get_current_user, require_roles, ADMIN_ROLES
from audit import log_audit
from crypto_store import encrypt_secret, mask_secret

router = APIRouter(prefix="/integrations", tags=["integrations"])

WEBHOOK_EVENTS = ["call-started", "call-ended", "transcript", "recording"]
WEBHOOK_PAYLOAD_DOC = {
    "signature": "Send header X-Webhook-Signature = HMAC-SHA256 hex digest of the raw request body, keyed with your configured webhook secret. Requests fail with 401 on mismatch once a secret is configured.",
    "call-started": {"external_call_id": "string (required)", "direction": "inbound|outbound", "caller_name": "string?", "caller_phone": "string?"},
    "call-ended": {"external_call_id": "string (required)", "transcript": "[{speaker: AI|Caller|agent|user, text}]?", "summary": "string?", "duration_seconds": "int?", "outcome": "enum?", "category": "enum?", "sentiment": "enum?"},
    "transcript": {"external_call_id": "string (required)", "transcript": "[{speaker, text}]"},
    "recording": {"external_call_id": "string (required)", "recording_url": "string"},
}

F = lambda key, label, secret=False, placeholder="": {"key": key, "label": label, "secret": secret, "placeholder": placeholder}  # noqa: E731

VOICE_FIELDS = [
    F("api_key", "API key", secret=True, placeholder="sk-…"),
    F("agent_id", "Agent ID"),
    F("voice_id", "Voice ID"),
    F("webhook_secret", "Webhook secret (HMAC)", secret=True),
    F("stability", "Voice stability (placeholder)", placeholder="0.5"),
    F("similarity", "Voice similarity (placeholder)", placeholder="0.75"),
    F("fallback_provider", "Fallback provider", placeholder="simulated"),
]
PM_FIELDS = [
    F("client_id", "Client ID"),
    F("client_secret", "Client secret", secret=True),
    F("tenant_id", "Tenant / organisation ID"),
]

REGISTRY = [
    # ---- AI models (genuinely LIVE via the Emergent LLM key — not mocked) ----
    {"provider": "openai_llm", "name": "OpenAI GPT", "category": "ai_models", "kind": "live",
     "description": "Live text generation via the Emergent LLM key (gpt-5.2 default, gpt-5.4). Powers call simulation, outbound campaigns and WhatsApp reply drafts. Pick the active model in Settings → AI Receptionist.",
     "fields": [], "actions": []},
    {"provider": "anthropic_llm", "name": "Anthropic Claude", "category": "ai_models", "kind": "live",
     "description": "Live text generation via the Emergent LLM key (Claude Sonnet 4.6 / Sonnet 5 / Sonnet 4.5 / Haiku 4.5). Powers the same AI surfaces as OpenAI. Pick the active model in Settings → AI Receptionist.",
     "fields": [], "actions": []},
    # ---- Voice AI ----
    {"provider": "elevenlabs", "name": "ElevenLabs", "category": "voice_ai", "kind": "configurable",
     "description": "Conversational voice agent. Configure credentials and paste our webhook endpoints into your ElevenLabs agent settings.",
     "fields": VOICE_FIELDS, "webhooks": True, "actions": ["test_call"]},
    {"provider": "retell", "name": "Retell AI", "category": "voice_ai", "kind": "configurable",
     "description": "Voice AI provider. Configure credentials and paste our webhook endpoints into your Retell agent settings.",
     "fields": VOICE_FIELDS, "webhooks": True, "actions": ["test_call"]},
    # ---- Calendar ----
    {"provider": "google_calendar", "name": "Google Calendar", "category": "calendar", "kind": "configurable",
     "description": "Two-way calendar sync (MOCKED — OAuth flow not connected).",
     "fields": [F("client_id", "OAuth client ID"), F("client_secret", "OAuth client secret", secret=True)], "actions": []},
    {"provider": "outlook_calendar", "name": "Outlook Calendar", "category": "calendar", "kind": "configurable",
     "description": "Two-way calendar sync (MOCKED — OAuth flow not connected).",
     "fields": [F("client_id", "Application (client) ID"), F("client_secret", "Client secret", secret=True)], "actions": []},
    {"provider": "internal_calendar", "name": "Internal Calendar", "category": "calendar", "kind": "internal",
     "description": "Built-in appointment calendar. Always active — powers slots, bookings and the AI's live availability.",
     "fields": [], "actions": []},
    # ---- Practice management ----
    {"provider": "xero_pm", "name": "Xero Practice Manager", "category": "practice_management", "kind": "configurable",
     "description": "Jobs, clients and time. Contact sync is MOCKED until live credentials are validated.",
     "fields": PM_FIELDS, "actions": ["sync_contacts"]},
    {"provider": "xero_contacts", "name": "Xero Contacts", "category": "practice_management", "kind": "configurable",
     "description": "Contact sync from Xero. MOCKED until live credentials are validated.",
     "fields": PM_FIELDS, "actions": ["sync_contacts"]},
    {"provider": "ps_crm", "name": "Practice Suite CRM", "category": "practice_management", "kind": "configurable",
     "description": "First-party CRM sync. MOCKED until live credentials are validated.",
     "fields": [F("api_key", "API key", secret=True)], "actions": ["sync_contacts"]},
    {"provider": "fyi", "name": "FYI Docs", "category": "practice_management", "kind": "coming_soon", "description": "Document management.", "fields": [], "actions": []},
    {"provider": "karbon", "name": "Karbon", "category": "practice_management", "kind": "coming_soon", "description": "Practice management.", "fields": [], "actions": []},
    {"provider": "ignition", "name": "Ignition", "category": "practice_management", "kind": "coming_soon", "description": "Proposals & engagement letters.", "fields": [], "actions": []},
    {"provider": "nowinfinity", "name": "NowInfinity", "category": "practice_management", "kind": "coming_soon", "description": "Entity management.", "fields": [], "actions": []},
    {"provider": "xero_tax", "name": "Xero Tax", "category": "practice_management", "kind": "coming_soon", "description": "Tax returns & lodgement.", "fields": [], "actions": []},
    # ---- Communication ----
    {"provider": "whatsapp_business", "name": "WhatsApp Business API", "category": "communication", "kind": "configurable",
     "description": "Live WhatsApp messaging. The in-app inbox currently runs in SIMULATED mode.",
     "fields": [F("access_token", "Access token", secret=True), F("phone_number_id", "Phone number ID"),
                F("business_account_id", "Business account ID"), F("webhook_secret", "Webhook verify token", secret=True)],
     "actions": []},
    {"provider": "sms_provider", "name": "SMS Provider", "category": "communication", "kind": "coming_soon", "description": "Outbound SMS (Twilio-compatible).", "fields": [], "actions": []},
    {"provider": "email_provider", "name": "Email Provider", "category": "communication", "kind": "coming_soon", "description": "Transactional email.", "fields": [], "actions": []},
    {"provider": "ms365", "name": "Microsoft 365", "category": "communication", "kind": "coming_soon", "description": "Mail & contacts.", "fields": [], "actions": []},
    {"provider": "gmail", "name": "Gmail", "category": "communication", "kind": "coming_soon", "description": "Mail & contacts.", "fields": [], "actions": []},
    # ---- Accounting & billing ----
    {"provider": "xero_invoices", "name": "Xero Invoices", "category": "accounting", "kind": "configurable",
     "description": "Invoice lookups for payment-related calls. MOCKED until live credentials are validated.",
     "fields": PM_FIELDS, "actions": []},
    {"provider": "ps_billing", "name": "Practice Suite Billing", "category": "accounting", "kind": "configurable",
     "description": "First-party billing. MOCKED until live credentials are validated.",
     "fields": [F("api_key", "API key", secret=True)], "actions": []},
    {"provider": "payment_gateway", "name": "Payment Gateway", "category": "accounting", "kind": "coming_soon", "description": "Card payments over the phone.", "fields": [], "actions": []},
]
REGISTRY_BY_ID = {r["provider"]: r for r in REGISTRY}

CATEGORY_LABELS = {
    "ai_models": "AI Models", "voice_ai": "Voice AI", "calendar": "Calendar",
    "practice_management": "Practice Management",
    "communication": "Communication", "accounting": "Accounting & Billing",
}


async def _practice_id(user: dict) -> str:
    if user.get("practice_id"):
        return user["practice_id"]
    doc = await db.practices.find_one({}, {"_id": 0, "id": 1})
    if not doc:
        raise HTTPException(status_code=400, detail="No practice exists")
    return doc["id"]


def _spec_or_404(provider: str) -> dict:
    spec = REGISTRY_BY_ID.get(provider)
    if not spec:
        raise HTTPException(status_code=404, detail="Unknown integration")
    return spec


def _public_view(spec: dict, doc: dict = None) -> dict:
    status = "active" if spec["kind"] == "internal" else \
             "connected" if spec["kind"] == "live" else \
             "coming_soon" if spec["kind"] == "coming_soon" else \
             (doc or {}).get("status") or "not_connected"
    out = {
        "provider": spec["provider"], "name": spec["name"], "category": spec["category"],
        "category_label": CATEGORY_LABELS[spec["category"]], "kind": spec["kind"],
        "description": spec["description"], "fields": spec["fields"], "actions": spec["actions"],
        "status": status, "config": (doc or {}).get("masked") or {},
        "last_sync_date": (doc or {}).get("last_sync_date"),
        "last_sync_requested_at": (doc or {}).get("last_sync_requested_at"),
        "updated_at": (doc or {}).get("updated_at"),
    }
    if spec.get("webhooks"):
        out["webhook_endpoints"] = [f"/api/webhooks/voice/{spec['provider']}/{e}" for e in WEBHOOK_EVENTS]
        out["webhook_payload_doc"] = WEBHOOK_PAYLOAD_DOC
    return out


@router.get("")
async def list_integrations(user: dict = Depends(require_roles(*ADMIN_ROLES))):
    pid = await _practice_id(user)
    docs = {d["provider"]: d async for d in db.integrations.find({"practice_id": pid}, {"_id": 0})}
    return [_public_view(spec, docs.get(spec["provider"])) for spec in REGISTRY]


@router.put("/{provider}")
async def save_integration(provider: str, body: dict, user: dict = Depends(require_roles(*ADMIN_ROLES))):
    spec = _spec_or_404(provider)
    if spec["kind"] != "configurable":
        raise HTTPException(status_code=409, detail=f"{spec['name']} is not configurable ({spec['kind'].replace('_', ' ')})")
    pid = await _practice_id(user)
    incoming = body.get("config") or {}
    existing = await db.integrations.find_one({"practice_id": pid, "provider": provider}, {"_id": 0}) or {}
    config_enc = dict(existing.get("config_enc") or {})
    config_plain = dict(existing.get("config_plain") or {})
    masked = dict(existing.get("masked") or {})

    for field in spec["fields"]:
        key = field["key"]
        if key not in incoming:
            continue
        value = str(incoming[key] or "").strip()
        if field["secret"]:
            if not value or "***" in value:  # untouched masked value -> keep existing
                continue
            config_enc[key] = encrypt_secret(value)
            masked[key] = mask_secret(value)
        else:
            config_plain[key] = value
            masked[key] = value

    now = datetime.now(timezone.utc).isoformat()
    doc = {
        "id": existing.get("id") or str(uuid.uuid4()),
        "practice_id": pid, "provider": provider,
        "status": "configured_unverified" if (config_enc or config_plain) else "not_connected",
        "config_enc": config_enc, "config_plain": config_plain, "masked": masked,
        "last_sync_date": existing.get("last_sync_date"),
        "last_sync_requested_at": existing.get("last_sync_requested_at"),
        "updated_at": now,
    }
    await db.integrations.update_one({"practice_id": pid, "provider": provider}, {"$set": doc}, upsert=True)
    await log_audit(user, "integration_configured", "integration", entity_id=provider,
                    metadata={"fields": [k for k in incoming.keys()]})
    return _public_view(spec, doc)


@router.delete("/{provider}")
async def disconnect_integration(provider: str, user: dict = Depends(require_roles(*ADMIN_ROLES))):
    spec = _spec_or_404(provider)
    pid = await _practice_id(user)
    await db.integrations.delete_one({"practice_id": pid, "provider": provider})
    await log_audit(user, "integration_disconnected", "integration", entity_id=provider)
    return _public_view(spec, None)


@router.post("/{provider}/test")
async def test_integration(provider: str, user: dict = Depends(require_roles(*ADMIN_ROLES))):
    spec = _spec_or_404(provider)
    await log_audit(user, "integration_test_call", "integration", entity_id=provider)
    return {"status": "mocked",
            "message": f"MOCKED — {spec['name']} credentials were not validated (simulation mode). "
                       f"No live call was placed. Connect real credentials in production to enable verification."}


@router.post("/{provider}/sync")
async def sync_integration(provider: str, user: dict = Depends(require_roles(*ADMIN_ROLES))):
    spec = _spec_or_404(provider)
    if "sync_contacts" not in spec["actions"]:
        raise HTTPException(status_code=409, detail="This integration does not support contact sync")
    pid = await _practice_id(user)
    now = datetime.now(timezone.utc).isoformat()
    await db.integrations.update_one(
        {"practice_id": pid, "provider": provider},
        {"$set": {"practice_id": pid, "provider": provider, "last_sync_requested_at": now},
         "$setOnInsert": {"id": str(uuid.uuid4()), "status": "not_connected",
                          "config_enc": {}, "config_plain": {}, "masked": {}, "last_sync_date": None}},
        upsert=True)
    await log_audit(user, "integration_sync_requested", "integration", entity_id=provider)
    return {"status": "mocked", "last_sync_requested_at": now,
            "message": f"MOCKED — sync queued for {spec['name']}, but it requires live credentials to run. "
                       f"No contacts were modified."}
