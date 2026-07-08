"""Scripts & Rules: CRUD + rule reordering.

Scripts: reception_manager and above manage.
Rules: practice_admin and above manage; everyone can read.
"""
from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, HTTPException, Depends

from database import db
from models import (Script, ScriptCreate, ScriptUpdate,
                    Rule, RuleCreate, RuleUpdate, RuleReorderRequest)
from auth import get_current_user, require_roles, practice_scope, MANAGER_ROLES, ADMIN_ROLES
from audit import log_audit

router = APIRouter(tags=["scripts-rules"])


async def _resolve_practice_id(user: dict) -> str:
    if user.get("practice_id"):
        return user["practice_id"]
    doc = await db.practices.find_one({}, {"_id": 0, "id": 1})
    if not doc:
        raise HTTPException(status_code=400, detail="No practice exists")
    return doc["id"]


# ---------------- Scripts ----------------

@router.get("/scripts", response_model=List[Script])
async def list_scripts(user: dict = Depends(get_current_user)):
    docs = await db.scripts.find(practice_scope(user), {"_id": 0}).sort("name", 1).to_list(100)
    return [Script(**d) for d in docs]


@router.post("/scripts", response_model=Script, status_code=201)
async def create_script(req: ScriptCreate, user: dict = Depends(require_roles(*MANAGER_ROLES))):
    pid = await _resolve_practice_id(user)
    script = Script(**req.model_dump(), practice_id=pid)
    await db.scripts.insert_one(dict(script.model_dump(mode="json")))
    await log_audit(user, "script_created", "script", entity_id=script.id, metadata={"name": script.name})
    return script


@router.put("/scripts/{script_id}", response_model=Script)
async def update_script(script_id: str, req: ScriptUpdate,
                        user: dict = Depends(require_roles(*MANAGER_ROLES))):
    existing = await db.scripts.find_one({"id": script_id, **practice_scope(user)}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Script not found")
    updates = req.model_dump(exclude_unset=True)
    updates["updated_at"] = datetime.now(timezone.utc).isoformat()
    await db.scripts.update_one({"id": script_id}, {"$set": updates})
    await log_audit(user, "script_updated", "script", entity_id=script_id,
                    metadata={"fields": list(updates.keys())})
    return Script(**{**existing, **updates})


@router.delete("/scripts/{script_id}")
async def delete_script(script_id: str, user: dict = Depends(require_roles(*MANAGER_ROLES))):
    result = await db.scripts.delete_one({"id": script_id, **practice_scope(user)})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Script not found")
    await log_audit(user, "script_deleted", "script", entity_id=script_id)
    return {"ok": True}


# ---------------- Rules ----------------

@router.get("/rules", response_model=List[Rule])
async def list_rules(user: dict = Depends(get_current_user)):
    docs = await db.rules.find(practice_scope(user), {"_id": 0}).sort("priority_order", 1).to_list(100)
    return [Rule(**d) for d in docs]


@router.post("/rules", response_model=Rule, status_code=201)
async def create_rule(req: RuleCreate, user: dict = Depends(require_roles(*ADMIN_ROLES))):
    pid = await _resolve_practice_id(user)
    count = await db.rules.count_documents({"practice_id": pid})
    rule = Rule(**req.model_dump(), practice_id=pid, priority_order=count + 1)
    await db.rules.insert_one(dict(rule.model_dump(mode="json")))
    await log_audit(user, "rule_created", "rule", entity_id=rule.id, metadata={"name": rule.name})
    return rule


@router.put("/rules/{rule_id}", response_model=Rule)
async def update_rule(rule_id: str, req: RuleUpdate, user: dict = Depends(require_roles(*ADMIN_ROLES))):
    existing = await db.rules.find_one({"id": rule_id, **practice_scope(user)}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Rule not found")
    updates = req.model_dump(exclude_unset=True)
    updates["updated_at"] = datetime.now(timezone.utc).isoformat()
    await db.rules.update_one({"id": rule_id}, {"$set": updates})
    await log_audit(user, "rule_updated", "rule", entity_id=rule_id,
                    metadata={"fields": list(updates.keys())})
    return Rule(**{**existing, **updates})


@router.delete("/rules/{rule_id}")
async def delete_rule(rule_id: str, user: dict = Depends(require_roles(*ADMIN_ROLES))):
    result = await db.rules.delete_one({"id": rule_id, **practice_scope(user)})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Rule not found")
    await log_audit(user, "rule_deleted", "rule", entity_id=rule_id)
    return {"ok": True}


@router.post("/rules/reorder", response_model=List[Rule])
async def reorder_rules(req: RuleReorderRequest, user: dict = Depends(require_roles(*ADMIN_ROLES))):
    pid = await _resolve_practice_id(user)
    for i, rule_id in enumerate(req.ordered_ids, 1):
        await db.rules.update_one({"id": rule_id, "practice_id": pid},
                                  {"$set": {"priority_order": i}})
    await log_audit(user, "rules_reordered", "rule", metadata={"count": len(req.ordered_ids)})
    docs = await db.rules.find({"practice_id": pid}, {"_id": 0}).sort("priority_order", 1).to_list(100)
    return [Rule(**d) for d in docs]
