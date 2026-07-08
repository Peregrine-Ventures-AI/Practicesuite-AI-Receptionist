"""Calendar provider abstraction layer.

InternalCalendarProvider is the real (DB-backed) provider. Google/Outlook are
API-ready MOCKED stubs that surface clean "not connected" states until
credentials are supplied in a later phase.
"""
from abc import ABC, abstractmethod


class ProviderNotConnectedError(Exception):
    pass


class CalendarProvider(ABC):
    name = "abstract"

    @abstractmethod
    async def get_events(self, staff_id: str, date_from: str, date_to: str) -> list: ...

    @abstractmethod
    async def create_event(self, staff_id: str, event: dict) -> dict: ...

    @abstractmethod
    async def update_event(self, staff_id: str, event_id: str, event: dict) -> dict: ...

    @abstractmethod
    async def delete_event(self, staff_id: str, event_id: str) -> bool: ...

    async def start_auth_flow(self, staff_id: str) -> dict:
        """OAuth stub — overridden by external providers."""
        raise ProviderNotConnectedError(f"{self.name} does not require auth")


class InternalCalendarProvider(CalendarProvider):
    """Real provider backed by the appointments collection."""
    name = "internal"

    def __init__(self, db):
        self.db = db

    async def get_events(self, staff_id, date_from, date_to):
        return await self.db.appointments.find(
            {"staff_id": staff_id, "start": {"$gte": date_from, "$lt": date_to}}, {"_id": 0}).to_list(500)

    async def create_event(self, staff_id, event):
        await self.db.appointments.insert_one(dict(event))
        return event

    async def update_event(self, staff_id, event_id, event):
        await self.db.appointments.update_one({"id": event_id}, {"$set": event})
        return event

    async def delete_event(self, staff_id, event_id):
        result = await self.db.appointments.delete_one({"id": event_id})
        return result.deleted_count > 0


class _ExternalStub(CalendarProvider):
    """MOCKED external provider: every call raises a clean not-connected error."""
    display_name = "External"

    def _fail(self):
        raise ProviderNotConnectedError(
            f"{self.display_name} integration requires API credentials — coming soon")

    async def get_events(self, staff_id, date_from, date_to):
        self._fail()

    async def create_event(self, staff_id, event):
        self._fail()

    async def update_event(self, staff_id, event_id, event):
        self._fail()

    async def delete_event(self, staff_id, event_id):
        self._fail()

    async def start_auth_flow(self, staff_id):
        self._fail()


class GoogleCalendarProvider(_ExternalStub):
    name = "google"
    display_name = "Google Calendar"


class OutlookCalendarProvider(_ExternalStub):
    name = "outlook"
    display_name = "Outlook Calendar"


EXTERNAL_PROVIDERS = {
    "google": GoogleCalendarProvider(),
    "outlook": OutlookCalendarProvider(),
}
