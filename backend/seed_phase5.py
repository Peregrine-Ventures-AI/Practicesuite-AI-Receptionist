"""Phase 5 seeds: 2 outbound campaigns (1 completed w/ mixed outcomes, 1 draft),
5 WhatsApp conversations, 5 templates, compliance settings, 1 opted-out contact.

Idempotent: each collection seeds only when empty for the practice.
"""
import uuid
from datetime import datetime, timezone, timedelta

from models import CallRecord, Task
from campaign_engine import build_template_analysis, _outbound_scenario


def _msg(direction, sender, text, hours_ago):
    return {
        "id": str(uuid.uuid4()), "direction": direction, "sender": sender, "text": text,
        "timestamp": (datetime.now(timezone.utc) - timedelta(hours=hours_ago)).isoformat(),
        "status": "simulated",
    }


async def seed_phase5(db, practice_id: str, user_ids: dict, email_to_id: dict):
    now = datetime.now(timezone.utc)
    sarah = user_ids["manager@kvtax.com.au"]
    karthik = user_ids["karthik@kvtax.com.au"]

    # ---------- Campaigns ----------
    if await db.campaigns.count_documents({"practice_id": practice_id}) == 0:
        script = await db.scripts.find_one({"practice_id": practice_id, "name": "Invoice reminder"}, {"_id": 0})
        script_text = script["script_text"] if script else None

        outcomes = [
            ("michael@traninteriors.com.au", "promised_payment"),
            ("maria@bellavistacafe.com.au", "voicemail_left"),
            ("james.ocallaghan@me.com", "disputed_invoice"),
            ("grace.papas@hotmail.com", "callback_requested"),
            ("liam.fitz@fitzgeraldgroup.com.au", "answered"),
        ]
        targets = []
        campaign_id = str(uuid.uuid4())
        campaign_doc = {
            "id": campaign_id, "practice_id": practice_id,
            "name": "July invoice reminders", "campaign_type": "invoice_reminder",
            "script_id": script["id"] if script else None, "script_text": script_text,
            "voice_provider": "simulated", "schedule_at": None,
            "max_attempts": 2, "retry_interval_minutes": 60,
            "fallback_channel": "email", "follow_up_assignee": sarah,
            "status": "completed", "created_by": sarah,
            "created_at": (now - timedelta(days=3)).isoformat(),
            "updated_at": (now - timedelta(days=3)).isoformat(),
        }
        for email, outcome in outcomes:
            cid = email_to_id.get(email)
            if not cid:
                continue
            contact = await db.contacts.find_one({"id": cid}, {"_id": 0})
            name = (f"{contact.get('first_name', '')} {contact.get('last_name', '')}".strip()
                    or contact.get("business_name") or "Client")
            phone = contact.get("mobile") or contact.get("phone")
            analysis = build_template_analysis("invoice_reminder", script_text, name, outcome, phone)
            record = CallRecord(
                **analysis.model_dump(exclude={"booked_slot_id", "kb_sources_used"}),
                scenario=_outbound_scenario(campaign_doc, name),
                caller_name=name, caller_phone=phone, direction="outbound",
                practice_id=practice_id, contact_id=cid, assigned_to=sarah,
                answered=outcome not in ("no_answer", "voicemail_left"),
                campaign_id=campaign_id, generation_mode="template")
            record.created_at = now - timedelta(days=3, minutes=len(targets) * 7)
            await db.calls.insert_one(dict(record.model_dump(mode="json")))
            targets.append({
                "contact_id": cid, "phone": phone,
                "attempts": 2 if outcome == "voicemail_left" else 1,
                "status": "called", "last_outcome": outcome, "last_call_id": record.id,
                "generation_mode": "template",
                "last_attempt_at": record.created_at.isoformat(), "next_retry_at": None})
            if outcome == "disputed_invoice":
                task = Task(
                    title=f"Campaign follow-up (disputed invoice): {name}",
                    description=record.summary, action_type="follow_up_invoice",
                    escalation_type="billing_follow_up", contact_id=cid,
                    source_call_id=record.id, assigned_to=sarah,
                    due_date=(now - timedelta(days=2)).date().isoformat(),
                    priority="high", status="assigned", practice_id=practice_id, seed_tag="phase5")
                await db.tasks.insert_one(dict(task.model_dump(mode="json")))
        campaign_doc["targets"] = targets
        await db.campaigns.insert_one(dict(campaign_doc))

        # Draft appointment-reminder campaign
        draft_targets = []
        for email in ("emma.wilson@outlook.com.au", "maria@bellavistacafe.com.au",
                      "liam.fitz@fitzgeraldgroup.com.au"):
            cid = email_to_id.get(email)
            if not cid:
                continue
            contact = await db.contacts.find_one({"id": cid}, {"_id": 0})
            draft_targets.append({
                "contact_id": cid, "phone": contact.get("mobile") or contact.get("phone"),
                "attempts": 0, "status": "pending", "last_outcome": None, "last_call_id": None,
                "generation_mode": None, "last_attempt_at": None, "next_retry_at": None})
        appt_script = await db.scripts.find_one(
            {"practice_id": practice_id, "name": "Callback message"}, {"_id": 0})
        await db.campaigns.insert_one({
            "id": str(uuid.uuid4()), "practice_id": practice_id,
            "name": "August appointment reminders", "campaign_type": "appointment_reminder",
            "script_id": None,
            "script_text": "I'm calling with a friendly reminder about your upcoming appointment with us. Would you like me to confirm, or does the time need to change?",
            "voice_provider": "simulated", "schedule_at": None,
            "max_attempts": 2, "retry_interval_minutes": 120,
            "fallback_channel": "sms", "follow_up_assignee": sarah,
            "status": "draft", "targets": draft_targets, "created_by": sarah,
            "created_at": now.isoformat(), "updated_at": now.isoformat()})

    # ---------- WhatsApp templates ----------
    if await db.wa_templates.count_documents({"practice_id": practice_id}) == 0:
        templates = [
            ("Greeting", "Hi {name}! Thanks for messaging KV Tax & Accounting. How can we help today?", "approved"),
            ("Appointment reminder", "Hi {name}, a friendly reminder about your appointment with {staff} on {date} at {time}. Reply YES to confirm or call 02 9555 0100 to reschedule.", "approved"),
            ("Invoice reminder", "Hi {name}, just a gentle reminder that invoice {invoice} is awaiting payment. Happy to resend it or answer any questions!", "approved"),
            ("Document request", "Hi {name}, we're still missing a few documents to finish your work: {documents}. You can send them here or via the secure portal. Thanks!", "approved"),
            ("Onboarding", "Welcome to KV Tax & Accounting, {name}! We'll guide you through onboarding — first up, we'll need photo ID and your TFN via our secure portal.", "draft"),
        ]
        for name, body, status in templates:
            await db.wa_templates.insert_one({
                "id": str(uuid.uuid4()), "practice_id": practice_id, "name": name,
                "body": body, "approval_status": status,
                "created_at": now.isoformat(), "updated_at": now.isoformat()})

    # ---------- Compliance settings + opted-out contact ----------
    practice = await db.practices.find_one({"id": practice_id}, {"_id": 0})
    if "whatsapp" not in (practice.get("settings") or {}):
        await db.practices.update_one({"id": practice_id}, {"$set": {"settings.whatsapp": {
            "require_template_approval": True,
            "note": "All WhatsApp messaging is SIMULATED — not connected to the WhatsApp Business API."}}})
    mark_id = email_to_id.get("mark.nguyen@bigpond.com")
    if mark_id:
        await db.contacts.update_one({"id": mark_id, "whatsapp_opt_in": {"$ne": False}},
                                     {"$set": {"whatsapp_opt_in": False}})

    # ---------- Conversations ----------
    if await db.wa_conversations.count_documents({"practice_id": practice_id}) == 0:
        async def contact_phone(email):
            cid = email_to_id.get(email)
            if not cid:
                return None, None
            c = await db.contacts.find_one({"id": cid}, {"_id": 0})
            return cid, (c.get("mobile") or c.get("phone") or "0400 000 000")

        convos = []

        cid, phone = await contact_phone("emma.wilson@outlook.com.au")
        if cid:
            convos.append({
                "contact_id": cid, "phone": phone, "status": "pending_staff", "assigned_to": sarah,
                "tags": ["documents"], "linked_task_ids": [], "consent_opt_in": True,
                "messages": [
                    _msg("inbound", "client", "Hi! Just checking what documents I need to send over for my tax return?", 26),
                    _msg("outbound", "ai", "Hi Emma! For your individual return we'll need your income statement, deduction receipts and private health statement. You can send them here or via the secure portal.", 25),
                    _msg("inbound", "client", "Great — one more thing, do I need my spouse's details too?", 2),
                ]})

        cid, phone = await contact_phone("michael@traninteriors.com.au")
        if cid:
            convos.append({
                "contact_id": cid, "phone": phone, "status": "resolved", "assigned_to": sarah,
                "tags": ["bas"], "linked_task_ids": [], "consent_opt_in": True,
                "messages": [
                    _msg("inbound", "client", "Hey, has my BAS been lodged for the quarter?", 50),
                    _msg("outbound", "Sarah Mitchell", "Hi Michael! Yes — lodged yesterday and the confirmation is in your portal. Payment reference is on the BAS itself.", 49),
                    _msg("inbound", "client", "Perfect, thanks Sarah!", 48),
                    _msg("outbound", "Sarah Mitchell", "Anytime! Have a great week.", 48),
                ]})

        cid, phone = await contact_phone("grace.papas@hotmail.com")
        if cid:
            task = Task(title="WhatsApp follow-up: Grace Papadopoulos",
                        description="Chasing the rental property statements Grace promised to send.",
                        action_type="request_documents", escalation_type="missing_documents",
                        contact_id=cid, assigned_to=sarah,
                        due_date=now.date().isoformat(), priority="normal", status="assigned",
                        practice_id=practice_id, created_by=sarah, seed_tag="phase5")
            await db.tasks.insert_one(dict(task.model_dump(mode="json")))
            convos.append({
                "contact_id": cid, "phone": phone, "status": "open", "assigned_to": sarah,
                "tags": ["documents", "rental"], "linked_task_ids": [task.id], "consent_opt_in": True,
                "messages": [
                    _msg("outbound", "Sarah Mitchell", "Hi Grace, gentle nudge — we're still waiting on your rental property statements to finish the return.", 74),
                    _msg("inbound", "client", "So sorry! I'll dig them out this weekend, promise.", 72),
                ]})

        if mark_id:
            c = await db.contacts.find_one({"id": mark_id}, {"_id": 0})
            convos.append({
                "contact_id": mark_id, "phone": c.get("mobile") or c.get("phone") or "0401 384 756",
                "status": "resolved", "assigned_to": None,
                "tags": ["opt-out"], "linked_task_ids": [], "consent_opt_in": False,
                "messages": [
                    _msg("inbound", "client", "Stop messaging me on WhatsApp. Call me if it's important.", 120),
                    _msg("outbound", "Sarah Mitchell", "Understood Mark — we've opted you out of WhatsApp messages. We'll phone you for anything important.", 119),
                ]})

        convos.append({
            "contact_id": None, "phone": "0455 902 331", "status": "pending_staff", "assigned_to": None,
            "tags": ["unknown"], "linked_task_ids": [], "consent_opt_in": True,
            "messages": [
                _msg("inbound", "client", "Hi, I got your number from a friend — do you do tax returns for sole traders? What do you charge?", 5),
            ]})

        for c in convos:
            last = c["messages"][-1]["timestamp"] if c["messages"] else now.isoformat()
            await db.wa_conversations.insert_one({
                "id": str(uuid.uuid4()), "practice_id": practice_id,
                "created_at": (now - timedelta(days=5)).isoformat(), "last_message_at": last, **c})
