"""Call routes: simulation (auth + rate limited), listing, retrieval.

Visibility rules:
- super_admin: all calls, all practices
- practice_admin / reception_manager: all calls in own practice
- accountant / staff: only calls assigned to them (assigned_to == user id)
"""
import os
import time
from collections import defaultdict, deque
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Depends

from database import db
from models import SimulateCallRequest, CallRecord
from practice_config import DEFAULT_PRACTICE
from call_pipeline import CallSimulationPipeline, PipelineError
from auth import get_current_user, require_roles, MANAGER_ROLES, ROLE_SUPER_ADMIN, ROLE_PRACTICE_ADMIN, ROLE_RECEPTION_MANAGER
from audit import log_audit
from contact_matching import find_contact_match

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


@router.post("/simulate/call", response_model=CallRecord)
async def simulate_call(req: SimulateCallRequest, user: dict = Depends(require_roles(*MANAGER_ROLES))):
    _check_rate_limit(user["id"])
    try:
        analysis = await pipeline.simulate(req)
    except PipelineError as e:
        raise HTTPException(status_code=502, detail=str(e))

    practice_id = user.get("practice_id")
    if not practice_id:
        first = await db.practices.find_one({}, {"_id": 0, "id": 1})
        practice_id = first["id"] if first else None

    contact_id = None
    if req.caller_phone or req.caller_name:
        match, _, _ = await find_contact_match(practice_id, phone=req.caller_phone, name=req.caller_name)
        if match:
            contact_id = match["id"]

    record = CallRecord(
        **analysis.model_dump(),
        scenario=req.scenario,
        caller_name=req.caller_name,
        caller_phone=req.caller_phone,
        direction=req.direction,
        practice_id=practice_id,
        contact_id=contact_id,
    )
    await db.calls.insert_one(dict(record.model_dump(mode="json")))
    await log_audit(user, "call_simulated", "call", entity_id=record.id, metadata={"scenario": req.scenario})
    return record


@router.get("/calls", response_model=List[CallRecord])
async def list_calls(user: dict = Depends(get_current_user), contact_id: Optional[str] = None, limit: int = 50):
    query = _call_visibility(user)
    if contact_id:
        query["contact_id"] = contact_id
    docs = await db.calls.find(query, {"_id": 0}).sort("created_at", -1).to_list(min(limit, 200))
    return [CallRecord.model_validate(d) for d in docs]


@router.get("/calls/{call_id}", response_model=CallRecord)
async def get_call(call_id: str, user: dict = Depends(get_current_user)):
    doc = await db.calls.find_one({"id": call_id, **_call_visibility(user)}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Call not found")
    return CallRecord.model_validate(doc)
