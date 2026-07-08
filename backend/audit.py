"""Audit logging foundation. Viewer UI comes in a later phase."""
import uuid
from datetime import datetime, timezone

from database import db


async def log_audit(user, action: str, entity_type: str, entity_id: str = None, metadata: dict = None):
    """Record an audit event. `user` may be None (e.g. failed login)."""
    await db.audit_logs.insert_one({
        "id": str(uuid.uuid4()),
        "user_id": user.get("id") if user else None,
        "user_email": user.get("email") if user else None,
        "practice_id": user.get("practice_id") if user else None,
        "action": action,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "metadata": metadata or {},
    })
