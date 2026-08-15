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
    # Outbound campaign outcomes (Phase 5)
    answered = "answered"
    no_answer = "no_answer"
    voicemail_left = "voicemail_left"
    promised_payment = "promised_payment"
    disputed_invoice = "disputed_invoice"
    wrong_number = "wrong_number"
    follow_up_required = "follow_up_required"
    documents_promised = "documents_promised"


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
    preferred_callback_time: Optional[str] = None
    preferred_contact_method: Optional[str] = None


class CallAnalysis(BaseModel):
    """Strict structured output produced by the LLM pipeline."""
    model_config = ConfigDict(extra="ignore")

    # 8-20 turns enforced via LLM prompt for inbound sims; outbound templated calls
    # (voicemail=1 turn, no_answer=0) are legitimately shorter, so no hard min here.
    transcript: List[TranscriptTurn] = Field(max_length=40)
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
    kb_sources_used: List[str] = Field(default_factory=list)
    kb_gap: Optional[str] = None  # topic the KB could not answer (Phase 6 gap reports)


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
    campaign_id: Optional[str] = None
    generation_mode: Optional[str] = None  # "llm" | "template" for simulated outbound calls
    kb_sources: List[dict] = Field(default_factory=list)      # [{id, title, used}]
    rules_applied: List[dict] = Field(default_factory=list)   # [{id, name, action}]
    external_call_id: Optional[str] = None  # correlation id from live voice-provider webhooks
    recording_url: Optional[str] = None
    model_used: Optional[str] = None  # "provider/model" that generated this call (LLM calls only)
    # computed server-side against practice settings.ai.confidence_threshold (not stored)
    low_confidence_review: Optional[bool] = None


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
    active: bool = True


class UserUpdate(BaseModel):
    name: Optional[str] = None
    role: Optional[Role] = None
    title: Optional[str] = None
    active: Optional[bool] = None
    password: Optional[str] = Field(default=None, min_length=8)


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
    whatsapp_opt_in: bool = True


class ContactCreate(ContactBase):
    pass


class ContactUpdate(BaseModel):
    whatsapp_opt_in: Optional[bool] = None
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
    escalation_type: Optional[str] = None
    preferred_callback_time: Optional[str] = None
    preferred_contact_method: Optional[str] = None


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
    escalation_type: Optional[str] = None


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


# ---------------- Phase 4: Knowledge Base, Scripts & Rules ----------------

ArticleStatus = Literal["draft", "pending_approval", "approved", "archived"]


class KBCategory(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    practice_id: str
    name: str


class ArticleAttachment(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    filename: str
    content_type: str
    size: int
    extracted: bool = False
    extraction_note: Optional[str] = None
    extracted_text: Optional[str] = None
    uploaded_at: str


class ArticleBase(BaseModel):
    title: str = Field(min_length=1)
    category_id: Optional[str] = None
    body: str = ""
    tags: List[str] = Field(default_factory=list)
    effective_date: Optional[str] = None  # YYYY-MM-DD; None = always effective
    internal_notes: Optional[str] = None  # NEVER sent to the AI
    ai_readable: bool = True


class ArticleCreate(ArticleBase):
    pass


class ArticleUpdate(BaseModel):
    title: Optional[str] = None
    category_id: Optional[str] = None
    body: Optional[str] = None
    tags: Optional[List[str]] = None
    effective_date: Optional[str] = None
    internal_notes: Optional[str] = None
    ai_readable: Optional[bool] = None


class Article(ArticleBase):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    practice_id: str
    status: ArticleStatus = "draft"
    version: int = 1
    created_by: Optional[str] = None
    approved_by: Optional[str] = None
    attachments: List[ArticleAttachment] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ArticleListItem(Article):
    category_name: Optional[str] = None


class ArticleListResponse(BaseModel):
    items: List[ArticleListItem]
    total: int
    page: int
    pages: int


class ArticleVersion(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    article_id: str
    version: int
    title: str
    body: str
    tags: List[str] = Field(default_factory=list)
    edited_by: Optional[str] = None
    edited_by_name: Optional[str] = None
    edited_at: str


ActiveStatus = Literal["active", "inactive"]


class ScriptBase(BaseModel):
    name: str = Field(min_length=1)
    trigger_context: str = ""
    script_text: str = Field(min_length=1)
    status: ActiveStatus = "active"


class ScriptCreate(ScriptBase):
    pass


class ScriptUpdate(BaseModel):
    name: Optional[str] = None
    trigger_context: Optional[str] = None
    script_text: Optional[str] = None
    status: Optional[ActiveStatus] = None


class Script(ScriptBase):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    practice_id: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


RuleTriggerType = Literal["call_category", "keyword", "caller_type", "after_hours"]
RuleActionType = Literal["escalate_to_role", "escalate_to_assigned_accountant", "take_message",
                         "book_appointment", "answer_from_kb", "set_priority",
                         "create_urgent_task", "use_script"]


class RuleBase(BaseModel):
    name: str = Field(min_length=1)
    trigger_type: RuleTriggerType
    trigger_value: str = ""  # category name(s) / comma-separated keywords / caller type
    condition_description: str = ""
    action: RuleActionType
    action_params: dict = Field(default_factory=dict)  # {role, priority, script_name}
    status: ActiveStatus = "active"


class RuleCreate(RuleBase):
    pass


class RuleUpdate(BaseModel):
    name: Optional[str] = None
    trigger_type: Optional[RuleTriggerType] = None
    trigger_value: Optional[str] = None
    condition_description: Optional[str] = None
    action: Optional[RuleActionType] = None
    action_params: Optional[dict] = None
    status: Optional[ActiveStatus] = None


class Rule(RuleBase):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    practice_id: str
    priority_order: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class RuleReorderRequest(BaseModel):
    ordered_ids: List[str]


# ---------------- Phase 5: Outbound Campaigns & WhatsApp ----------------

CampaignType = Literal["invoice_reminder", "overdue_invoice", "appointment_reminder",
                       "missing_documents", "tax_return_info", "bas_lodgement",
                       "engagement_letter", "onboarding", "ato_payment_plan", "general_checkin"]
CampaignStatus = Literal["draft", "scheduled", "running", "completed", "paused", "cancelled"]
VoiceProviderType = Literal["simulated", "elevenlabs", "retell"]
FallbackChannel = Literal["none", "sms", "email", "whatsapp"]


class CampaignTarget(BaseModel):
    model_config = ConfigDict(extra="ignore")
    contact_id: str
    phone: Optional[str] = None
    attempts: int = 0
    status: Literal["pending", "retry_pending", "called"] = "pending"
    last_outcome: Optional[str] = None
    last_call_id: Optional[str] = None
    generation_mode: Optional[str] = None  # "llm" | "template"
    last_attempt_at: Optional[str] = None
    next_retry_at: Optional[str] = None


class CampaignBase(BaseModel):
    name: str = Field(min_length=1)
    campaign_type: CampaignType
    script_id: Optional[str] = None      # pick from Scripts module
    script_text: Optional[str] = None    # or custom text
    voice_provider: VoiceProviderType = "simulated"
    schedule_at: Optional[str] = None    # None = run now (manually)
    max_attempts: int = Field(default=2, ge=1, le=5)
    retry_interval_minutes: int = Field(default=60, ge=5)
    fallback_channel: FallbackChannel = "none"  # recorded only — MOCKED
    follow_up_assignee: Optional[str] = None


class CampaignCreate(CampaignBase):
    contact_ids: List[str] = Field(default_factory=list)


class CampaignUpdate(BaseModel):
    name: Optional[str] = None
    campaign_type: Optional[CampaignType] = None
    script_id: Optional[str] = None
    script_text: Optional[str] = None
    voice_provider: Optional[VoiceProviderType] = None
    schedule_at: Optional[str] = None
    max_attempts: Optional[int] = None
    retry_interval_minutes: Optional[int] = None
    fallback_channel: Optional[FallbackChannel] = None
    follow_up_assignee: Optional[str] = None
    contact_ids: Optional[List[str]] = None


class Campaign(CampaignBase):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    practice_id: str
    status: CampaignStatus = "draft"
    targets: List[CampaignTarget] = Field(default_factory=list)
    created_by: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


WAConversationStatus = Literal["open", "pending_ai", "pending_staff", "resolved"]


class WAMessage(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    direction: Literal["inbound", "outbound"]
    sender: str  # "client" | "ai" | staff display name
    text: str
    timestamp: str
    status: str = "simulated"  # all messaging is SIMULATED — no WhatsApp Business API


class WAConversation(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    practice_id: str
    contact_id: Optional[str] = None
    phone: str
    status: WAConversationStatus = "open"
    assigned_to: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    linked_task_ids: List[str] = Field(default_factory=list)
    consent_opt_in: bool = True  # used when there is no linked contact
    messages: List[WAMessage] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    last_message_at: Optional[str] = None


class WAConversationListItem(WAConversation):
    contact_name: Optional[str] = None
    assigned_to_name: Optional[str] = None
    opt_in: bool = True  # effective opt-in (contact-level wins)


class WATemplate(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    practice_id: str
    name: str
    body: str
    approval_status: Literal["draft", "approved"] = "draft"
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


SimulateCallResponse.model_rebuild()
