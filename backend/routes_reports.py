"""Reports & analytics — all computed from real data, practice-scoped."""
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, Depends, Query

from database import db
from auth import get_current_user, practice_scope

router = APIRouter(prefix="/reports", tags=["reports"])

UNRESOLVED = ("escalated", "callback_requested")
RESOLVED = ("resolved", "appointment_booked")
HUMAN = ("escalated", "message_taken")
PAYMENT_TYPES = ("invoice_reminder", "overdue_invoice")
OPEN_TASK_STATUSES = ("new", "assigned", "in_progress", "waiting_on_client", "waiting_on_staff")


def _date_of(iso) -> str:
    return str(iso)[:10]


def _series(counts: dict, start, days: int, keys=None) -> list:
    out = []
    for i in range(days):
        d = (start + timedelta(days=i)).date().isoformat()
        if keys:
            out.append({"date": d, **{k: counts.get(d, {}).get(k, 0) for k in keys}})
        else:
            out.append({"date": d, "count": counts.get(d, 0)})
    return out


@router.get("/summary")
async def reports_summary(user: dict = Depends(get_current_user),
                          days: int = Query(default=30, ge=1, le=365)):
    scope = practice_scope(user)
    now = datetime.now(timezone.utc)
    start = (now - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    since = start.isoformat()

    calls = await db.calls.find(
        {**scope, "created_at": {"$gte": since}},
        {"_id": 0, "id": 1, "created_at": 1, "direction": 1, "category": 1, "outcome": 1,
         "answered": 1, "duration_seconds": 1, "confidence_score": 1, "kb_gap": 1,
         "assigned_to": 1}).to_list(5000)

    by_day = defaultdict(lambda: {"inbound": 0, "outbound": 0, "total": 0})
    categories, outcomes = Counter(), Counter()
    missed = unresolved = human = resolved = 0
    durations, confidences = [], []
    kb_gap_counter, kb_gap_meta = Counter(), {}
    for c in calls:
        d = _date_of(c["created_at"])
        direction = c.get("direction") or "inbound"
        by_day[d][direction if direction in ("inbound", "outbound") else "inbound"] += 1
        by_day[d]["total"] += 1
        categories[c.get("category") or "other"] += 1
        outcomes[c.get("outcome") or "no_action"] += 1
        if c.get("answered") is False:
            missed += 1
        if c.get("outcome") in UNRESOLVED:
            unresolved += 1
        if c.get("outcome") in HUMAN:
            human += 1
        if c.get("outcome") in RESOLVED:
            resolved += 1
        if c.get("duration_seconds"):
            durations.append(c["duration_seconds"])
        if c.get("confidence_score") is not None:
            confidences.append(c["confidence_score"])
        gap = (c.get("kb_gap") or "").strip()
        if gap:
            kb_gap_counter[gap] += 1
            prev = kb_gap_meta.get(gap)
            if not prev or c["created_at"] > prev["last_seen"]:
                kb_gap_meta[gap] = {"last_seen": c["created_at"], "sample_call_id": c["id"]}

    appointments = await db.appointments.find(
        {**scope, "created_at": {"$gte": since}, "status": {"$ne": "cancelled"}},
        {"_id": 0, "created_at": 1}).to_list(5000)
    appt_by_day = Counter(_date_of(a["created_at"]) for a in appointments)

    leads = await db.contacts.find(
        {**scope, "contact_type": "lead", "created_at": {"$gte": since}},
        {"_id": 0, "created_at": 1}).to_list(5000)
    leads_by_day = Counter(_date_of(l["created_at"]) for l in leads)

    campaigns = await db.campaigns.find(scope, {"_id": 0, "id": 1, "name": 1, "campaign_type": 1,
                                                "status": 1, "targets": 1}).to_list(200)
    campaign_results, payment_outcomes = [], Counter()
    for camp in campaigns:
        oc = Counter(t["last_outcome"] for t in camp.get("targets") or [] if t.get("last_outcome"))
        campaign_results.append({"id": camp["id"], "name": camp["name"],
                                 "campaign_type": camp["campaign_type"], "status": camp["status"],
                                 "total_targets": len(camp.get("targets") or []), "outcomes": dict(oc)})
        if camp["campaign_type"] in PAYMENT_TYPES:
            payment_outcomes.update(oc)

    users = await db.users.find({**scope, "role": {"$ne": "super_admin"}},
                                {"_id": 0, "id": 1, "name": 1, "role": 1}).to_list(100)
    open_tasks = await db.tasks.find({**scope, "status": {"$in": list(OPEN_TASK_STATUSES)}},
                                     {"_id": 0, "assigned_to": 1}).to_list(5000)
    task_counts = Counter(t.get("assigned_to") for t in open_tasks)
    call_counts = Counter(c.get("assigned_to") for c in calls if c.get("assigned_to"))
    staff_workload = [{"user_id": u["id"], "name": u["name"], "role": u["role"],
                       "open_tasks": task_counts.get(u["id"], 0),
                       "assigned_calls": call_counts.get(u["id"], 0)} for u in users]

    total = len(calls)
    pct = lambda n: round(n * 100 / total, 1) if total else 0.0  # noqa: E731
    return {
        "range": {"days": days, "from": since, "to": now.isoformat()},
        "totals": {
            "calls": total, "inbound": sum(1 for c in calls if (c.get("direction") or "inbound") == "inbound"),
            "outbound": sum(1 for c in calls if c.get("direction") == "outbound"),
            "missed": missed, "unresolved": unresolved,
            "avg_duration_seconds": round(sum(durations) / len(durations)) if durations else 0,
            "avg_confidence": round(sum(confidences) / len(confidences), 2) if confidences else 0,
            "appointments_booked": len(appointments), "new_leads": len(leads),
            "ai_resolution_rate": pct(resolved), "human_intervention_rate": pct(human),
        },
        "calls_by_day": _series(by_day, start, days, keys=("inbound", "outbound", "total")),
        "calls_by_category": [{"category": k, "count": v} for k, v in categories.most_common()],
        "outcomes": [{"outcome": k, "count": v} for k, v in outcomes.most_common()],
        "appointments_by_day": _series(appt_by_day, start, days),
        "leads_by_day": _series(leads_by_day, start, days),
        "campaign_results": campaign_results,
        "payment_reminder_outcomes": [{"outcome": k, "count": v} for k, v in payment_outcomes.most_common()],
        "staff_workload": staff_workload,
        "kb_gaps": [{"topic": t, "count": n, **kb_gap_meta[t]} for t, n in kb_gap_counter.most_common(25)],
    }
