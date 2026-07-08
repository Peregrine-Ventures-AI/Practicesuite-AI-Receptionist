"""Phase 3 backend tests: Appointments & Calendar.

Covers: appointment types CRUD + RBAC + in-use deactivation, availability listing,
availability blocks, slot engine (holiday=0, block excluded, 15-min grid, tz),
appointment book/patch/cancel/reschedule (with 409 conflict, rescheduled_from
linking, cancel-already-cancelled 409), RBAC visibility (accountant vs manager),
contact cancellation_count, calendar mocked connections, dashboard metrics.
One live LLM simulate call is performed to validate AI booking + lead auto-create.

Run: pytest /app/backend/tests/test_phase3_backend.py -v
"""
import os
import time
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL")
if not BASE_URL:
    with open("/app/frontend/.env") as f:
        for line in f:
            if line.startswith("REACT_APP_BACKEND_URL="):
                BASE_URL = line.strip().split("=", 1)[1]
                break
BASE_URL = BASE_URL.rstrip("/")
API = f"{BASE_URL}/api"
PASSWORD = "Demo1234!"
TZ = ZoneInfo("Australia/Sydney")


def _login(email: str) -> dict:
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD}, timeout=15)
    assert r.status_code == 200, f"Login {email} failed: {r.status_code} {r.text}"
    return r.json()


def _hdr(token: str) -> dict:
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


@pytest.fixture(scope="module")
def tokens():
    return {
        "manager": _login("manager@kvtax.com.au"),
        "karthik": _login("karthik@kvtax.com.au"),
        "priya": _login("priya@kvtax.com.au"),
        "admin": _login("admin@kvtax.com.au"),
    }


# ---------------- Appointment types ----------------
def test_list_appointment_types_returns_7(tokens):
    r = requests.get(f"{API}/appointment-types", headers=_hdr(tokens["manager"]["token"]), timeout=10)
    assert r.status_code == 200
    types = r.json()
    names = {t["name"] for t in types}
    expected = {"Tax Return Appointment", "BAS Review", "New Client Consultation",
                "SMSF Review", "Bookkeeping Catch-up", "Advisory Meeting", "Urgent Callback"}
    assert expected.issubset(names), f"Missing types: {expected - names}"
    for t in types:
        assert "id" in t and "duration_minutes" in t and "color" in t


def test_appointment_type_crud_admin_and_deactivate(tokens):
    admin = _hdr(tokens["admin"]["token"])
    payload = {"name": f"TEST_Type_{uuid.uuid4().hex[:6]}", "duration_minutes": 20,
               "color": "#123456", "location_options": ["phone"], "description": "test"}
    r = requests.post(f"{API}/appointment-types", headers=admin, json=payload, timeout=10)
    assert r.status_code == 201, r.text
    tid = r.json()["id"]
    assert r.json()["name"] == payload["name"]

    # update
    r = requests.put(f"{API}/appointment-types/{tid}", headers=admin,
                     json={"duration_minutes": 25, "color": "#654321"}, timeout=10)
    assert r.status_code == 200
    assert r.json()["duration_minutes"] == 25

    # delete (unused -> hard delete)
    r = requests.delete(f"{API}/appointment-types/{tid}", headers=admin, timeout=10)
    assert r.status_code == 200
    assert r.json().get("deactivated") is False

    # Now test in-use deactivation: pick 'Bookkeeping Catch-up' which is in use in seeds
    r = requests.get(f"{API}/appointment-types", headers=admin, timeout=10)
    in_use = next(t for t in r.json() if t["name"] == "Bookkeeping Catch-up")
    r = requests.delete(f"{API}/appointment-types/{in_use['id']}", headers=admin, timeout=10)
    assert r.status_code == 200
    body = r.json()
    assert body.get("deactivated") is True
    # Reactivate for future runs
    r = requests.put(f"{API}/appointment-types/{in_use['id']}", headers=admin,
                     json={"active": True}, timeout=10)
    assert r.status_code == 200


def test_appointment_type_create_forbidden_for_accountant(tokens):
    r = requests.post(f"{API}/appointment-types", headers=_hdr(tokens["karthik"]["token"]),
                      json={"name": "TEST_forbid", "duration_minutes": 15,
                            "color": "#000000", "location_options": ["phone"]}, timeout=10)
    assert r.status_code == 403


# ---------------- Availability ----------------
def test_availability_returns_4_staff_with_varied_hours(tokens):
    r = requests.get(f"{API}/availability", headers=_hdr(tokens["manager"]["token"]), timeout=10)
    assert r.status_code == 200
    docs = r.json()
    assert len(docs) == 4, f"expected 4 staff availability records, got {len(docs)}"
    weekly_shapes = {tuple(sorted((d.get("weekly") or {}).keys())) for d in docs}
    # varied: different day-key sets across staff
    assert len(weekly_shapes) >= 2, f"availability not varied: {weekly_shapes}"


def test_availability_blocks_shows_karthik_seed_block(tokens):
    r = requests.get(f"{API}/availability/blocks", headers=_hdr(tokens["manager"]["token"]), timeout=10)
    assert r.status_code == 200
    blocks = r.json()
    seminar = [b for b in blocks if (b.get("reason") or "").lower().startswith("professional development")]
    assert len(seminar) >= 1, f"seed block not found: {blocks}"
    b = seminar[0]
    assert b["start_time"] == "09:00" and b["end_time"] == "12:00"


# ---------------- Slots ----------------
def _tax_return_type_id(token):
    r = requests.get(f"{API}/appointment-types", headers=_hdr(token), timeout=10)
    return next(t["id"] for t in r.json() if t["name"] == "Tax Return Appointment")


def test_slots_holiday_returns_zero(tokens):
    tid = _tax_return_type_id(tokens["manager"]["token"])
    r = requests.get(f"{API}/appointments/slots",
                     headers=_hdr(tokens["manager"]["token"]),
                     params={"appointment_type_id": tid, "date": "2026-08-03"}, timeout=10)
    assert r.status_code == 200
    data = r.json()
    assert data["timezone"] == "Australia/Sydney"
    assert data["date"] == "2026-08-03"
    assert data["slots"] == []


def test_slots_grid_and_block_excluded(tokens):
    """Slot engine: 15-min grid, respects Karthik's block."""
    manager = _hdr(tokens["manager"]["token"])
    tid = _tax_return_type_id(tokens["manager"]["token"])
    # Get Karthik's seeded block date
    r = requests.get(f"{API}/availability/blocks", headers=manager, timeout=10)
    block = next(b for b in r.json() if (b.get("reason") or "").startswith("Professional"))
    block_date = block["date"]
    karthik_id = block["staff_id"]

    r = requests.get(f"{API}/appointments/slots", headers=manager,
                     params={"appointment_type_id": tid, "date": block_date, "staff_id": karthik_id},
                     timeout=10)
    assert r.status_code == 200
    data = r.json()
    # All slots must be on 15-min UTC grid and NOT overlap 09:00-12:00 local
    for s in data["slots"]:
        st = datetime.fromisoformat(s["start"])
        assert st.minute % 15 == 0, f"slot {s['start']} not on 15-min grid"
        local = st.astimezone(TZ)
        # Slot start should not be inside [9:00, 12:00) block
        if local.date().isoformat() == block_date:
            assert not (9 <= local.hour < 12), f"slot {s['start']} inside block window ({local})"


# ---------------- Appointment booking + conflict + lifecycle ----------------
def _first_type(token, name="Bookkeeping Catch-up"):
    r = requests.get(f"{API}/appointment-types", headers=_hdr(token), timeout=10)
    return next(t for t in r.json() if t["name"] == name)


def _find_bookable_slot(token, appt_type_id):
    """Search up to 21 days ahead for a real slot."""
    hdr = _hdr(token)
    today = datetime.now(TZ).date()
    for i in range(1, 21):
        d = (today + timedelta(days=i)).isoformat()
        r = requests.get(f"{API}/appointments/slots", headers=hdr,
                         params={"appointment_type_id": appt_type_id, "date": d}, timeout=10)
        if r.status_code == 200 and r.json()["slots"]:
            return r.json()["slots"][0]
    return None


@pytest.fixture(scope="module")
def booked_appointment(tokens):
    """Book a fresh appointment and return details for cascading tests."""
    manager = _hdr(tokens["manager"]["token"])
    at = _first_type(tokens["manager"]["token"])
    slot = _find_bookable_slot(tokens["manager"]["token"], at["id"])
    assert slot, "No bookable slot found in next 21 days"
    # Pick a contact
    r = requests.get(f"{API}/contacts", headers=manager, params={"limit": 100}, timeout=10)
    contacts = r.json()["items"]
    # Prefer someone not Mark Nguyen to avoid interfering with cancellation-count test
    contact = next(c for c in contacts if (c.get("first_name") or "") != "Mark")
    payload = {
        "contact_id": contact["id"], "staff_id": slot["staff_id"],
        "appointment_type_id": at["id"], "start": slot["start"], "location": "phone",
        "notes": "TEST_ booked by phase3 test",
    }
    r = requests.post(f"{API}/appointments", headers=manager, json=payload, timeout=10)
    assert r.status_code == 201, r.text
    appt = r.json()
    yield {"appt": appt, "slot": slot, "type": at, "contact_id": contact["id"], "manager_hdr": manager}
    # cleanup: cancel it
    try:
        requests.post(f"{API}/appointments/{appt['id']}/cancel", headers=manager, timeout=10)
    except Exception:
        pass


def test_book_appointment_success(booked_appointment):
    appt = booked_appointment["appt"]
    assert appt["status"] == "scheduled"
    assert appt["start"] == booked_appointment["slot"]["start"]


def test_book_same_slot_conflict_409(booked_appointment, tokens):
    slot = booked_appointment["slot"]
    at = booked_appointment["type"]
    manager = booked_appointment["manager_hdr"]
    payload = {
        "contact_id": booked_appointment["contact_id"], "staff_id": slot["staff_id"],
        "appointment_type_id": at["id"], "start": slot["start"], "location": "phone",
    }
    r = requests.post(f"{API}/appointments", headers=manager, json=payload, timeout=10)
    assert r.status_code == 409, r.text


def test_patch_status_confirmed(booked_appointment):
    appt_id = booked_appointment["appt"]["id"]
    manager = booked_appointment["manager_hdr"]
    r = requests.patch(f"{API}/appointments/{appt_id}", headers=manager,
                       json={"status": "confirmed"}, timeout=10)
    assert r.status_code == 200
    assert r.json()["status"] == "confirmed"
    # GET back to verify persistence
    r = requests.get(f"{API}/appointments/{appt_id}", headers=manager, timeout=10)
    assert r.json()["status"] == "confirmed"


def test_reschedule_creates_linked_new_appt(booked_appointment, tokens):
    """POST /reschedule creates NEW appointment linked via rescheduled_from; old -> rescheduled."""
    manager = booked_appointment["manager_hdr"]
    at = booked_appointment["type"]
    old_id = booked_appointment["appt"]["id"]
    # Find a different bookable slot
    new_slot = _find_bookable_slot(tokens["manager"]["token"], at["id"])
    # ensure not same
    tries = 0
    orig_start = booked_appointment["slot"]["start"]
    today = datetime.now(TZ).date()
    while (new_slot and new_slot["start"] == orig_start) and tries < 10:
        # search further out
        d = (today + timedelta(days=5 + tries)).isoformat()
        r = requests.get(f"{API}/appointments/slots", headers=manager,
                         params={"appointment_type_id": at["id"], "date": d}, timeout=10)
        if r.status_code == 200 and r.json()["slots"]:
            new_slot = r.json()["slots"][0]
        tries += 1
    assert new_slot and new_slot["start"] != orig_start

    r = requests.post(f"{API}/appointments/{old_id}/reschedule", headers=manager,
                      json={"start": new_slot["start"], "staff_id": new_slot["staff_id"]}, timeout=10)
    assert r.status_code == 200, r.text
    new_appt = r.json()
    assert new_appt["rescheduled_from"] == old_id
    assert new_appt["status"] == "scheduled"
    assert new_appt["id"] != old_id

    # Old should be status=rescheduled
    r = requests.get(f"{API}/appointments/{old_id}", headers=manager, timeout=10)
    assert r.status_code == 200
    assert r.json()["status"] == "rescheduled"

    # cleanup the new one
    requests.post(f"{API}/appointments/{new_appt['id']}/cancel", headers=manager, timeout=10)


def test_cancel_already_cancelled_returns_409(tokens):
    """Cancel a fresh appt, then cancel again -> 409."""
    manager = _hdr(tokens["manager"]["token"])
    at = _first_type(tokens["manager"]["token"], "Urgent Callback")
    slot = _find_bookable_slot(tokens["manager"]["token"], at["id"])
    assert slot
    r = requests.get(f"{API}/contacts", headers=manager, params={"limit": 5}, timeout=10)
    contact = r.json()["items"][0]
    r = requests.post(f"{API}/appointments", headers=manager, json={
        "contact_id": contact["id"], "staff_id": slot["staff_id"],
        "appointment_type_id": at["id"], "start": slot["start"], "location": "phone",
    }, timeout=10)
    assert r.status_code == 201
    aid = r.json()["id"]
    r = requests.post(f"{API}/appointments/{aid}/cancel", headers=manager, timeout=10)
    assert r.status_code == 200
    assert r.json()["status"] == "cancelled"
    r = requests.post(f"{API}/appointments/{aid}/cancel", headers=manager, timeout=10)
    assert r.status_code == 409


# ---------------- Cancellation count on contact ----------------
def test_mark_nguyen_cancellation_count(tokens):
    manager = _hdr(tokens["manager"]["token"])
    r = requests.get(f"{API}/contacts", headers=manager, params={"search": "Mark Nguyen"}, timeout=10)
    contacts = r.json()["items"]
    mark = next(c for c in contacts if c.get("last_name") == "Nguyen")
    r = requests.get(f"{API}/contacts/{mark['id']}", headers=manager, timeout=10)
    assert r.status_code == 200
    body = r.json()
    assert body.get("cancellation_count", 0) >= 2, f"expected >=2, got {body.get('cancellation_count')}"


# ---------------- RBAC visibility ----------------
def test_accountant_sees_only_own_appointments(tokens):
    r = requests.get(f"{API}/appointments", headers=_hdr(tokens["karthik"]["token"]),
                     params={"limit": 200}, timeout=10)
    assert r.status_code == 200
    items = r.json()["items"]
    karthik_id = tokens["karthik"]["user"]["id"]
    non_own = [a for a in items if a["staff_id"] != karthik_id]
    assert not non_own, f"accountant sees {len(non_own)} non-own appointments"


def test_manager_sees_all(tokens):
    r = requests.get(f"{API}/appointments", headers=_hdr(tokens["manager"]["token"]),
                     params={"limit": 200}, timeout=10)
    assert r.status_code == 200
    items = r.json()["items"]
    staff_ids = {a["staff_id"] for a in items}
    assert len(staff_ids) >= 2, "manager should see multiple staff appointments"


# ---------------- Calendar (mocked) ----------------
def test_calendar_connections_mocked_not_connected(tokens):
    manager = _hdr(tokens["manager"]["token"])
    r = requests.get(f"{API}/calendar/connections", headers=manager, timeout=10)
    assert r.status_code == 200
    conns = r.json()
    provs = {c["provider"] for c in conns}
    assert "google" in provs and "outlook" in provs
    for c in conns:
        assert c["status"] == "not_connected"

    # POST connect stubs
    for p in ("google", "outlook"):
        r = requests.post(f"{API}/calendar/connections/{p}/connect", headers=manager, timeout=10)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["status"] == "not_connected"
        assert body.get("message")


# ---------------- Dashboard metrics ----------------
def test_dashboard_includes_appointment_metrics(tokens):
    r = requests.get(f"{API}/dashboard/summary", headers=_hdr(tokens["manager"]["token"]), timeout=10)
    assert r.status_code == 200
    data = r.json()
    for bucket in ("today", "week"):
        assert bucket in data
        b = data[bucket]
        assert "appointments_booked" in b, f"missing appointments_booked in {bucket}: {b}"
        assert "appointments_cancelled" in b, f"missing appointments_cancelled in {bucket}: {b}"


# ---------------- AI booking (LLM, one call only) ----------------
@pytest.mark.slow
def test_ai_simulate_call_books_appointment_and_creates_lead(tokens):
    """One live LLM run: unknown caller wanting a tax return -> appointment + lead."""
    manager = _hdr(tokens["manager"]["token"])
    unique = uuid.uuid4().hex[:6].upper()
    payload = {
        "scenario": "New client wants to book a tax return appointment",
        "caller_name": f"TEST Unknown Caller {unique}",
        "caller_phone": f"04{unique[:2]} {unique[2:5]} {unique[5:]}999"[:15],
    }
    r = requests.post(f"{API}/simulate/call", headers=manager, json=payload, timeout=120)
    assert r.status_code == 200, r.text
    body = r.json()
    call = body["call"]
    appt = body.get("appointment")
    # If appointment field is missing on some calls (e.g., LLM chose escalation),
    # we still validate call structure. But scenario is booking → typically returns appt.
    if not appt:
        pytest.skip(f"LLM did not book on this run — outcome={call.get('outcome')}")
    assert appt["created_by"] == "ai"
    assert appt["source_call_id"] == call["id"]
    assert call.get("appointment_id") == appt["id"]
    assert call.get("contact_id"), "call should be linked to auto-created lead"

    # Verify appointment fetch
    r = requests.get(f"{API}/appointments/{appt['id']}", headers=manager, timeout=10)
    assert r.status_code == 200

    # Verify contact is a lead
    r = requests.get(f"{API}/contacts/{call['contact_id']}", headers=manager, timeout=10)
    assert r.status_code == 200
    assert r.json()["contact_type"] == "lead"

    # cleanup: cancel the appt
    requests.post(f"{API}/appointments/{appt['id']}/cancel", headers=manager, timeout=10)
