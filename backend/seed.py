"""Idempotent seed data: practice, demo users, ~25 contacts, call backfill.

Runs on every backend startup; safe to re-run.
All demo accounts use password: Demo1234!
"""
import logging
import uuid
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

from auth import hash_password, verify_password
from contact_matching import prepare_contact_derived_fields, find_contact_match
from task_engine import DEFAULT_TASK_ROUTING
from seed_kb import seed_kb
from seed_phase5 import seed_phase5
from seed_phase6 import seed_phase6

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


APPOINTMENT_TYPES = [
    {"name": "New Client Consultation", "duration_minutes": 45, "buffer_after_minutes": 15,
     "color": "#10B981", "location_options": ["phone", "video_meet", "in_office"],
     "description": "Initial meeting for prospective clients."},
    {"name": "Tax Return Appointment", "duration_minutes": 60, "buffer_after_minutes": 15,
     "color": "#3B82F6", "location_options": ["in_office", "video_meet", "phone"],
     "description": "Individual or business tax return preparation."},
    {"name": "BAS Review", "duration_minutes": 45, "buffer_after_minutes": 10,
     "color": "#F59E0B", "location_options": ["phone", "video_meet"],
     "description": "Quarterly BAS review and lodgement."},
    {"name": "SMSF Review", "duration_minutes": 60, "buffer_after_minutes": 15,
     "color": "#8B5CF6", "location_options": ["in_office", "video_meet"],
     "description": "SMSF compliance and audit review."},
    {"name": "Bookkeeping Catch-up", "duration_minutes": 30,
     "color": "#EC4899", "location_options": ["phone", "video_meet"],
     "description": "Regular bookkeeping session."},
    {"name": "Advisory Meeting", "duration_minutes": 60, "buffer_before_minutes": 10,
     "color": "#14B8A6", "location_options": ["in_office", "video_teams"],
     "description": "Business advisory and planning."},
    {"name": "Urgent Callback", "duration_minutes": 15,
     "color": "#EF4444", "location_options": ["phone"],
     "description": "Priority phone callback slot."},
]

# Varied weekly hours so slot-finding demos differ per staff member (keys: 0=Mon .. 6=Sun)
STAFF_WEEKLY = {
    "admin@kvtax.com.au": {  # Kavitha: Wed half-day
        "0": [{"start": "09:00", "end": "17:00"}], "1": [{"start": "09:00", "end": "17:00"}],
        "2": [{"start": "09:00", "end": "13:00"}], "3": [{"start": "09:00", "end": "17:00"}],
        "4": [{"start": "09:00", "end": "17:00"}],
    },
    "manager@kvtax.com.au": {str(d): [{"start": "08:30", "end": "16:30"}] for d in range(5)},  # Sarah
    "karthik@kvtax.com.au": {  # Karthik: long days, Fri morning only
        **{str(d): [{"start": "09:00", "end": "18:00"}] for d in range(4)},
        "4": [{"start": "09:00", "end": "13:00"}],
    },
    "priya@kvtax.com.au": {str(d): [{"start": "09:30", "end": "15:30"}] for d in (1, 2, 3)},  # Priya: part-time Tue-Thu
}

PUBLIC_HOLIDAYS = [
    {"date": "2026-08-03", "name": "Bank Holiday (NSW)"},
    {"date": "2026-10-05", "name": "Labour Day (NSW)"},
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

    # 6. Phase 3: appointment types (upsert by name)
    type_ids = {}
    for t in APPOINTMENT_TYPES:
        existing = await db.appointment_types.find_one({"practice_id": practice_id, "name": t["name"]})
        if existing:
            type_ids[t["name"]] = existing["id"]
            continue
        doc = {"id": str(uuid.uuid4()), "practice_id": practice_id, "active": True,
               "buffer_before_minutes": 0, "buffer_after_minutes": 0, "created_at": now, **t}
        await db.appointment_types.insert_one(dict(doc))
        type_ids[t["name"]] = doc["id"]

    # 7. Staff availability (insert only if missing — never clobber manual edits)
    for email, weekly in STAFF_WEEKLY.items():
        sid = user_ids.get(email)
        if sid and not await db.staff_availability.find_one({"practice_id": practice_id, "staff_id": sid}):
            await db.staff_availability.insert_one(
                {"id": str(uuid.uuid4()), "practice_id": practice_id, "staff_id": sid, "weekly": weekly})

    # 8. Public holidays on the practice
    if "public_holidays" not in (practice.get("settings") or {}):
        await db.practices.update_one(
            {"id": practice_id}, {"$set": {"settings.public_holidays": PUBLIC_HOLIDAYS}})

    # 9. Date-specific block + demo appointments (idempotent via seed_tag)
    tz = ZoneInfo(practice.get("timezone") or "Australia/Sydney")
    today = datetime.now(tz).date()

    def next_wd(target):
        d = today + timedelta(days=1)
        while d.weekday() != target:
            d += timedelta(days=1)
        return d

    def prev_wd(target):
        d = today - timedelta(days=1)
        while d.weekday() != target:
            d -= timedelta(days=1)
        return d

    def at_utc(d, hhmm):
        h, m = map(int, hhmm.split(":"))
        return datetime(d.year, d.month, d.day, h, m, tzinfo=tz).astimezone(timezone.utc).isoformat()

    if not await db.availability_blocks.find_one({"practice_id": practice_id, "seed_tag": "phase3"}):
        block_day = today + timedelta(days=2)
        while block_day.weekday() >= 5:
            block_day += timedelta(days=1)
        await db.availability_blocks.insert_one({
            "id": str(uuid.uuid4()), "practice_id": practice_id, "staff_id": karthik_id,
            "date": block_day.isoformat(), "start_time": "09:00", "end_time": "12:00",
            "reason": "Professional development seminar", "seed_tag": "phase3"})

    if not await db.appointments.find_one({"practice_id": practice_id, "seed_tag": "phase3"}):
        sarah_id = user_ids["manager@kvtax.com.au"]
        admin_id = user_ids["admin@kvtax.com.au"]
        priya_id = user_ids["priya@kvtax.com.au"]
        demo = [
            # (contact_email, staff, type, day, HH:MM local, status, created_by, location)
            ("emma.wilson@outlook.com.au", karthik_id, "Tax Return Appointment", next_wd(0), "13:30", "scheduled", "ai", "phone"),
            ("maria@bellavistacafe.com.au", priya_id, "Bookkeeping Catch-up", next_wd(1), "10:00", "scheduled", sarah_id, "video_meet"),
            ("michael@traninteriors.com.au", karthik_id, "BAS Review", next_wd(2), "11:00", "scheduled", sarah_id, "in_office"),
            ("liam.fitz@fitzgeraldgroup.com.au", admin_id, "Advisory Meeting", next_wd(3), "14:00", "confirmed", admin_id, "in_office"),
            ("james.ocallaghan@me.com", karthik_id, "SMSF Review", prev_wd(0), "10:00", "completed", sarah_id, "in_office"),
            ("grace.papas@hotmail.com", priya_id, "Bookkeeping Catch-up", prev_wd(1), "13:00", "no_show", sarah_id, "phone"),
            # Mark Nguyen x2 cancelled -> repeated-cancellation warning badge
            ("mark.nguyen@bigpond.com", karthik_id, "Tax Return Appointment", prev_wd(2), "09:00", "cancelled", sarah_id, "in_office"),
            ("mark.nguyen@bigpond.com", karthik_id, "Tax Return Appointment", prev_wd(3), "15:00", "cancelled", sarah_id, "phone"),
        ]
        for email, staff, tname, day, hhmm, status, creator, location in demo:
            contact_id = email_to_id.get(email)
            if not contact_id:
                continue
            duration = next(t["duration_minutes"] for t in APPOINTMENT_TYPES if t["name"] == tname)
            start = at_utc(day, hhmm)
            end = (datetime.fromisoformat(start) + timedelta(minutes=duration)).isoformat()
            await db.appointments.insert_one({
                "id": str(uuid.uuid4()), "practice_id": practice_id, "contact_id": contact_id,
                "staff_id": staff, "appointment_type_id": type_ids[tname],
                "start": start, "end": end, "status": status, "location": location,
                "meeting_link": None,
                "notes": "Booked by AI receptionist during a simulated call." if creator == "ai" else None,
                "calendar_provider": "internal", "external_event_id": None, "sync_status": "internal_only",
                "created_by": creator, "source_call_id": None, "rescheduled_from": None,
                "created_at": now, "updated_at": now, "seed_tag": "phase3"})

    # 10. Phase 4: KB categories/articles, scripts, rules
    await seed_kb(db, practice_id, user_ids["admin@kvtax.com.au"])

    # 11. Phase 5: outbound campaigns, WhatsApp conversations/templates/settings
    await seed_phase5(db, practice_id, user_ids, email_to_id)

    # 12. Phase 6: default AI/compliance/hours settings + kb_gap backfill
    await seed_phase6(db, practice_id)

    logger.info("Seed complete: practice=%s users=%d contacts=%d",
                practice_id, len(user_ids), len(email_to_id))
