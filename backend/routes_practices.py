"""Practice routes. Settings changes restricted to admin roles (enforced at API level)."""
from typing import List

from fastapi import APIRouter, HTTPException, Depends

from database import db
from models import Practice, PracticeUpdate
from auth import get_current_user, require_roles, ROLE_SUPER_ADMIN, ADMIN_ROLES
from audit import log_audit

router = APIRouter(prefix="/practices", tags=["practices"])


@router.get("", response_model=List[Practice])
async def list_practices(user: dict = Depends(require_roles(ROLE_SUPER_ADMIN))):
    docs = await db.practices.find({}, {"_id": 0}).to_list(200)
    return [Practice(**d) for d in docs]


@router.get("/current", response_model=Practice)
async def get_current_practice(user: dict = Depends(get_current_user)):
    practice_id = user.get("practice_id")
    if not practice_id:
        # Super admin has no practice context; return the first practice for convenience
        doc = await db.practices.find_one({}, {"_id": 0})
    else:
        doc = await db.practices.find_one({"id": practice_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Practice not found")
    return Practice(**doc)


@router.put("/current", response_model=Practice)
async def update_current_practice(req: PracticeUpdate, user: dict = Depends(require_roles(*ADMIN_ROLES))):
    practice_id = user.get("practice_id")
    if not practice_id:
        doc = await db.practices.find_one({}, {"_id": 0})
        if not doc:
            raise HTTPException(status_code=404, detail="Practice not found")
        practice_id = doc["id"]
    updates = {k: v for k, v in req.model_dump(exclude_unset=True).items() if v is not None}
    if updates:
        await db.practices.update_one({"id": practice_id}, {"$set": updates})
        await log_audit(user, "practice_updated", "practice", entity_id=practice_id,
                        metadata={"fields": list(updates.keys())})
    doc = await db.practices.find_one({"id": practice_id}, {"_id": 0})
    return Practice(**doc)
