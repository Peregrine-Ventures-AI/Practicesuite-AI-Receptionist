"""Outbound campaign routes: CRUD, batch execution, CSV target upload."""
import csv
import io
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Depends, UploadFile, File

from database import db
from models import Campaign, CampaignCreate, CampaignUpdate, Contact
from auth import get_current_user, require_roles, practice_scope, MANAGER_ROLES
from audit import log_audit
from contact_matching import normalize_phone, prepare_contact_derived_fields
from campaign_engine import run_batch, BATCH_SIZE
from routes_calls import pipeline, load_practice_config

router = APIRouter(prefix="/campaigns", tags=["outbound"])


async def _resolve_practice_id(user: dict) -> str:
    if user.get("practice_id"):
        return user["practice_id"]
    doc = await db.practices.find_one({}, {"_id": 0, "id": 1})
    if not doc:
        raise HTTPException(status_code=400, detail="No practice exists")
    return doc["id"]


async def _get_campaign(campaign_id: str, user: dict) -> dict:
    doc = await db.campaigns.find_one({"id": campaign_id, **practice_scope(user)}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Campaign not found")
    return doc


def _progress(doc: dict) -> dict:
    targets = doc.get("targets") or []
    called = sum(1 for t in targets if t["status"] == "called")
    retry = sum(1 for t in targets if t["status"] == "retry_pending")
    outcomes = {}
    for t in targets:
        if t.get("last_outcome"):
            outcomes[t["last_outcome"]] = outcomes.get(t["last_outcome"], 0) + 1
    return {"total_targets": len(targets), "called": called, "retry_pending": retry,
            "pending": len(targets) - called - retry, "outcome_breakdown": outcomes}


async def _build_targets(practice_id: str, contact_ids: list) -> list:
    targets = []
    for cid in dict.fromkeys(contact_ids):  # dedupe, keep order
        contact = await db.contacts.find_one({"id": cid, "practice_id": practice_id}, {"_id": 0})
        if not contact:
            continue
        targets.append({"contact_id": cid, "phone": contact.get("mobile") or contact.get("phone"),
                        "attempts": 0, "status": "pending", "last_outcome": None,
                        "last_call_id": None, "generation_mode": None,
                        "last_attempt_at": None, "next_retry_at": None})
    return targets


@router.get("")
async def list_campaigns(user: dict = Depends(get_current_user)):
    docs = await db.campaigns.find(practice_scope(user), {"_id": 0}).sort("created_at", -1).to_list(200)
    return [{**d, **_progress(d)} for d in docs]


@router.post("", status_code=201)
async def create_campaign(req: CampaignCreate, user: dict = Depends(require_roles(*MANAGER_ROLES))):
    pid = await _resolve_practice_id(user)
    if not req.contact_ids:
        raise HTTPException(status_code=422, detail="At least one target contact is required")
    script_text = req.script_text
    if req.script_id and not script_text:
        script = await db.scripts.find_one({"id": req.script_id, "practice_id": pid}, {"_id": 0})
        if not script:
            raise HTTPException(status_code=404, detail="Script not found")
        script_text = script["script_text"]
    campaign = Campaign(**req.model_dump(exclude={"contact_ids", "script_text"}),
                        script_text=script_text, practice_id=pid, created_by=user["id"])
    campaign.targets = await _build_targets(pid, req.contact_ids)
    if not campaign.targets:
        raise HTTPException(status_code=422, detail="No valid contacts found for the targets")
    if campaign.schedule_at:
        campaign.status = "scheduled"
    await db.campaigns.insert_one(dict(campaign.model_dump(mode="json")))
    await log_audit(user, "campaign_created", "campaign", entity_id=campaign.id,
                    metadata={"name": campaign.name, "targets": len(campaign.targets)})
    doc = campaign.model_dump(mode="json")
    return {**doc, **_progress(doc)}


async def _enrich_detail(doc: dict) -> dict:
    contact_ids = [t["contact_id"] for t in doc.get("targets") or []]
    contacts = {c["id"]: c async for c in db.contacts.find({"id": {"$in": contact_ids}}, {"_id": 0})}
    users = {u["id"]: u["name"] async for u in db.users.find({}, {"_id": 0, "id": 1, "name": 1})}
    targets = []
    for t in doc.get("targets") or []:
        c = contacts.get(t["contact_id"]) or {}
        name = (f"{c.get('first_name') or ''} {c.get('last_name') or ''}".strip()
                or c.get("business_name") or "Unknown")
        targets.append({**t, "contact_name": name})
    return {**doc, "targets": targets, **_progress(doc),
            "follow_up_assignee_name": users.get(doc.get("follow_up_assignee")),
            "created_by_name": users.get(doc.get("created_by"))}


@router.get("/{campaign_id}")
async def get_campaign(campaign_id: str, user: dict = Depends(get_current_user)):
    return await _enrich_detail(await _get_campaign(campaign_id, user))


@router.put("/{campaign_id}")
async def update_campaign(campaign_id: str, req: CampaignUpdate,
                          user: dict = Depends(require_roles(*MANAGER_ROLES))):
    doc = await _get_campaign(campaign_id, user)
    if doc["status"] not in ("draft", "scheduled", "paused"):
        raise HTTPException(status_code=409, detail=f"Cannot edit a {doc['status']} campaign")
    updates = req.model_dump(exclude_unset=True)
    contact_ids = updates.pop("contact_ids", None)
    if contact_ids is not None:
        if doc["status"] != "draft":
            raise HTTPException(status_code=409, detail="Targets can only be changed while the campaign is a draft")
        updates["targets"] = await _build_targets(doc["practice_id"], contact_ids)
    if updates.get("script_id") and not updates.get("script_text"):
        script = await db.scripts.find_one({"id": updates["script_id"]}, {"_id": 0})
        if script:
            updates["script_text"] = script["script_text"]
    updates["updated_at"] = datetime.now(timezone.utc).isoformat()
    await db.campaigns.update_one({"id": campaign_id}, {"$set": updates})
    await log_audit(user, "campaign_updated", "campaign", entity_id=campaign_id,
                    metadata={"fields": list(updates.keys())})
    return await _enrich_detail(await db.campaigns.find_one({"id": campaign_id}, {"_id": 0}))


@router.delete("/{campaign_id}")
async def delete_campaign(campaign_id: str, user: dict = Depends(require_roles(*MANAGER_ROLES))):
    doc = await _get_campaign(campaign_id, user)
    if doc["status"] == "running":
        raise HTTPException(status_code=409, detail="Pause or cancel the campaign before deleting")
    await db.campaigns.delete_one({"id": campaign_id})
    await log_audit(user, "campaign_deleted", "campaign", entity_id=campaign_id,
                    metadata={"name": doc["name"]})
    return {"ok": True}


@router.post("/{campaign_id}/run")
async def run_campaign_batch(campaign_id: str, user: dict = Depends(require_roles(*MANAGER_ROLES))):
    doc = await _get_campaign(campaign_id, user)
    if doc.get("voice_provider", "simulated") != "simulated":
        raise HTTPException(
            status_code=409,
            detail=f"Voice provider '{doc['voice_provider']}' is not connected (MOCKED placeholder). "
                   f"Switch the campaign to the Simulated provider to run it.")
    if doc["status"] in ("completed", "cancelled"):
        raise HTTPException(status_code=409, detail=f"Campaign is {doc['status']}")
    practice_doc = await db.practices.find_one({"id": doc["practice_id"]}, {"_id": 0})
    practice_cfg = await load_practice_config(practice_doc)
    result = await run_batch(db, doc, practice_cfg, pipeline, batch_size=BATCH_SIZE)
    await log_audit(user, "campaign_batch_run", "campaign", entity_id=campaign_id,
                    metadata={"processed": len(result["processed"]), "remaining": result["remaining"]})
    detail = await _enrich_detail(await db.campaigns.find_one({"id": campaign_id}, {"_id": 0}))
    return {**detail, "batch_result": result}


@router.post("/{campaign_id}/pause")
async def pause_campaign(campaign_id: str, user: dict = Depends(require_roles(*MANAGER_ROLES))):
    doc = await _get_campaign(campaign_id, user)
    if doc["status"] != "running":
        raise HTTPException(status_code=409, detail="Only running campaigns can be paused")
    await db.campaigns.update_one({"id": campaign_id}, {"$set": {"status": "paused"}})
    await log_audit(user, "campaign_paused", "campaign", entity_id=campaign_id)
    return await _enrich_detail(await db.campaigns.find_one({"id": campaign_id}, {"_id": 0}))


@router.post("/{campaign_id}/cancel")
async def cancel_campaign(campaign_id: str, user: dict = Depends(require_roles(*MANAGER_ROLES))):
    doc = await _get_campaign(campaign_id, user)
    if doc["status"] in ("completed", "cancelled"):
        raise HTTPException(status_code=409, detail=f"Campaign is already {doc['status']}")
    await db.campaigns.update_one({"id": campaign_id}, {"$set": {"status": "cancelled"}})
    await log_audit(user, "campaign_cancelled", "campaign", entity_id=campaign_id)
    return await _enrich_detail(await db.campaigns.find_one({"id": campaign_id}, {"_id": 0}))


@router.post("/parse-csv")
async def parse_csv(file: UploadFile = File(...), user: dict = Depends(require_roles(*MANAGER_ROLES))):
    """Map CSV rows (phone[, name]) to existing contacts by phone; create placeholder
    lead contacts for unknown numbers. Returns contact ids ready for campaign targets."""
    pid = await _resolve_practice_id(user)
    raw = (await file.read()).decode("utf-8", errors="ignore")
    if not raw.strip():
        raise HTTPException(status_code=422, detail="CSV file is empty")

    rows = []
    first_line = raw.strip().splitlines()[0].lower()
    if "phone" in first_line:
        reader = csv.DictReader(io.StringIO(raw))
        phone_key = next((k for k in reader.fieldnames or [] if "phone" in k.lower()), None)
        name_key = next((k for k in reader.fieldnames or [] if "name" in k.lower()), None)
        if not phone_key:
            raise HTTPException(status_code=422, detail="No phone column found in the CSV header")
        for r in reader:
            rows.append(((r.get(phone_key) or "").strip(), (r.get(name_key) or "").strip() if name_key else ""))
    else:
        for line in csv.reader(io.StringIO(raw)):
            if line:
                rows.append((line[0].strip(), line[1].strip() if len(line) > 1 else ""))

    matched, created, skipped = [], [], 0
    for phone, name in rows:
        norm = normalize_phone(phone)
        if not norm or len(norm) < 6:
            skipped += 1
            continue
        existing = await db.contacts.find_one(
            {"practice_id": pid, "$or": [{"phone_normalized": norm}, {"mobile_normalized": norm}]},
            {"_id": 0})
        if existing:
            display = (f"{existing.get('first_name') or ''} {existing.get('last_name') or ''}".strip()
                       or existing.get("business_name") or "Unnamed")
            matched.append({"id": existing["id"], "name": display, "phone": phone})
            continue
        parts = name.split() if name else []
        contact = Contact(
            first_name=parts[0] if parts else "CSV",
            last_name=" ".join(parts[1:]) if len(parts) > 1 else ("Contact" if not parts else ""),
            phone=phone, contact_type="lead", client_status="prospect",
            notes="Placeholder created from campaign CSV upload",
            practice_id=pid)
        doc = prepare_contact_derived_fields(contact.model_dump(mode="json"))
        await db.contacts.insert_one(dict(doc))
        created.append({"id": contact.id, "name": name or f"CSV Contact ({phone})", "phone": phone})

    await log_audit(user, "campaign_csv_parsed", "campaign",
                    metadata={"rows": len(rows), "matched": len(matched),
                              "created": len(created), "skipped": skipped})
    return {"matched": matched, "created": created, "total_rows": len(rows), "skipped": skipped}
