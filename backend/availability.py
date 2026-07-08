"""Availability engine: computes bookable slots on a 15-minute grid.

Respects: staff weekly availability, date blocks, practice public holidays,
appointment duration + buffers, existing (blocking) appointments, and the
practice timezone (practice.timezone setting; stored times are UTC ISO).
"""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

GRID_MINUTES = 15
BLOCKING_STATUSES = ["scheduled", "confirmed"]


def practice_tz(practice_doc: dict) -> ZoneInfo:
    return ZoneInfo((practice_doc or {}).get("timezone") or "Australia/Sydney")


def _parse_hhmm(date_local, hhmm: str, tz):
    h, m = map(int, hhmm.split(":"))
    return date_local.replace(hour=h, minute=m, second=0, microsecond=0, tzinfo=tz)


def _overlaps(a_start, a_end, b_start, b_end) -> bool:
    return a_start < b_end and b_start < a_end


async def get_available_slots(db, practice: dict, appt_type: dict, date_str: str,
                              staff_id: str = None, exclude_appointment_id: str = None) -> list:
    """Returns sorted slot dicts: {start, end, staff_id, staff_name, label} (start/end UTC ISO)."""
    tz = practice_tz(practice)
    settings = practice.get("settings") or {}
    holidays = settings.get("public_holidays") or []
    if any(h.get("date") == date_str for h in holidays):
        return []

    naive = datetime.strptime(date_str, "%Y-%m-%d")
    weekday = naive.weekday()
    day_local = naive.replace(tzinfo=tz)
    day_start_utc = day_local.astimezone(timezone.utc)
    day_end_utc = (day_local + timedelta(days=1)).astimezone(timezone.utc)

    avail_query = {"practice_id": practice["id"]}
    if staff_id:
        avail_query["staff_id"] = staff_id
    avail_docs = await db.staff_availability.find(avail_query, {"_id": 0}).to_list(50)
    if not avail_docs:
        return []
    staff_ids = [a["staff_id"] for a in avail_docs]
    users = {u["id"]: u async for u in db.users.find({"id": {"$in": staff_ids}}, {"_id": 0, "password_hash": 0})}

    blocks = await db.availability_blocks.find(
        {"practice_id": practice["id"], "date": date_str, "staff_id": {"$in": staff_ids}}, {"_id": 0}).to_list(200)
    blocks_by_staff = {}
    for b in blocks:
        blocks_by_staff.setdefault(b["staff_id"], []).append(b)

    appt_query = {
        "practice_id": practice["id"], "staff_id": {"$in": staff_ids},
        "status": {"$in": BLOCKING_STATUSES},
        "start": {"$lt": day_end_utc.isoformat()}, "end": {"$gt": day_start_utc.isoformat()},
    }
    if exclude_appointment_id:
        appt_query["id"] = {"$ne": exclude_appointment_id}
    existing = await db.appointments.find(appt_query, {"_id": 0}).to_list(500)
    appts_by_staff = {}
    for a in existing:
        appts_by_staff.setdefault(a["staff_id"], []).append(
            (datetime.fromisoformat(a["start"]), datetime.fromisoformat(a["end"])))

    duration = timedelta(minutes=appt_type["duration_minutes"])
    buf_before = timedelta(minutes=appt_type.get("buffer_before_minutes") or 0)
    buf_after = timedelta(minutes=appt_type.get("buffer_after_minutes") or 0)
    now_utc = datetime.now(timezone.utc)

    slots = []
    for doc in avail_docs:
        sid = doc["staff_id"]
        if sid not in users:
            continue
        windows = (doc.get("weekly") or {}).get(str(weekday)) or []
        staff_blocks = blocks_by_staff.get(sid, [])
        if any(not b.get("start_time") for b in staff_blocks):  # whole-day block
            continue
        timed_blocks = [
            (_parse_hhmm(day_local, b["start_time"], tz).astimezone(timezone.utc),
             _parse_hhmm(day_local, b["end_time"], tz).astimezone(timezone.utc))
            for b in staff_blocks if b.get("start_time") and b.get("end_time")
        ]
        busy = appts_by_staff.get(sid, []) + timed_blocks

        for w in windows:
            w_start = _parse_hhmm(day_local, w["start"], tz)
            w_end = _parse_hhmm(day_local, w["end"], tz)
            s = w_start + buf_before
            # align to 15-min grid
            if s.minute % GRID_MINUTES:
                s += timedelta(minutes=GRID_MINUTES - s.minute % GRID_MINUTES)
            while s + duration + buf_after <= w_end:
                s_utc = s.astimezone(timezone.utc)
                cand_start = s_utc - buf_before
                cand_end = s_utc + duration + buf_after
                if s_utc > now_utc and not any(_overlaps(cand_start, cand_end, b0, b1) for b0, b1 in busy):
                    slots.append({
                        "start": s_utc.isoformat(),
                        "end": (s_utc + duration).isoformat(),
                        "staff_id": sid,
                        "staff_name": users[sid]["name"],
                        "label": s.strftime("%a %d %b, %I:%M %p").replace(", 0", ", "),
                    })
                s += timedelta(minutes=GRID_MINUTES)

    slots.sort(key=lambda x: (x["start"], x["staff_name"]))
    return slots
