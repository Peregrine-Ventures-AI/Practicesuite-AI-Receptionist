"""Phase 6 seeds: default AI/compliance/hours settings + kb_gap backfill.

Idempotent — settings keys are only added when missing; kb_gap topics are only
backfilled when no call carries one yet (so the Knowledge Gaps report has data
on first view).
"""

KB_GAP_TOPICS = [
    "Crypto staking rewards in SMSF audits",
    "Division 7A loan repayment rules",
    "Foreign income tax offsets for dual residents",
]


async def seed_phase6(db, practice_id: str):
    from routes_settings import DEFAULT_AI, DEFAULT_COMPLIANCE, DEFAULT_HOURS, _compile_hours

    practice = await db.practices.find_one({"id": practice_id}, {"_id": 0})
    settings = practice.get("settings") or {}
    updates = {}
    if "ai" not in settings:
        updates["settings.ai"] = DEFAULT_AI
    if "compliance" not in settings:
        updates["settings.compliance"] = DEFAULT_COMPLIANCE
    if "opening_hours_detail" not in settings:
        updates["settings.opening_hours_detail"] = DEFAULT_HOURS
        if not practice.get("opening_hours"):
            updates["opening_hours"] = _compile_hours(DEFAULT_HOURS)
    if updates:
        await db.practices.update_one({"id": practice_id}, {"$set": updates})

    if await db.calls.count_documents({"practice_id": practice_id,
                                       "kb_gap": {"$nin": [None, ""]}}) == 0:
        cursor = db.calls.find(
            {"practice_id": practice_id, "outcome": {"$in": ["message_taken", "escalated"]},
             "direction": "inbound"},
            {"_id": 0, "id": 1}).sort("created_at", -1).limit(len(KB_GAP_TOPICS))
        i = 0
        async for call in cursor:
            await db.calls.update_one({"id": call["id"]}, {"$set": {"kb_gap": KB_GAP_TOPICS[i]}})
            i += 1
