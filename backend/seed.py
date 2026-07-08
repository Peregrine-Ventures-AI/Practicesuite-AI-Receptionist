"""Idempotent seed data: practice, demo users, ~25 contacts, call backfill.

Runs on every backend startup; safe to re-run.
All demo accounts use password: Demo1234!
"""
import logging
import uuid
from datetime import datetime, timezone

from auth import hash_password, verify_password
from contact_matching import prepare_contact_derived_fields, find_contact_match
from task_engine import DEFAULT_TASK_ROUTING

logger = logging.getLogger(__name__)

DEMO_PASSWORD = "Demo1234!"

PRACTICE = {
    "name": "KV Tax & Accounting",
    "trading_name": "KV Tax & Accounting Pty Ltd",
    "abn": "51 234 567 890",
    "phone": "02 9555 0100",
    "email": "reception@kvtax.com.au",
    "website": "https://www.kvtax.com.au",
    "address": "Level 4, 155 George Street, Sydney NSW 2000",
    "opening_hours": "Mon-Fri 8:30am-5:30pm AEST",
    "timezone": "Australia/Sydney",
    "settings": {
        "greeting": "Thank you for calling KV Tax & Accounting, how can I help you today?",
        "after_hours_behaviour": "voicemail_with_callback",
        "ai_name": "Ava",
        "services": [
            "individual & business tax returns", "BAS lodgement", "bookkeeping",
            "payroll", "SMSF compliance", "ASIC company compliance",
            "ATO debt assistance", "new client onboarding",
        ],
    },
}

USERS = [
    {"email": "superadmin@practicesuite.com", "name": "Platform Admin", "role": "super_admin", "title": None, "in_practice": False},
    {"email": "admin@kvtax.com.au", "name": "Kavitha Venkat", "role": "practice_admin", "title": "Practice Principal", "in_practice": True},
    {"email": "manager@kvtax.com.au", "name": "Sarah Mitchell", "role": "reception_manager", "title": "Client Services Officer", "in_practice": True},
    {"email": "karthik@kvtax.com.au", "name": "Karthik Venkat", "role": "accountant", "title": "Accountant/Advisor", "in_practice": True},
    {"email": "priya@kvtax.com.au", "name": "Priya Sharma", "role": "staff", "title": "Bookkeeper", "in_practice": True},
]


def _contacts(karthik_id):
    c = lambda **kw: {  # noqa: E731
        "contact_type": "client", "client_status": "active", "entity_type": "individual",
        "preferred_contact_method": "phone", "assigned_accountant_id": None,
        "first_name": None, "last_name": None, "business_name": None, "abn": None, "acn": None,
        "phone": None, "mobile": None, "email": None, "spouse_partner_id": None, "notes": None, **kw,
    }
    return [
        # Aligned with Phase 0 callers
        c(first_name="Emma", last_name="Wilson", mobile="0412 345 678", email="emma.wilson@outlook.com.au",
          contact_type="lead", client_status="prospect", preferred_contact_method="email",
          notes="Enquired about individual tax return appointment."),
        c(first_name="David", last_name="Chen", mobile="0402 555 018", email="david.chen@gmail.com",
          contact_type="lead", client_status="prospect",
          notes="Complex SMSF CGT question - awaiting callback from Karthik."),
        c(first_name="Michael", last_name="Tran", business_name="Tran Interiors Pty Ltd", entity_type="company",
          abn="51 824 753 556", acn="824 753 556", mobile="0433 218 904", phone="02 9712 4455",
          email="michael@traninteriors.com.au", assigned_accountant_id=karthik_id,
          notes="Quarterly BAS client. Raised invoice query Feb 2026."),
        c(first_name="Mark", last_name="Nguyen", mobile="0421 880 442", email="mark.nguyen@bigpond.com",
          assigned_accountant_id=karthik_id, preferred_contact_method="sms"),
        # Spouse pair 1
        c(first_name="Sophie", last_name="Marchetti", mobile="0400 112 233", email="sophie.marchetti@gmail.com",
          assigned_accountant_id=karthik_id),
        c(first_name="Marco", last_name="Marchetti", mobile="0400 112 234", email="marco.marchetti@gmail.com",
          assigned_accountant_id=karthik_id),
        # Spouse pair 2
        c(first_name="Rebecca", last_name="Tan", mobile="0455 667 788", email="rebecca.tan@icloud.com",
          assigned_accountant_id=karthik_id, preferred_contact_method="whatsapp"),
        c(first_name="Jonathan", last_name="Tan", mobile="0455 667 789", email="jonathan.tan@icloud.com",
          assigned_accountant_id=karthik_id),
        # Other clients
        c(first_name="James", last_name="O'Callaghan", business_name="O'Callaghan Family Super Fund",
          entity_type="smsf", abn="62 118 344 902", mobile="0419 447 236", email="james.ocallaghan@me.com",
          assigned_accountant_id=karthik_id, notes="SMSF annual compliance & audit."),
        c(first_name="Lauren", last_name="Whitfield", mobile="0417 293 855", email="lauren.whitfield@gmail.com",
          client_status="inactive", notes="Moved interstate 2025; may return for FY26 return."),
        c(first_name="Daniel", last_name="Kowalski", business_name="DK Electrical", entity_type="sole_trader",
          abn="73 445 218 067", mobile="0439 550 121", email="dan@dkelectrical.com.au",
          assigned_accountant_id=karthik_id, preferred_contact_method="sms"),
        c(first_name="Grace", last_name="Papadopoulos", mobile="0428 664 190", email="grace.papas@hotmail.com"),
        c(first_name="Ahmed", last_name="Hassan", mobile="0431 775 620", email="ahmed.hassan@gmail.com",
          preferred_contact_method="email"),
        c(first_name="Liam", last_name="Fitzgerald", business_name="Fitzgerald Family Trust", entity_type="trust",
          abn="84 902 336 471", mobile="0426 118 902", email="liam.fitz@fitzgeraldgroup.com.au",
          assigned_accountant_id=karthik_id),
        c(first_name="Steve", last_name="Doyle", business_name="Harbour City Plumbing Pty Ltd", entity_type="company",
          abn="39 667 210 884", acn="667 210 884", mobile="0412 998 340", phone="02 9888 2301",
          email="steve@harbourcityplumbing.com.au", assigned_accountant_id=karthik_id,
          notes="Payroll for 6 staff processed monthly."),
        c(first_name="Maria", last_name="Rossi", business_name="Bella Vista Cafe", entity_type="sole_trader",
          abn="27 553 889 104", mobile="0402 337 719", email="maria@bellavistacafe.com.au",
          preferred_contact_method="whatsapp"),
        c(first_name="Nathan", last_name="Brooks", business_name="NorthShore IT Solutions Pty Ltd",
          entity_type="company", abn="18 776 434 209", acn="776 434 209", mobile="0407 881 234",
          email="nathan@northshoreit.com.au", assigned_accountant_id=karthik_id),
        c(first_name="Tom", last_name="Redman", business_name="Redgum Landscaping", entity_type="partnership",
          abn="95 210 667 348", mobile="0448 210 567", email="tom@redgumlandscaping.com.au"),
        c(first_name="Alice", last_name="Zhang", mobile="0410 220 348", email="alice.zhang@outlook.com",
          assigned_accountant_id=karthik_id, preferred_contact_method="email"),
        c(first_name="Hannah", last_name="Murray", mobile="0432 445 908", email="hannah.murray@gmail.com"),
        c(first_name="Peter", last_name="Kingsley", mobile="0418 002 356", email="p.kingsley@bigpond.com",
          client_status="archived", notes="Retired; affairs finalised FY24."),
        # Leads
        c(first_name="Chloe", last_name="Bennett", mobile="0490 118 227", email="chloe.bennett@gmail.com",
          contact_type="lead", client_status="prospect", preferred_contact_method="email"),
        c(first_name="Raj", last_name="Patel", business_name="Patel Consulting", entity_type="sole_trader",
          mobile="0421 660 934", email="raj@patelconsulting.com.au",
          contact_type="lead", client_status="prospect"),
        # Suppliers
        c(business_name="Officeworks Business Centre", entity_type="company", phone="02 9282 3000",
          email="accounts@officeworks-demo.com.au", contact_type="supplier", client_status="active",
          preferred_contact_method="email"),
        c(business_name="CloudLedger Software", entity_type="company", phone="1300 555 019",
          email="billing@cloudledger-demo.com.au", contact_type="supplier", client_status="active",
          preferred_contact_method="email"),
        c(business_name="Sydney CBD Serviced Offices", entity_type="company", phone="02 8000 1122",
          email="admin@cbdservicedoffices-demo.com.au", contact_type="supplier", client_status="active",
          preferred_contact_method="email"),
    ]


async def seed_all(db):
    now = datetime.now(timezone.utc).isoformat()

    # 1. Practice
    practice = await db.practices.find_one({"name": PRACTICE["name"]})
    if not practice:
        practice = {"id": str(uuid.uuid4()), **PRACTICE, "created_at": now}
        practice["settings"] = {**practice["settings"], "task_routing": DEFAULT_TASK_ROUTING}
        await db.practices.insert_one(dict(practice))
        logger.info("Seeded practice %s", practice["id"])
    elif "task_routing" not in (practice.get("settings") or {}):
        await db.practices.update_one(
            {"id": practice["id"]}, {"$set": {"settings.task_routing": DEFAULT_TASK_ROUTING}})
    practice_id = practice["id"]

    # 2. Users (upsert; refresh hash if password changed)
    user_ids = {}
    for u in USERS:
        existing = await db.users.find_one({"email": u["email"]})
        if existing is None:
            doc = {
                "id": str(uuid.uuid4()), "email": u["email"], "name": u["name"],
                "role": u["role"], "title": u["title"],
                "practice_id": practice_id if u["in_practice"] else None,
                "password_hash": hash_password(DEMO_PASSWORD), "created_at": now,
            }
            await db.users.insert_one(dict(doc))
            user_ids[u["email"]] = doc["id"]
        else:
            if not verify_password(DEMO_PASSWORD, existing["password_hash"]):
                await db.users.update_one({"email": u["email"]},
                                          {"$set": {"password_hash": hash_password(DEMO_PASSWORD)}})
            user_ids[u["email"]] = existing["id"]
    karthik_id = user_ids["karthik@kvtax.com.au"]

    # 3. Contacts (keyed by email within practice)
    email_to_id = {}
    for cdoc in _contacts(karthik_id):
        existing = await db.contacts.find_one({"practice_id": practice_id, "email": cdoc["email"]})
        if existing:
            email_to_id[cdoc["email"]] = existing["id"]
            continue
        doc = {"id": str(uuid.uuid4()), "practice_id": practice_id,
               "created_at": now, "updated_at": now, **cdoc}
        prepare_contact_derived_fields(doc)
        await db.contacts.insert_one(dict(doc))
        email_to_id[cdoc["email"]] = doc["id"]

    # 4. Spouse/partner links (bidirectional)
    for a, b in [("sophie.marchetti@gmail.com", "marco.marchetti@gmail.com"),
                 ("rebecca.tan@icloud.com", "jonathan.tan@icloud.com")]:
        ida, idb = email_to_id.get(a), email_to_id.get(b)
        if ida and idb:
            await db.contacts.update_one({"id": ida}, {"$set": {"spouse_partner_id": idb}})
            await db.contacts.update_one({"id": idb}, {"$set": {"spouse_partner_id": ida}})

    # 5. Backfill Phase 0 calls: attach practice, match contacts, assign escalations
    async for call in db.calls.find({"practice_id": None}):
        updates = {"practice_id": practice_id}
        match, _, _ = await find_contact_match(
            practice_id, phone=call.get("caller_phone"), name=call.get("caller_name"))
        if match:
            updates["contact_id"] = match["id"]
        if call.get("outcome") in ("escalated", "message_taken", "callback_requested"):
            updates["assigned_to"] = karthik_id
        await db.calls.update_one({"id": call["id"]}, {"$set": updates})

    logger.info("Seed complete: practice=%s users=%d contacts=%d",
                practice_id, len(user_ids), len(email_to_id))
