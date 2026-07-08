"""Phase 4 seeds: KB categories, ~14 articles, 11 scripts, 10 rules.

Idempotent: each collection is only seeded when empty for the practice.
"""
import uuid
from datetime import datetime, timezone

CATEGORIES = ["Practice Info", "Services & Pricing", "Processes", "Policies",
              "FAQs", "Compliance", "Do-Not-Answer"]

ARTICLES = [
    {
        "title": "Opening Hours & Contact Details",
        "category": "Practice Info",
        "tags": ["hours", "opening", "contact", "phone", "open"],
        "body": """## Office hours
Monday to Friday, **8:30am – 5:30pm AEST**. Closed weekends and NSW public holidays.

## Contact
- Phone: 02 9555 0100
- Email: reception@kvtax.com.au
- Website: www.kvtax.com.au

After-hours callers can leave a message — we return all calls the next business morning.""",
    },
    {
        "title": "Office Location, Parking & Access",
        "category": "Practice Info",
        "tags": ["address", "location", "parking", "directions", "office"],
        "body": """## Address
Level 4, 155 George Street, Sydney NSW 2000 (between Alfred St and Grosvenor St).

## Getting here
- **Train**: 5 minutes' walk from Circular Quay station.
- **Parking**: Secure Park at 1 Alfred Street (validated 2-hour rate for clients — bring your ticket up).
- **Accessibility**: lift access from the George Street lobby; accessible bathroom on our floor.

Reception is straight ahead as you exit the lift on Level 4.""",
    },
    {
        "title": "Our Team & Who Does What",
        "category": "Practice Info",
        "tags": ["staff", "team", "roles", "who", "accountant"],
        "body": """- **Kavitha Venkat** — Practice Principal. Oversees all engagements, complex advisory, complaints resolution.
- **Karthik Venkat** — Accountant/Advisor. Tax returns, BAS, SMSF, ATO matters, tax questions (by callback).
- **Priya Sharma** — Bookkeeper. Bookkeeping, payroll processing, software queries.
- **Sarah Mitchell** — Client Services Officer. Appointments, documents, invoices, general enquiries.

Tax or advisory questions always go to Karthik (or Kavitha for complex matters) via a callback — reception never answers them directly.""",
    },
    {
        "title": "Services We Offer",
        "category": "Services & Pricing",
        "tags": ["services", "offer", "smsf", "payroll", "bookkeeping"],
        "body": """- Individual & business tax returns (sole trader, partnership, company, trust)
- Quarterly & monthly BAS lodgement
- Bookkeeping (Xero, MYOB, QuickBooks) & payroll
- SMSF accounting, compliance & audit liaison
- ASIC company secretarial & compliance
- ATO debt negotiation & payment plans
- New business setup (ABN, GST, company/trust structures)
- New client onboarding

We do **not** provide: financial planning/investment advice, legal advice, conveyancing, or audit opinions for non-SMSF entities.""",
    },
    {
        "title": "Pricing Guide — Current Fees",
        "category": "Services & Pricing",
        "tags": ["pricing", "fees", "cost", "costs", "price", "charge", "quote", "invoice"],
        "body": """## How much does it cost?
All prices include GST. Complex affairs are quoted individually before work starts.

### Individual tax returns
- Standard individual tax return — **from $180**
- Individual return with rental property — **from $280**
- Individual return with investments / capital gains — **from $320**

### Business tax returns
- Sole trader return — **from $350**
- Partnership return — **from $400**
- Company or trust return — **from $450**

### Other services
- Quarterly BAS lodgement — **from $220 per quarter**
- Bookkeeping — **$80 per hour**
- SMSF annual compliance (accounts, return, audit liaison) — **from $1,450**
- New business setup (company incl. ASIC fee) — **from $990**

### New clients
- Free 15-minute intro phone consult.
- Full onboarding meeting $150, credited against your first invoice.""",
    },
    {
        "title": "Individual Tax Return Process",
        "category": "Processes",
        "tags": ["tax return", "process", "lodgement", "steps"],
        "body": """1. **Book** an appointment (phone, video or in office) or send documents via our secure portal.
2. **Provide documents**: photo ID (new clients), income statements, deduction receipts, private health statement, spouse details if applicable.
3. **Preparation**: your accountant prepares the return, usually within 5–7 business days of receiving everything.
4. **Review & sign**: we send the return for electronic signature.
5. **Lodgement**: lodged with the ATO same day as signing.

Most individual returns are completed within two weeks end to end.""",
    },
    {
        "title": "Quarterly BAS Process & Deadlines",
        "category": "Processes",
        "tags": ["bas", "gst", "deadlines", "quarterly", "lodgement"],
        "body": """## Standard ATO due dates (lodging through us as your tax agent)
- Q1 (Jul–Sep): 25 November
- Q2 (Oct–Dec): 28 February
- Q3 (Jan–Mar): 26 May
- Q4 (Apr–Jun): 25 August

## Our process
We request your reconciled data (or do the bookkeeping) 3 weeks before the deadline, prepare the BAS, send it for approval, and lodge once you confirm. Payment goes directly to the ATO using the payment reference on the BAS.""",
    },
    {
        "title": "New Client Onboarding & Document Checklist",
        "category": "Processes",
        "tags": ["onboarding", "new client", "documents", "checklist", "bring"],
        "body": """## What new clients need to bring / send
- Photo ID (driver licence or passport)
- Tax File Number
- Previous year's tax return (if available)
- Income statements / payment summaries
- Bank account details for refunds
- For business: ABN, software access (Xero/MYOB), prior financials

## Steps
1. Free 15-minute intro call to confirm fit.
2. Onboarding meeting (in office or video).
3. We collect an ethical letter from your previous accountant.
4. Engagement letter signed electronically — then work begins.""",
    },
    {
        "title": "ATO Payment Plans — General Process",
        "category": "Compliance",
        "tags": ["ato", "debt", "payment plan", "arrears", "owing"],
        "body": """If a client receives an ATO debt letter, reception should reassure them it is usually manageable and arrange an urgent callback from their accountant.

## General facts we may share
- The ATO offers payment plans for most debts; plans up to 24 months are common.
- Interest (GIC) accrues on outstanding balances; the ATO sometimes remits it on request.
- Never ignore an ATO letter — deadlines matter.

We **cannot** quote a specific plan or amount over the phone — the accountant reviews the client's ATO account first. Treat ATO debt calls as urgent.""",
    },
    {
        "title": "Tax Refund Timing — What to Tell Callers",
        "category": "FAQs",
        "tags": ["refund", "timing", "when", "money", "waiting"],
        "body": """- Electronically lodged returns: the ATO typically issues refunds within **up to 2 weeks** (often 5–7 business days).
- Paper returns: up to 10 weeks.
- Refunds go directly from the ATO to the client's nominated bank account — we do not handle the money.
- If more than 2 weeks have passed, the accountant can check lodgement status — offer a callback.
- The ATO may hold refunds for verification, prior debts, or Centrelink/child-support offsets; only the ATO controls this timing.""",
    },
    {
        "title": "Complaint Handling Policy",
        "category": "Policies",
        "tags": ["complaint", "policy", "unhappy", "dispute", "overcharged"],
        "body": """## Our promise
Every complaint is acknowledged within one business day and owned by the Practice Principal (Kavitha Venkat).

## On the phone
1. Stay calm, acknowledge the concern, never argue or admit fault.
2. Take full details: what happened, when, invoice number if relevant.
3. Promise a callback from Kavitha within one business day.
4. Flag the call as a complaint (high priority).

Fee disputes: we never discuss adjustments on reception calls — the Principal reviews the engagement and calls the client personally.""",
    },
    {
        "title": "Do-Not-Answer Topics for the AI",
        "category": "Do-Not-Answer",
        "tags": ["guardrails", "advice", "do not answer", "prohibited"],
        "body": """The AI receptionist must NEVER, under any circumstances:
1. Give personalised tax, financial or legal advice (deductions someone can claim, CGT outcomes, structuring, super strategies).
2. Quote fees, dates or policies that are not in an approved KB article.
3. Discuss any other client's affairs, or confirm whether someone is a client.
4. Guess. If unsure — say so, take a message, promise a callback.
5. Provide ATO account balances, lodgement status or refund amounts.
6. Agree to fee discounts, refunds or write-offs.

For all of the above: politely explain reception can't advise on that, collect details, and promise a callback from the accountant.""",
    },
]

DRAFT_ARTICLE = {
    "title": "DRAFT — 2026 FBT Quick Facts",
    "category": "FAQs",
    "tags": ["fbt", "fringe benefits"],
    "body": "FBT year ends 31 March 2026. Rate 47%. (Draft — figures to be checked before approval.)",
}

PENDING_ARTICLE = {
    "title": "Xero Migration FAQ",
    "category": "FAQs",
    "tags": ["xero", "migration", "software"],
    "body": "We migrate clients from MYOB/QuickBooks to Xero. Typical migration takes 2–3 weeks including two parallel pay runs. (Pending approval.)",
}

SCRIPTS = [
    ("General greeting", "every call, greeting, opening",
     "Thank you for calling KV Tax & Accounting, this is Ava. How can I help you today?"),
    ("After-hours greeting", "after hours, closed, evening, weekend",
     "Thank you for calling KV Tax & Accounting. Our office is currently closed — our hours are Monday to Friday, 8:30am to 5:30pm. I can take a message and the team will call you back first thing next business day."),
    ("New client enquiry", "new client, first time, become a client, enquiry",
     "Welcome! We'd love to help. Can I grab your name, best contact number and email? I can also book you a free 15-minute intro call with one of our accountants."),
    ("Existing client call", "existing client, current client",
     "Of course — let me just confirm I have the right details. Can I confirm your name and the best number to reach you on?"),
    ("Complaint handling", "complaint, unhappy, angry, dispute, overcharged",
     "I'm really sorry to hear that, and I completely understand your frustration. I'll make sure this gets to our Practice Principal, Kavitha, personally — she'll call you back within one business day. Can I take the details so nothing is missed?"),
    ("Unsupported question", "cannot answer, complex, tax question, advice",
     "That's a great question, but it's one for our accountant rather than reception — I wouldn't want to give you anything less than accurate advice. Let me take down the details and Karthik will call you back, usually within one business day."),
    ("Callback message", "callback, message, return call",
     "I've noted all of that down. You'll get a callback from the right person — is your morning or afternoon better?"),
    ("Invoice reminder", "invoice, payment, overdue, billing",
     "I can see this relates to an invoice. I'll note your query on the account and have our client services team review it and come back to you — can I confirm the invoice number if you have it handy?"),
    ("Spam handling", "spam, telemarketer, sales call, cold call",
     "Thanks for calling, but we're not interested and we don't take sales calls. Please remove this number from your list. Have a good day."),
    ("Urgent matter", "urgent, emergency, ato letter, deadline today, panicking",
     "I understand this is urgent, and I'm flagging it as a priority right now. Let me take the key details and someone from the team will call you back today."),
    ("WhatsApp greeting", "whatsapp, message channel",
     "Hi! You've reached KV Tax & Accounting on WhatsApp. How can we help? For urgent matters please call 02 9555 0100."),
]

RULES = [
    {
        "name": "Personalised tax advice — never answer",
        "trigger_type": "keyword",
        "trigger_value": "tax advice, can i claim, should i, complex tax, deduction advice, capital gains question",
        "condition_description": "Caller asks a personalised or complex tax question the AI must not answer.",
        "action": "escalate_to_assigned_accountant",
        "action_params": {},
    },
    {
        "name": "Complaint — high priority to Principal",
        "trigger_type": "call_category",
        "trigger_value": "complaint",
        "condition_description": "Any complaint call is high priority and owned by the practice admin (Principal).",
        "action": "escalate_to_role",
        "action_params": {"role": "practice_admin", "priority": "high"},
    },
    {
        "name": "ATO debt — urgent task for accountant",
        "trigger_type": "call_category",
        "trigger_value": "ato_debt_enquiry",
        "condition_description": "ATO debt letters/arrears are urgent and must reach an accountant same-day.",
        "action": "create_urgent_task",
        "action_params": {"role": "accountant"},
    },
    {
        "name": "Urgent matter — force urgent priority",
        "trigger_type": "call_category",
        "trigger_value": "urgent_matter",
        "condition_description": "Anything triaged as urgent keeps urgent priority.",
        "action": "set_priority",
        "action_params": {"priority": "urgent"},
    },
    {
        "name": "Unknown caller — collect full details",
        "trigger_type": "caller_type",
        "trigger_value": "unknown",
        "condition_description": "Callers not matched to a contact: collect name, number, email, reason.",
        "action": "take_message",
        "action_params": {},
    },
    {
        "name": "Pricing questions — approved pricing only",
        "trigger_type": "keyword",
        "trigger_value": "price, pricing, cost, fee, charge, how much",
        "condition_description": "Fees may only ever be quoted from the approved Pricing Guide article.",
        "action": "answer_from_kb",
        "action_params": {},
    },
    {
        "name": "New client — offer appointment",
        "trigger_type": "call_category",
        "trigger_value": "new_client_enquiry",
        "condition_description": "New client enquiries should be offered a booking from real availability.",
        "action": "book_appointment",
        "action_params": {},
    },
    {
        "name": "Spam — polite brush-off",
        "trigger_type": "call_category",
        "trigger_value": "spam",
        "condition_description": "Telemarketing/sales calls get the spam script and no follow-up actions.",
        "action": "use_script",
        "action_params": {"script_name": "Spam handling"},
    },
    {
        "name": "After-hours — message and callback",
        "trigger_type": "after_hours",
        "trigger_value": "",
        "condition_description": "Outside office hours the AI takes a message and promises a next-day callback.",
        "action": "take_message",
        "action_params": {},
    },
    {
        "name": "Supplier calls — route to admin",
        "trigger_type": "call_category",
        "trigger_value": "supplier_call",
        "condition_description": "Supplier/billing calls go to the practice admin, never discussed on the phone.",
        "action": "escalate_to_role",
        "action_params": {"role": "practice_admin"},
    },
]


async def seed_kb(db, practice_id: str, admin_id: str):
    now = datetime.now(timezone.utc).isoformat()

    # Categories
    if await db.kb_categories.count_documents({"practice_id": practice_id}) == 0:
        for name in CATEGORIES:
            await db.kb_categories.insert_one(
                {"id": str(uuid.uuid4()), "practice_id": practice_id, "name": name})
    cat_ids = {c["name"]: c["id"] async for c in db.kb_categories.find({"practice_id": practice_id})}

    # Articles
    if await db.kb_articles.count_documents({"practice_id": practice_id}) == 0:
        def doc(a, status):
            return {
                "id": str(uuid.uuid4()), "practice_id": practice_id,
                "title": a["title"], "category_id": cat_ids.get(a["category"]),
                "body": a["body"], "tags": a["tags"],
                "status": status, "version": 1,
                "effective_date": None, "internal_notes": None, "ai_readable": True,
                "created_by": admin_id,
                "approved_by": admin_id if status == "approved" else None,
                "attachments": [], "created_at": now, "updated_at": now,
            }
        for a in ARTICLES:
            await db.kb_articles.insert_one(doc(a, "approved"))
        await db.kb_articles.insert_one(doc(DRAFT_ARTICLE, "draft"))
        await db.kb_articles.insert_one(doc(PENDING_ARTICLE, "pending_approval"))

    # Scripts
    if await db.scripts.count_documents({"practice_id": practice_id}) == 0:
        for name, trigger, text in SCRIPTS:
            await db.scripts.insert_one({
                "id": str(uuid.uuid4()), "practice_id": practice_id,
                "name": name, "trigger_context": trigger, "script_text": text,
                "status": "active", "created_at": now, "updated_at": now})

    # Rules
    if await db.rules.count_documents({"practice_id": practice_id}) == 0:
        for i, r in enumerate(RULES, 1):
            await db.rules.insert_one({
                "id": str(uuid.uuid4()), "practice_id": practice_id,
                **r, "priority_order": i, "status": "active",
                "created_at": now, "updated_at": now})
