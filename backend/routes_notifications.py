"""In-app notifications (polled by the frontend; channel-agnostic records)."""
from fastapi import APIRouter, HTTPException, Depends

from database import db
from models import NotificationListResponse, Notification
from auth import get_current_user

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=NotificationListResponse)
async def list_notifications(user: dict = Depends(get_current_user), unread_only: bool = False, limit: int = 50):
    query = {"user_id": user["id"]}
    unread_count = await db.notifications.count_documents({**query, "read": False})
    if unread_only:
        query["read"] = False
    docs = (await db.notifications.find(query, {"_id": 0})
            .sort("created_at", -1).to_list(min(limit, 100)))
    return NotificationListResponse(items=[Notification(**d) for d in docs], unread_count=unread_count)


@router.post("/{notification_id}/read")
async def mark_read(notification_id: str, user: dict = Depends(get_current_user)):
    result = await db.notifications.update_one(
        {"id": notification_id, "user_id": user["id"]}, {"$set": {"read": True}})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Notification not found")
    return {"ok": True}


@router.post("/read-all")
async def mark_all_read(user: dict = Depends(get_current_user)):
    await db.notifications.update_many({"user_id": user["id"], "read": False}, {"$set": {"read": True}})
    return {"ok": True}
