"""Calendar connections (Google/Outlook are API-ready MOCKED stubs)."""
from typing import List

from fastapi import APIRouter, Depends, HTTPException

from database import db
from models import CalendarConnection
from auth import get_current_user
from calendar_providers import EXTERNAL_PROVIDERS, ProviderNotConnectedError

router = APIRouter(prefix="/calendar", tags=["calendar"])


@router.get("/connections", response_model=List[CalendarConnection])
async def list_connections(user: dict = Depends(get_current_user)):
    stored = {c["provider"]: c async for c in db.calendar_connections.find(
        {"staff_id": user["id"]}, {"_id": 0})}
    result = []
    for provider in EXTERNAL_PROVIDERS:
        doc = stored.get(provider) or {"staff_id": user["id"], "provider": provider, "status": "not_connected"}
        result.append(CalendarConnection(**doc))
    return result


@router.post("/connections/{provider}/connect", response_model=CalendarConnection)
async def connect_provider(provider: str, user: dict = Depends(get_current_user)):
    impl = EXTERNAL_PROVIDERS.get(provider)
    if not impl:
        raise HTTPException(status_code=404, detail="Unknown calendar provider")
    try:
        await impl.start_auth_flow(user["id"])
    except ProviderNotConnectedError as e:
        # MOCKED: surface a clean not-connected state until credentials exist
        return CalendarConnection(staff_id=user["id"], provider=provider,
                                  status="not_connected", message=str(e))
    return CalendarConnection(staff_id=user["id"], provider=provider, status="connected")
