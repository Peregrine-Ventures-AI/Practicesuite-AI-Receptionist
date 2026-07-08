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
