"""Outbound campaign execution engine (simulated voice provider).

Batches of 5 targets per run. Up to 3 calls per batch are generated live by the
LLM pipeline (direction=outbound); the rest get templated-variation transcripts.
Which mode produced a call is marked via generation_mode ("llm" | "template").
no_answer / voicemail outcomes are rolled BEFORE generation and never consume
LLM budget; they schedule a retry while attempts remain.
"""
import random
import logging
from datetime import datetime, timezone, timedelta

from models import CallAnalysis, CallRecord, SimulateCallRequest, Task
from call_pipeline import PipelineError
from llm_config import current_llm
from task_engine import resolve_assignee, create_notification, DUE_OFFSET_DAYS

logger = logging.getLogger(__name__)

BATCH_SIZE = 5
LLM_BUDGET_PER_BATCH = 3
NO_CONNECT_RATE = 0.3

CAMPAIGN_LABELS = {
    "invoice_reminder": "Invoice reminder", "overdue_invoice": "Overdue invoice",
    "appointment_reminder": "Appointment reminder", "missing_documents": "Missing documents",
    "tax_return_info": "Tax return info", "bas_lodgement": "BAS lodgement",
    "engagement_letter": "Engagement letter", "onboarding": "Onboarding",
    "ato_payment_plan": "ATO payment plan", "general_checkin": "General check-in",
}

CAMPAIGN_CATEGORY = {
    "invoice_reminder": "invoice_payment_enquiry", "overdue_invoice": "invoice_payment_enquiry",
    "appointment_reminder": "tax_return_appointment", "missing_documents": "document_request",
    "tax_return_info": "tax_return_appointment", "bas_lodgement": "bas_appointment",
    "engagement_letter": "compliance_enquiry", "onboarding": "new_client_enquiry",
    "ato_payment_plan": "ato_debt_enquiry", "general_checkin": "existing_client_enquiry",
}

PURPOSES = {
    "invoice_reminder": "a friendly reminder about an outstanding invoice on your account",
    "overdue_invoice": "a courtesy call about an invoice that's now a little overdue",
    "appointment_reminder": "a reminder about your upcoming appointment with us",
    "missing_documents": "a quick follow-up on some documents we're still waiting on",
    "tax_return_info": "a quick update regarding your tax return",
    "bas_lodgement": "a friendly reminder that your BAS lodgement is coming up",
    "engagement_letter": "a follow-up on the engagement letter we sent you",
    "onboarding": "a welcome call to help finish setting up your client file",
    "ato_payment_plan": "a check-in about your ATO payment plan",
    "general_checkin": "a general check-in from the practice",
}

# Follow-up outcomes -> (escalation_type, task priority)
FOLLOWUP_OUTCOMES = {
    "disputed_invoice": ("billing_follow_up", "high"),
    "callback_requested": ("general_callback", "normal"),
    "escalated": ("urgent_callback", "high"),
    "follow_up_required": ("admin_follow_up", "normal"),
}

TEMPLATE_OUTCOMES = ["promised_payment", "answered", "callback_requested",
                     "follow_up_required", "documents_promised", "disputed_invoice", "wrong_number"]
TEMPLATE_WEIGHTS = [0.28, 0.22, 0.16, 0.12, 0.10, 0.07, 0.05]

ENDINGS = {
    "promised_payment": {
        "turns": [("Caller", "Oh gosh, that completely slipped my mind — apologies. I'll pay it online this week."),
                  ("AI", "No problem at all, {first} — it happens! I'll pop a note on the account. Would you like me to resend the invoice by email just in case?"),
                  ("Caller", "Yes please, that'd be great."),
                  ("AI", "Done. Thanks so much for your time, and have a lovely day.")],
        "summary": "{name} acknowledged the outstanding matter and committed to paying this week. Invoice re-send by email offered and accepted.",
        "sentiment": "positive", "priority": "normal",
        "actions": ["Note payment promised this week", "Resend invoice by email"],
    },
    "answered": {
        "turns": [("Caller", "Thanks for letting me know — all good on my end."),
                  ("AI", "Wonderful. If anything comes up, you can always reach us on 02 9555 0100. Thanks, {first}!")],
        "summary": "{name} answered and acknowledged the reminder. No further action required.",
        "sentiment": "positive", "priority": "low",
        "actions": ["Reminder delivered — no follow-up needed"],
    },
    "callback_requested": {
        "turns": [("Caller", "I'm actually in the middle of something — could someone call me back tomorrow morning?"),
                  ("AI", "Of course, {first}. I'll arrange a callback for tomorrow morning on this number. Thanks for your time!")],
        "summary": "{name} was busy and asked for a callback tomorrow morning. Callback scheduled with the team.",
        "sentiment": "neutral", "priority": "normal",
        "actions": ["Arrange callback tomorrow morning"],
    },
    "follow_up_required": {
        "turns": [("Caller", "I think there might be a mix-up — I need to check my records first."),
                  ("AI", "That's completely fine, {first}. I'll note that on the account and someone from the team will follow up with you in a few days.")],
        "summary": "{name} needs to check their records before responding. Team follow-up required in a few days.",
        "sentiment": "neutral", "priority": "normal",
        "actions": ["Follow up with the client in a few days"],
    },
    "documents_promised": {
        "turns": [("Caller", "Ah yes, the documents — I'll scan and send them over this weekend."),
                  ("AI", "Perfect, {first}. You can email them or use our secure portal. Thanks so much!")],
        "summary": "{name} promised to send the outstanding documents this weekend via email or portal.",
        "sentiment": "positive", "priority": "normal",
        "actions": ["Expect documents by early next week", "Chase if not received"],
    },
    "disputed_invoice": {
        "turns": [("Caller", "Actually, I don't think that invoice is right — I was quoted something different."),
                  ("AI", "I'm sorry for the confusion, {first} — I won't debate the details on this call. I'll have our client services team review the invoice and call you back personally, usually within one business day."),
                  ("Caller", "Okay, I'd appreciate that."),
                  ("AI", "Thank you for flagging it. We'll be in touch very soon.")],
        "summary": "{name} disputed the invoice amount, referencing a different quote. No details argued on the call; review and personal callback promised.",
        "sentiment": "negative", "priority": "high",
        "actions": ["Review disputed invoice against the engagement quote", "Personal callback within one business day"],
    },
    "wrong_number": {
        "turns": [("Caller", "Sorry, I think you've got the wrong number — there's no one here by that name."),
                  ("AI", "My apologies for the interruption — I'll correct our records. Have a good day.")],
        "summary": "Wrong number — the person reached was not {name}. Contact record needs a phone number review.",
        "sentiment": "neutral", "priority": "low",
        "actions": ["Verify and update the contact's phone number"],
    },
}


def build_template_analysis(campaign_type: str, script_text: str, contact_name: str,
                            outcome: str, phone: str = None) -> CallAnalysis:
    """Deterministic templated-variation transcript for non-LLM campaign calls."""
    name = contact_name or "the client"
    first = (contact_name or "there").split()[0]
    purpose = PURPOSES.get(campaign_type, "a quick call from the practice")

    if outcome == "no_answer":
        return CallAnalysis(
            transcript=[], summary=f"Outbound call to {name} — no answer after several rings.",
            action_summary=["Retry the call if attempts remain"],
            category=CAMPAIGN_CATEGORY.get(campaign_type, "other"), outcome="no_answer",
            sentiment="neutral", priority="low", confidence_score=1.0,
            duration_seconds=random.randint(10, 25),
            extracted_entities={"names": [name], "phones": [phone] if phone else []},
            suggested_actions=[])
    if outcome == "voicemail_left":
        vm = (f"Hi, this is Ava calling from KV Tax & Accounting for {name}. Sorry we missed you — "
              f"I was calling about {purpose}. Please call us back on 02 9555 0100 whenever suits. Thank you!")
        return CallAnalysis(
            transcript=[{"speaker": "AI", "text": vm}],
            summary=f"Outbound call to {name} went to voicemail; a polite message about {purpose} was left with a callback number.",
            action_summary=["Voicemail left", "Retry if attempts remain"],
            category=CAMPAIGN_CATEGORY.get(campaign_type, "other"), outcome="voicemail_left",
            sentiment="neutral", priority="low", confidence_score=1.0,
            duration_seconds=random.randint(30, 55),
            extracted_entities={"names": [name], "phones": [phone] if phone else []},
            suggested_actions=[])

    ending = ENDINGS[outcome]
    opening = [
        ("AI", f"Good morning, this is Ava calling from KV Tax & Accounting. Am I speaking with {name}?"),
        ("Caller", "Yes, speaking — hi."),
        ("AI", (script_text or f"Lovely! It's just {purpose} — nothing to worry about at all.").strip()[:280]),
    ]
    transcript = [{"speaker": s, "text": t.format(first=first, name=name)} for s, t in opening + ending["turns"]]
    return CallAnalysis(
        transcript=transcript,
        summary=ending["summary"].format(first=first, name=name),
        action_summary=ending["actions"],
        category=CAMPAIGN_CATEGORY.get(campaign_type, "other"),
        outcome=outcome, sentiment=ending["sentiment"], priority=ending["priority"],
        confidence_score=round(random.uniform(0.86, 0.97), 2),
        duration_seconds=random.randint(60, 200),
        extracted_entities={"names": [name], "phones": [phone] if phone else [],
                            "invoice_related": campaign_type in ("invoice_reminder", "overdue_invoice")},
        suggested_actions=[])


def _outbound_scenario(campaign: dict, contact_name: str) -> str:
    label = CAMPAIGN_LABELS.get(campaign["campaign_type"], campaign["campaign_type"])
    purpose = PURPOSES.get(campaign["campaign_type"], "a courtesy call")
    script = (campaign.get("script_text") or "").strip()
    script_line = f' Use this call script as the tone/wording guide: "{script[:400]}".' if script else ""
    return (f"OUTBOUND campaign call ({label}): The AI receptionist calls {contact_name or 'a client'} "
            f"on behalf of KV Tax & Accounting about {purpose}. The callee answers the phone.{script_line}")


OUTBOUND_CONTEXT = """This is an OUTBOUND campaign call made by the AI.
- Keep it 6-14 turns, natural and brief. Confirm identity before any detail. Polite, warm, NEVER threatening or pushy.
- The "outcome" field MUST be one of: answered, promised_payment, callback_requested, disputed_invoice, wrong_number, follow_up_required, documents_promised, escalated. Pick whichever the conversation realistically produced.
- Do not book appointments (no slots are offered on this call)."""


async def _create_followup_task(db, campaign: dict, record: CallRecord, contact: dict, outcome: str):
    esc_type, prio = FOLLOWUP_OUTCOMES[outcome]
    assignee = campaign.get("follow_up_assignee") or await resolve_assignee(
        db, campaign["practice_id"], "reception_manager", contact)
    if not assignee:
        return None
    due = (datetime.now(timezone.utc) + timedelta(days=DUE_OFFSET_DAYS.get(prio, 3))).date().isoformat()
    task = Task(
        title=f"Campaign follow-up ({outcome.replace('_', ' ')}): {record.caller_name or 'contact'}",
        description=record.summary,
        action_type="callback" if outcome == "callback_requested" else "follow_up_invoice" if outcome == "disputed_invoice" else "callback",
        escalation_type=esc_type,
        contact_id=record.contact_id,
        source_call_id=record.id,
        assigned_to=assignee, due_date=due, priority=prio, status="assigned",
        practice_id=campaign["practice_id"], created_by=None)
    await db.tasks.insert_one(dict(task.model_dump(mode="json")))
    await create_notification(
        db, user_id=assignee, practice_id=campaign["practice_id"], ntype="task_assigned",
        title=f"Campaign follow-up: {record.caller_name or 'contact'}",
        body=f"Outcome '{outcome.replace('_', ' ')}' from campaign \"{campaign['name']}\".",
        entity_type="task", entity_id=task.id)
    return task


async def run_batch(db, campaign: dict, practice_cfg, pipeline, batch_size: int = BATCH_SIZE) -> dict:
    """Process the next batch of pending/retry targets. Mutates + persists the campaign."""
    now = datetime.now(timezone.utc)
    targets = campaign["targets"]
    batch = [i for i, t in enumerate(targets) if t["status"] in ("pending", "retry_pending")][:batch_size]
    llm_budget = LLM_BUDGET_PER_BATCH
    llm = await current_llm(db, campaign["practice_id"])
    results = []
    if batch:  # mark running immediately so polling UIs reflect the live batch
        await db.campaigns.update_one({"id": campaign["id"]}, {"$set": {"status": "running"}})

    for i in batch:
        t = targets[i]
        contact = await db.contacts.find_one({"id": t["contact_id"]}, {"_id": 0}) or {}
        name = (f"{contact.get('first_name') or ''} {contact.get('last_name') or ''}".strip()
                or contact.get("business_name") or "Unknown contact")
        phone = t.get("phone") or contact.get("mobile") or contact.get("phone")

        mode = "template"
        if random.random() < NO_CONNECT_RATE:
            outcome = random.choice(["no_answer", "voicemail_left"])
            analysis = build_template_analysis(campaign["campaign_type"], campaign.get("script_text"),
                                               name, outcome, phone)
        else:
            analysis = None
            if llm_budget > 0:
                req = SimulateCallRequest(scenario=_outbound_scenario(campaign, name),
                                          caller_name=name, caller_phone=phone, direction="outbound")
                try:
                    analysis = await pipeline.simulate(req, practice_cfg, extra_context=OUTBOUND_CONTEXT, llm=llm)
                    mode = "llm"
                    llm_budget -= 1
                except PipelineError as e:
                    logger.warning("Campaign LLM generation failed, falling back to template: %s", e)
            if analysis is None:
                outcome = random.choices(TEMPLATE_OUTCOMES, weights=TEMPLATE_WEIGHTS)[0]
                analysis = build_template_analysis(campaign["campaign_type"], campaign.get("script_text"),
                                                   name, outcome, phone)
        outcome = analysis.outcome.value if hasattr(analysis.outcome, "value") else analysis.outcome

        record = CallRecord(
            **analysis.model_dump(exclude={"booked_slot_id", "kb_sources_used"}),
            scenario=_outbound_scenario(campaign, name),
            caller_name=name, caller_phone=phone, direction="outbound",
            practice_id=campaign["practice_id"], contact_id=contact.get("id"),
            assigned_to=campaign.get("follow_up_assignee"),
            answered=outcome not in ("no_answer", "voicemail_left"),
            campaign_id=campaign["id"], generation_mode=mode,
            model_used=f"{llm[0]}/{llm[1]}" if mode == "llm" else None)
        await db.calls.insert_one(dict(record.model_dump(mode="json")))

        task = None
        if outcome in FOLLOWUP_OUTCOMES:
            task = await _create_followup_task(db, campaign, record, contact, outcome)

        t["attempts"] = t.get("attempts", 0) + 1
        t["last_outcome"] = outcome
        t["last_call_id"] = record.id
        t["generation_mode"] = mode
        t["last_attempt_at"] = now.isoformat()
        if outcome in ("no_answer", "voicemail_left") and t["attempts"] < campaign.get("max_attempts", 2):
            t["status"] = "retry_pending"
            t["next_retry_at"] = (now + timedelta(minutes=campaign.get("retry_interval_minutes", 60))).isoformat()
        else:
            t["status"] = "called"
            t["next_retry_at"] = None
        results.append({"contact_id": t["contact_id"], "contact_name": name, "outcome": outcome,
                        "generation_mode": mode, "call_id": record.id,
                        "task_created": bool(task)})
        # persist per-target so the frontend progress bar can poll live during the batch
        await db.campaigns.update_one(
            {"id": campaign["id"]},
            {"$set": {"targets": targets, "updated_at": datetime.now(timezone.utc).isoformat()}})

    remaining = sum(1 for t in targets if t["status"] in ("pending", "retry_pending"))
    campaign["status"] = "completed" if remaining == 0 else "running"
    campaign["updated_at"] = now.isoformat()
    await db.campaigns.update_one({"id": campaign["id"]},
                                  {"$set": {"targets": targets, "status": campaign["status"],
                                            "updated_at": campaign["updated_at"]}})
    return {"processed": results, "remaining": remaining, "status": campaign["status"]}
