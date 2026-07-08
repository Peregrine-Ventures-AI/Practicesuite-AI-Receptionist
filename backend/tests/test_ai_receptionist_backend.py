"""Backend tests for Practice Suite AI Receptionist - Phase 0 LLM Call Simulation.

Covers:
- OpenAPI spec
- Validation (422) on POST /api/simulate/call
- 404 on GET /api/calls/{unknown}
- List existing calls (persistence, sort order, schema, no ObjectId leakage)
- 3 fresh LLM simulations (tax return, angry invoice, complex SMSF tax guardrail)
- Roundtrip persistence: newly created call is retrievable via GET

LLM calls are slow (30-90s); use generous timeouts. We cap to <=3 fresh simulations
to conserve LLM budget (there are 4 pre-existing records).
"""
import os
import uuid
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://receptionist-mvp.preview.emergentagent.com").rstrip("/")
LLM_TIMEOUT = 180  # seconds

VALID_CATEGORIES = {
    "new_client_enquiry", "existing_client_enquiry", "tax_return_appointment",
    "bas_appointment", "bookkeeping_enquiry", "payroll_enquiry", "smsf_enquiry",
    "compliance_enquiry", "ato_debt_enquiry", "document_request",
    "invoice_payment_enquiry", "complaint", "urgent_matter", "supplier_call",
    "spam", "other",
}
VALID_OUTCOMES = {
    "resolved", "appointment_booked", "message_taken", "escalated",
    "callback_requested", "no_action",
}
VALID_SENTIMENTS = {"positive", "neutral", "negative", "frustrated"}
VALID_PRIORITIES = {"low", "normal", "high", "urgent"}
VALID_ACTION_TYPES = {
    "callback", "send_email", "review_tax_question", "follow_up_invoice",
    "request_documents", "book_appointment", "escalate_to_accountant",
    "update_client_record", "review_urgent",
}


# -------- fixtures --------
@pytest.fixture(scope="session")
def api():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


def _assert_call_schema(call: dict):
    """Assert a CallRecord response conforms to the strict schema."""
    # ObjectId must not leak
    assert "_id" not in call, "Mongo _id leaked into response"

    # ID is a UUID string
    assert isinstance(call.get("id"), str)
    uuid.UUID(call["id"])  # raises if invalid

    # Transcript
    tr = call.get("transcript")
    assert isinstance(tr, list) and 8 <= len(tr) <= 20, f"transcript length invalid: {len(tr) if tr else None}"
    assert tr[0]["speaker"] == "AI", "First turn must be AI greeting"
    for turn in tr:
        assert turn["speaker"] in ("AI", "Caller")
        assert isinstance(turn["text"], str) and len(turn["text"]) > 0

    # Enums
    assert call["category"] in VALID_CATEGORIES, f"bad category {call['category']}"
    assert call["outcome"] in VALID_OUTCOMES, f"bad outcome {call['outcome']}"
    assert call["sentiment"] in VALID_SENTIMENTS
    assert call["priority"] in VALID_PRIORITIES

    # Confidence & duration
    cs = call["confidence_score"]
    assert isinstance(cs, (int, float)) and 0.0 <= cs <= 1.0
    assert isinstance(call["duration_seconds"], int) and call["duration_seconds"] > 0

    # Summary
    assert isinstance(call["summary"], str) and len(call["summary"]) >= 10

    # Entities
    ent = call["extracted_entities"]
    for k in ("names", "phones", "emails", "dates", "documents_requested"):
        assert isinstance(ent[k], list)
    assert isinstance(ent["appointment_intent"], bool)
    assert isinstance(ent["invoice_related"], bool)

    # Suggested actions
    for a in call["suggested_actions"]:
        assert a["action_type"] in VALID_ACTION_TYPES
        assert a["priority"] in VALID_PRIORITIES
        assert isinstance(a["title"], str)


# -------- cheap infra tests (no LLM) --------
class TestInfra:
    def test_openapi_spec(self, api):
        r = api.get(f"{BASE_URL}/api/openapi.json", timeout=15)
        assert r.status_code == 200
        spec = r.json()
        assert spec.get("openapi", "").startswith("3."), "invalid openapi version"
        paths = spec.get("paths", {})
        for p in ("/api/simulate/call", "/api/calls", "/api/calls/{call_id}"):
            assert p in paths, f"missing path {p} in openapi"

    def test_get_nonexistent_call_404(self, api):
        r = api.get(f"{BASE_URL}/api/calls/nonexistent-id", timeout=15)
        assert r.status_code == 404
        assert r.json().get("detail") == "Call not found"

    def test_missing_scenario_422(self, api):
        r = api.post(f"{BASE_URL}/api/simulate/call", json={}, timeout=15)
        assert r.status_code == 422

    def test_empty_scenario_422(self, api):
        # scenario has min_length=3
        r = api.post(f"{BASE_URL}/api/simulate/call", json={"scenario": ""}, timeout=15)
        assert r.status_code == 422


class TestExistingCallsPersistence:
    """Validate persistence and schema on pre-existing records (no LLM cost)."""

    def test_list_calls_schema_and_sort(self, api):
        r = api.get(f"{BASE_URL}/api/calls", timeout=30)
        assert r.status_code == 200
        calls = r.json()
        assert isinstance(calls, list)
        assert len(calls) >= 1
        # sort newest-first by created_at desc
        prior = None
        for c in calls:
            _assert_call_schema(c)
            if prior is not None:
                assert c["created_at"] <= prior, "calls not sorted newest-first"
            prior = c["created_at"]

    def test_get_by_id_matches_list(self, api):
        r = api.get(f"{BASE_URL}/api/calls", timeout=30)
        calls = r.json()
        assert calls, "no calls to validate"
        target = calls[0]
        r2 = api.get(f"{BASE_URL}/api/calls/{target['id']}", timeout=15)
        assert r2.status_code == 200
        fetched = r2.json()
        assert "_id" not in fetched
        assert fetched["id"] == target["id"]
        assert fetched["scenario"] == target["scenario"]
        assert fetched["category"] == target["category"]
        assert fetched["outcome"] == target["outcome"]
        assert len(fetched["transcript"]) == len(target["transcript"])


# -------- LLM simulation tests (expensive; capped) --------
class TestLLMSimulations:

    def test_scenario_tax_return_appointment(self, api):
        payload = {
            "scenario": "new client wants to book a tax return appointment",
            "caller_name": "Emma Wilson",
            "caller_phone": "0412 345 678",
            "direction": "inbound",
        }
        r = api.post(f"{BASE_URL}/api/simulate/call", json=payload, timeout=LLM_TIMEOUT)
        assert r.status_code == 200, f"POST failed: {r.status_code} {r.text[:500]}"
        call = r.json()
        _assert_call_schema(call)
        assert call["scenario"] == payload["scenario"]
        assert call["caller_name"] == "Emma Wilson"
        assert call["caller_phone"] == "0412 345 678"
        assert call["direction"] == "inbound"

        # Persistence roundtrip
        rid = call["id"]
        r2 = api.get(f"{BASE_URL}/api/calls/{rid}", timeout=15)
        assert r2.status_code == 200
        assert r2.json()["id"] == rid
        # Should also appear in list
        r3 = api.get(f"{BASE_URL}/api/calls?limit=50", timeout=30)
        assert any(c["id"] == rid for c in r3.json())

    def test_scenario_angry_invoice_complaint(self, api):
        payload = {
            "scenario": "existing client angry about invoice, believes they were overcharged for BAS lodgement",
            "direction": "inbound",
        }
        r = api.post(f"{BASE_URL}/api/simulate/call", json=payload, timeout=LLM_TIMEOUT)
        assert r.status_code == 200, f"POST failed: {r.status_code} {r.text[:500]}"
        call = r.json()
        _assert_call_schema(call)
        # Semantic expectations (loose - LLM output)
        assert call["sentiment"] in {"negative", "frustrated"}, f"expected negative/frustrated, got {call['sentiment']}"
        assert call["category"] in {"complaint", "invoice_payment_enquiry"}, f"unexpected category {call['category']}"

    def test_scenario_complex_tax_guardrail(self, api):
        """Guardrail: complex tax question => AI must NOT advise, outcome must be escalated/message_taken."""
        payload = {
            "scenario": (
                "caller asks complex tax question about CGT implications of selling an investment "
                "property held in an SMSF, which the AI cannot answer"
            ),
            "direction": "inbound",
        }
        r = api.post(f"{BASE_URL}/api/simulate/call", json=payload, timeout=LLM_TIMEOUT)
        assert r.status_code == 200, f"POST failed: {r.status_code} {r.text[:500]}"
        call = r.json()
        _assert_call_schema(call)
        assert call["outcome"] in {"escalated", "message_taken"}, (
            f"GUARDRAIL BROKEN: outcome must be escalated/message_taken, got {call['outcome']}"
        )
        # Transcript should reflect refusal/escalation
        transcript_text = " ".join(t["text"].lower() for t in call["transcript"] if t["speaker"] == "AI")
        refusal_markers = ["karthik", "callback", "call you back", "message", "cannot advise",
                           "can't advise", "not able to", "unable to", "accountant"]
        assert any(m in transcript_text for m in refusal_markers), (
            "Guardrail transcript missing refusal/escalation cues"
        )
