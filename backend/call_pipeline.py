"""Call simulation / processing pipeline.

Voice-provider-agnostic call processing layer. Phase 0 simulates the
entire call via LLM; later phases will feed real transcripts from a
voice provider into the same analysis path, so keep all LLM interaction
behind this service class.
"""
import json
import logging
import re
import uuid

from emergentintegrations.llm.chat import LlmChat, UserMessage
from pydantic import ValidationError

from models import CallAnalysis, SimulateCallRequest
from practice_config import PracticeConfig

logger = logging.getLogger(__name__)


class PipelineError(Exception):
    """Raised when the pipeline cannot produce valid structured output."""


JSON_SCHEMA_SPEC = """{
  "transcript": [{"speaker": "AI" | "Caller", "text": "string"}],   // 8 to 20 turns, aim for 10-14, first turn is always the AI greeting
  "summary": "string",                    // 2-3 sentence summary of the call
  "action_summary": ["string"],           // short bullet-style list of actions needed
  "category": "new_client_enquiry" | "existing_client_enquiry" | "tax_return_appointment" | "bas_appointment" | "bookkeeping_enquiry" | "payroll_enquiry" | "smsf_enquiry" | "compliance_enquiry" | "ato_debt_enquiry" | "document_request" | "invoice_payment_enquiry" | "complaint" | "urgent_matter" | "supplier_call" | "spam" | "other",
  "outcome": "resolved" | "appointment_booked" | "message_taken" | "escalated" | "callback_requested" | "no_action" | "answered" | "no_answer" | "voicemail_left" | "promised_payment" | "disputed_invoice" | "wrong_number" | "follow_up_required" | "documents_promised",   // outbound-only values are listed after "no_action"; use them ONLY for outbound campaign calls
  "sentiment": "positive" | "neutral" | "negative" | "frustrated",
  "priority": "low" | "normal" | "high" | "urgent",
  "confidence_score": 0.0-1.0,            // float, how confident the classification is
  "duration_seconds": integer,            // plausible call duration for this transcript (e.g. 90-420)
  "extracted_entities": {
    "names": ["string"], "phones": ["string"], "emails": ["string"], "dates": ["string"],
    "documents_requested": ["string"], "appointment_intent": boolean, "invoice_related": boolean
  },
  "suggested_actions": [{
    "action_type": "callback" | "send_email" | "review_tax_question" | "follow_up_invoice" | "request_documents" | "book_appointment" | "escalate_to_accountant" | "update_client_record" | "review_urgent",
    "title": "string", "priority": "low" | "normal" | "high" | "urgent", "notes": "string",
    "preferred_callback_time": "string|null",   // only if the caller mentioned a preferred time (e.g. "tomorrow morning")
    "preferred_contact_method": "string|null"   // only if mentioned: phone/email/sms/whatsapp
  }],
  "booked_slot_id": "slot_1" | null,      // id of the offered slot actually booked during the call (only from the provided list), else null
  "kb_sources_used": ["KB1"],             // list of [KBn] knowledge base ids actually used to answer, [] if none
  "kb_gap": "string|null"                 // if the caller asked something the knowledge base could NOT answer, a short topic phrase describing the missing knowledge (e.g. "crypto staking in SMSF audit treatment"), else null
}"""


class CallSimulationPipeline:
    """LLM-powered call simulation producing strict structured output."""

    def __init__(self, api_key: str, provider: str, model: str, practice: PracticeConfig):
        self.api_key = api_key
        self.provider = provider
        self.model = model
        self.practice = practice

    def _system_message(self, practice: PracticeConfig = None) -> str:
        p = practice or self.practice
        return f"""You simulate realistic phone calls to an Australian accounting practice and produce structured analysis of them.

{p.to_prompt_block()}

THE AI RECEPTIONIST PERSONA (the "AI" speaker in the transcript):
- Warm, professional, efficient. Answers as "KV Tax & Accounting".
- Greets, identifies the caller (name, and phone number if not known), understands their need, and resolves or escalates appropriately.
- Can: book/reschedule appointments with staff, take messages, answer general questions about services/hours/process, log document requests, note invoice queries.

HARD GUARDRAILS (never violate):
1. The AI receptionist NEVER gives personalised tax, financial or legal advice. Not even general-sounding advice applied to the caller's situation.
2. The AI NEVER guesses or makes up an answer. If it does not know, it says so.
3. If the caller asks a complex or personalised tax question, the AI politely explains it cannot advise on that, takes a detailed message, and promises a callback from the accountant (Karthik). In that case the "outcome" field MUST be exactly "escalated" or "message_taken" — never "resolved" or "callback_requested".
4. For angry or frustrated callers, the AI stays calm, acknowledges the concern, and escalates or takes a message rather than arguing.

OUTBOUND CALLS (when the scenario says the call is outbound):
- The AI is MAKING the call on behalf of the practice. It greets, introduces itself and the practice, confirms it is speaking with the right person BEFORE discussing any details, states the purpose politely, and records the response.
- Payment/invoice reminders are always polite and never threatening — mention the invoice only generally (no amounts unless provided), offer to resend it, offer help, accept the caller's response gracefully.
- Use ONLY the outbound outcome values (answered, no_answer, voicemail_left, promised_payment, callback_requested, disputed_invoice, wrong_number, follow_up_required, documents_promised, escalated) for outbound calls.

OUTPUT RULES:
- Respond with a SINGLE raw JSON object only. No markdown, no code fences, no commentary before or after.
- The JSON must match the schema exactly (correct enum values, correct types).
- The transcript must be a natural, realistic multi-turn phone conversation of 8 to 20 turns, alternating naturally, starting with the AI's greeting."""

    def _build_user_prompt(self, req: SimulateCallRequest, extra_context: str = None) -> str:
        caller_bits = []
        if req.caller_name:
            caller_bits.append(f"Caller name: {req.caller_name}")
        if req.caller_phone:
            caller_bits.append(f"Caller phone: {req.caller_phone}")
        caller_info = "\n".join(caller_bits) if caller_bits else "Caller identity: not provided (the AI should ask for it)."
        extra_block = f"\n{extra_context}\n" if extra_context else ""
        return f"""Simulate this {req.direction} phone call scenario and analyse it:

SCENARIO: {req.scenario}
{caller_info}
{extra_block}
Return ONLY a raw JSON object matching this schema:
{JSON_SCHEMA_SPEC}"""

    async def _call_llm(self, user_prompt: str, practice: PracticeConfig = None,
                        llm: tuple = None) -> str:
        provider, model = llm or (self.provider, self.model)
        chat = LlmChat(
            api_key=self.api_key,
            session_id=f"call-sim-{uuid.uuid4()}",
            system_message=self._system_message(practice),
        ).with_model(provider, model)
        response = await chat.send_message(UserMessage(text=user_prompt))
        return response if isinstance(response, str) else str(response)

    @staticmethod
    def _extract_json(raw: str) -> dict:
        text = raw.strip()
        # Strip markdown code fences if present
        fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, re.DOTALL)
        if fence:
            text = fence.group(1).strip()
        # Fall back to the outermost JSON object
        if not text.startswith("{"):
            start, end = text.find("{"), text.rfind("}")
            if start == -1 or end == -1:
                raise ValueError("No JSON object found in LLM response")
            text = text[start:end + 1]
        return json.loads(text)

    async def simulate(self, req: SimulateCallRequest, practice: PracticeConfig = None,
                       extra_context: str = None, llm: tuple = None) -> CallAnalysis:
        """Run the simulation. Retries once on malformed LLM output.
        `practice` overrides the static default (fed from the DB per-call).
        `extra_context` injects request-scoped context (e.g. real appointment slots).
        `llm` overrides the default (provider, model) pair — e.g. Anthropic Claude."""
        prompt = self._build_user_prompt(req, extra_context)
        last_error = None
        for attempt in range(2):
            if attempt == 0:
                current_prompt = prompt
            else:
                current_prompt = (
                    f"{prompt}\n\nIMPORTANT: Your previous response was invalid "
                    f"({last_error}). Return ONLY a single raw JSON object exactly "
                    f"matching the schema. No markdown fences, no extra text."
                )
            try:
                raw = await self._call_llm(current_prompt, practice, llm=llm)
                data = self._extract_json(raw)
                return CallAnalysis.model_validate(data)
            except (json.JSONDecodeError, ValueError, ValidationError) as e:
                last_error = str(e)[:500]
                logger.warning("Attempt %d: malformed LLM output: %s", attempt + 1, last_error)
        raise PipelineError(f"LLM returned malformed output after retry: {last_error}")
