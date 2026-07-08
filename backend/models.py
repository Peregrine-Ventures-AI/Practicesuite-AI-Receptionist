"""Pydantic models for the AI Receptionist call simulation pipeline."""
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Literal, Optional
from enum import Enum
import uuid
from datetime import datetime, timezone


class CallCategory(str, Enum):
    new_client_enquiry = "new_client_enquiry"
    existing_client_enquiry = "existing_client_enquiry"
    tax_return_appointment = "tax_return_appointment"
    bas_appointment = "bas_appointment"
    bookkeeping_enquiry = "bookkeeping_enquiry"
    payroll_enquiry = "payroll_enquiry"
    smsf_enquiry = "smsf_enquiry"
    compliance_enquiry = "compliance_enquiry"
    ato_debt_enquiry = "ato_debt_enquiry"
    document_request = "document_request"
    invoice_payment_enquiry = "invoice_payment_enquiry"
    complaint = "complaint"
    urgent_matter = "urgent_matter"
    supplier_call = "supplier_call"
    spam = "spam"
    other = "other"


class CallOutcome(str, Enum):
    resolved = "resolved"
    appointment_booked = "appointment_booked"
    message_taken = "message_taken"
    escalated = "escalated"
    callback_requested = "callback_requested"
    no_action = "no_action"


class Sentiment(str, Enum):
    positive = "positive"
    neutral = "neutral"
    negative = "negative"
    frustrated = "frustrated"


class Priority(str, Enum):
    low = "low"
    normal = "normal"
    high = "high"
    urgent = "urgent"


class ActionType(str, Enum):
    callback = "callback"
    send_email = "send_email"
    review_tax_question = "review_tax_question"
    follow_up_invoice = "follow_up_invoice"
    request_documents = "request_documents"
    book_appointment = "book_appointment"
    escalate_to_accountant = "escalate_to_accountant"
    update_client_record = "update_client_record"
    review_urgent = "review_urgent"


class TranscriptTurn(BaseModel):
    speaker: Literal["AI", "Caller"]
    text: str = Field(min_length=1)


class ExtractedEntities(BaseModel):
    names: List[str] = Field(default_factory=list)
    phones: List[str] = Field(default_factory=list)
    emails: List[str] = Field(default_factory=list)
    dates: List[str] = Field(default_factory=list)
    documents_requested: List[str] = Field(default_factory=list)
    appointment_intent: bool = False
    invoice_related: bool = False


class SuggestedAction(BaseModel):
    action_type: ActionType
    title: str
    priority: Priority
    notes: str = ""


class CallAnalysis(BaseModel):
    """Strict structured output produced by the LLM pipeline."""
    model_config = ConfigDict(extra="ignore")

    transcript: List[TranscriptTurn] = Field(min_length=8, max_length=20)
    summary: str = Field(min_length=10)
    action_summary: List[str] = Field(default_factory=list)
    category: CallCategory
    outcome: CallOutcome
    sentiment: Sentiment
    priority: Priority
    confidence_score: float = Field(ge=0.0, le=1.0)
    duration_seconds: int = Field(gt=0)
    extracted_entities: ExtractedEntities
    suggested_actions: List[SuggestedAction] = Field(default_factory=list)
    booked_slot_id: Optional[str] = None


class SimulateCallRequest(BaseModel):
    scenario: str = Field(min_length=3)
    caller_name: Optional[str] = None
    caller_phone: Optional[str] = None
    direction: str = "inbound"


class CallRecord(CallAnalysis):
    """Persisted call document (UUID id, not Mongo ObjectId)."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    scenario: str
    caller_name: Optional[str] = None
    caller_phone: Optional[str] = None
    direction: str = "inbound"
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    practice_id: Optional[str] = None
    contact_id: Optional[str] = None
    assigned_to: Optional[str] = None
    answered: bool = True
    source_provider: str = "simulated"
    tags: List[str] = Field(default_factory=list)
    internal_notes: Optional[str] = None
    reviewed: bool = False
    appointment_id: Optional[str] = None


# ---------------- Phase 1: Auth, Practices, Contacts, Audit ----------------

Role = Literal["super_admin", "practice_admin", "reception_manager", "accountant", "staff"]


class UserPublic(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    email: str
    name: str
    role: Role
    practice_id: Optional[str] = None
    title: Optional[str] = None


class UserCreate(BaseModel):
    email: str
    password: str = Field(min_length=8)
    name: str
    role: Role
    title: Optional[str] = None
    practice_id: Optional[str] = None  # super_admin may set; practice_admin's own is forced


class LoginRequest(BaseModel):
    email: str
    password: str


class LoginResponse(BaseModel):
    token: str
    user: UserPublic


class Practice(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    trading_name: Optional[str] = None
    abn: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    website: Optional[str] = None
    address: Optional[str] = None
    opening_hours: Optional[str] = None
    timezone: str = "Australia/Sydney"
    settings: dict = Field(default_factory=dict)


class PracticeUpdate(BaseModel):
    name: Optional[str] = None
    trading_name: Optional[str] = None
    abn: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    website: Optional[str] = None
    address: Optional[str] = None
    opening_hours: Optional[str] = None
    timezone: Optional[str] = None
    settings: Optional[dict] = None


ContactType = Literal["client", "lead", "supplier", "unknown"]
ClientStatus = Literal["active", "prospect", "inactive", "archived"]
EntityType = Literal["individual", "company", "sole_trader", "trust", "partnership", "smsf"]
ContactMethod = Literal["phone", "email", "sms", "whatsapp"]


class ContactBase(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    business_name: Optional[str] = None
    abn: Optional[str] = None
    acn: Optional[str] = None
    phone: Optional[str] = None
    mobile: Optional[str] = None
    email: Optional[str] = None
    contact_type: ContactType = "lead"
    client_status: ClientStatus = "prospect"
    entity_type: EntityType = "individual"
    spouse_partner_id: Optional[str] = None
    assigned_accountant_id: Optional[str] = None
    preferred_contact_method: ContactMethod = "phone"
    notes: Optional[str] = None


class ContactCreate(ContactBase):
    pass


class ContactUpdate(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    business_name: Optional[str] = None
    abn: Optional[str] = None
    acn: Optional[str] = None
    phone: Optional[str] = None
    mobile: Optional[str] = None
    email: Optional[str] = None
    contact_type: Optional[ContactType] = None
    client_status: Optional[ClientStatus] = None
    entity_type: Optional[EntityType] = None
    spouse_partner_id: Optional[str] = None
    assigned_accountant_id: Optional[str] = None
    preferred_contact_method: Optional[ContactMethod] = None
    notes: Optional[str] = None


class Contact(ContactBase):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    practice_id: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    cancellation_count: Optional[int] = None  # enriched on GET /contacts/{id}


class ContactListResponse(BaseModel):
    items: List[Contact]
    total: int
    page: int
    pages: int


class ContactMatchResponse(BaseModel):
    matched: bool
    match_type: Literal["existing_client", "lead", "supplier", "unknown"]
    matched_on: Optional[Literal["phone", "email", "name"]] = None
    contact: Optional[Contact] = None


# ---------------- Phase 2: Calls inbox, Tasks, Notifications ----------------

class CallUpdate(BaseModel):
    summary: Optional[str] = None
    internal_notes: Optional[str] = None
    reviewed: Optional[bool] = None
    assigned_to: Optional[str] = None
    tags: Optional[List[str]] = None
    contact_id: Optional[str] = None


class CallInboxItem(CallRecord):
    open_tasks_count: int = 0
    contact_name: Optional[str] = None
    contact_type: Optional[str] = None
    assigned_to_name: Optional[str] = None


class CallListResponse(BaseModel):
    items: List[CallInboxItem]
    total: int
    page: int
    pages: int


TaskStatus = Literal["new", "assigned", "in_progress", "waiting_on_client",
                     "waiting_on_staff", "completed", "closed", "cancelled"]


class TaskBase(BaseModel):
    title: str = Field(min_length=1)
    description: Optional[str] = None
    action_type: Optional[str] = None
    contact_id: Optional[str] = None
    source_call_id: Optional[str] = None
    assigned_to: Optional[str] = None
    due_date: Optional[str] = None  # ISO date (YYYY-MM-DD)
    priority: Priority = Priority.normal
    status: TaskStatus = "new"
    tags: List[str] = Field(default_factory=list)
    internal_notes: Optional[str] = None


class TaskCreate(TaskBase):
    pass


class TaskUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    action_type: Optional[str] = None
    contact_id: Optional[str] = None
    assigned_to: Optional[str] = None
    due_date: Optional[str] = None
    priority: Optional[Priority] = None
    status: Optional[TaskStatus] = None
    tags: Optional[List[str]] = None
    internal_notes: Optional[str] = None


class Task(TaskBase):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    practice_id: Optional[str] = None
    created_by: Optional[str] = None
    completion_date: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class TaskListResponse(BaseModel):
    items: List[Task]
    total: int
    page: int
    pages: int


class SimulateCallResponse(BaseModel):
    call: CallRecord
    tasks: List[Task]
    appointment: Optional["Appointment"] = None


class Notification(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    user_id: str
    practice_id: Optional[str] = None
    type: str
    title: str
    body: str = ""
    entity_type: Optional[str] = None
    entity_id: Optional[str] = None
    read: bool = False
    created_at: datetime


class NotificationListResponse(BaseModel):
    items: List[Notification]
    unread_count: int


# ---------------- Phase 3: Appointments & Calendar ----------------

LocationOption = Literal["phone", "video_zoom", "video_meet", "video_teams", "in_office"]
AppointmentStatus = Literal["scheduled", "confirmed", "completed", "cancelled", "rescheduled", "no_show"]


class AppointmentTypeBase(BaseModel):
    name: str = Field(min_length=1)
    duration_minutes: int = Field(gt=0, le=480)
    buffer_before_minutes: int = Field(default=0, ge=0, le=120)
    buffer_after_minutes: int = Field(default=0, ge=0, le=120)
    location_options: List[LocationOption] = Field(default_factory=lambda: ["phone"])
    color: str = "#10B981"
    active: bool = True
    description: Optional[str] = None


class AppointmentTypeCreate(AppointmentTypeBase):
    pass


class AppointmentTypeUpdate(BaseModel):
    name: Optional[str] = None
    duration_minutes: Optional[int] = Field(default=None, gt=0, le=480)
    buffer_before_minutes: Optional[int] = Field(default=None, ge=0, le=120)
    buffer_after_minutes: Optional[int] = Field(default=None, ge=0, le=120)
    location_options: Optional[List[LocationOption]] = None
    color: Optional[str] = None
    active: Optional[bool] = None
    description: Optional[str] = None


class AppointmentType(AppointmentTypeBase):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    practice_id: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class AvailabilityWindow(BaseModel):
    start: str  # "09:00"
    end: str    # "17:00"


class StaffAvailability(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    practice_id: str
    staff_id: str
    weekly: dict = Field(default_factory=dict)  # {"0": [{start,end}], ... "6": []}


class AvailabilityBlockCreate(BaseModel):
    staff_id: str
    date: str  # YYYY-MM-DD
    start_time: Optional[str] = None  # whole day if omitted
    end_time: Optional[str] = None
    reason: Optional[str] = None


class AvailabilityBlock(AvailabilityBlockCreate):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    practice_id: str


class AppointmentBase(BaseModel):
    contact_id: str
    staff_id: str
    appointment_type_id: str
    start: str  # UTC ISO
    end: Optional[str] = None  # computed from type duration if omitted
    status: AppointmentStatus = "scheduled"
    location: LocationOption = "phone"
    meeting_link: Optional[str] = None
    notes: Optional[str] = None


class AppointmentCreate(AppointmentBase):
    pass


class AppointmentUpdate(BaseModel):
    status: Optional[AppointmentStatus] = None
    location: Optional[LocationOption] = None
    meeting_link: Optional[str] = None
    notes: Optional[str] = None
    staff_id: Optional[str] = None


class Appointment(AppointmentBase):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    practice_id: str
    calendar_provider: str = "internal"
    external_event_id: Optional[str] = None
    sync_status: str = "internal_only"
    created_by: str = "ai"  # "ai" or user id
    source_call_id: Optional[str] = None
    rescheduled_from: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class AppointmentListItem(Appointment):
    contact_name: Optional[str] = None
    staff_name: Optional[str] = None
    type_name: Optional[str] = None
    type_color: Optional[str] = None
    created_by_name: Optional[str] = None


class AppointmentListResponse(BaseModel):
    items: List[AppointmentListItem]
    total: int
    page: int
    pages: int


class RescheduleRequest(BaseModel):
    start: str  # UTC ISO
    staff_id: Optional[str] = None


class SlotResponse(BaseModel):
    date: str
    timezone: str
    slots: List[dict]


class CalendarConnection(BaseModel):
    model_config = ConfigDict(extra="ignore")
    staff_id: str
    provider: str
    status: str = "not_connected"
    last_synced_at: Optional[str] = None
    message: Optional[str] = None


SimulateCallResponse.model_rebuild()
