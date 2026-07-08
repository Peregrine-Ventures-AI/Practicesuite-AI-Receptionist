"""Phase 5 backend tests — Outbound campaigns + WhatsApp module (SIMULATED).

Uses env REACT_APP_BACKEND_URL. All calls hit /api routes.

Requires: superadmin@practicesuite.com / Demo1234! and manager@kvtax.com.au.
LLM-backed endpoints (campaign run, whatsapp suggest/simulate) have long timeouts.
"""
import os
import io
import time
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
LONG_TIMEOUT = 300  # up to 5 min for campaign run
MED_TIMEOUT = 90    # up to 90s for LLM suggest/simulate


# ---------------- Fixtures ----------------

@pytest.fixture(scope="module")
def super_token():
    r = requests.post(f"{BASE_URL}/api/auth/login",
                      json={"email": "superadmin@practicesuite.com", "password": "Demo1234!"},
                      timeout=15)
    assert r.status_code == 200, r.text
    return r.json()["token"]


@pytest.fixture(scope="module")
def admin_token():
    r = requests.post(f"{BASE_URL}/api/auth/login",
                      json={"email": "admin@kvtax.com.au", "password": "Demo1234!"},
                      timeout=15)
    assert r.status_code == 200, r.text
    return r.json()["token"]


@pytest.fixture(scope="module")
def manager_token():
    r = requests.post(f"{BASE_URL}/api/auth/login",
                      json={"email": "manager@kvtax.com.au", "password": "Demo1234!"},
                      timeout=15)
    assert r.status_code == 200, r.text
    return r.json()["token"]


def auth(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


# ---------------- Outbound Campaigns ----------------

class TestOutboundCampaigns:

    def test_list_campaigns_seeded(self, super_token):
        r = requests.get(f"{BASE_URL}/api/campaigns", headers=auth(super_token), timeout=15)
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)
        assert len(data) >= 2, f"Expected 2+ seeded campaigns, got {len(data)}"
        for c in data:
            for f in ("total_targets", "called", "retry_pending", "pending", "outcome_breakdown"):
                assert f in c, f"Progress field {f} missing in campaign {c.get('name')}"
        names = [c["name"] for c in data]
        assert "July invoice reminders" in names or "August appointment reminders" in names

    def test_create_and_run_campaign(self, super_token, manager_token):
        # get contacts
        rc = requests.get(f"{BASE_URL}/api/contacts", headers=auth(manager_token), timeout=15)
        assert rc.status_code == 200
        contacts_env = rc.json()
        contact_list = contacts_env if isinstance(contacts_env, list) else contacts_env.get("items", [])
        # pick 3 with phone/mobile
        picked = []
        for c in contact_list:
            if c.get("mobile") or c.get("phone"):
                picked.append(c["id"])
            if len(picked) >= 3:
                break
        assert len(picked) >= 3, "Not enough contacts with phone"

        payload = {
            "name": "TEST_Phase5 batch run",
            "campaign_type": "general_checkin",
            "script_text": "Just a quick friendly check-in from KV Tax & Accounting.",
            "voice_provider": "simulated",
            "contact_ids": picked,
            "max_attempts": 2,
            "retry_interval_minutes": 60,
            "fallback_channel": "email",
        }
        rcr = requests.post(f"{BASE_URL}/api/campaigns", headers=auth(manager_token),
                            json=payload, timeout=15)
        assert rcr.status_code == 201, rcr.text
        camp = rcr.json()
        cid = camp["id"]
        assert camp["total_targets"] == 3
        assert camp["status"] in ("draft", "scheduled")

        # Run batch (may make 3 live LLM calls)
        rr = requests.post(f"{BASE_URL}/api/campaigns/{cid}/run",
                           headers=auth(manager_token), timeout=LONG_TIMEOUT)
        assert rr.status_code == 200, rr.text
        result = rr.json()
        assert "batch_result" in result
        br = result["batch_result"]
        assert "processed" in br
        assert len(br["processed"]) >= 1, "Batch should process at least one target"
        modes = set(p["generation_mode"] for p in br["processed"])
        assert modes.issubset({"llm", "template"}), f"Unexpected modes: {modes}"

        # Verify each processed entry has outcome
        for p in br["processed"]:
            assert p.get("outcome"), f"missing outcome: {p}"

        # Fetch calls -> should include outbound calls with this campaign_id
        rcalls = requests.get(f"{BASE_URL}/api/calls?direction=outbound",
                              headers=auth(manager_token), timeout=15)
        assert rcalls.status_code == 200
        env = rcalls.json()
        items = env.get("items", []) if isinstance(env, dict) else env
        campaign_calls = [c for c in items if c.get("campaign_id") == cid]
        assert len(campaign_calls) >= 1, "No calls persisted for the campaign"

        # Verify targets updated
        rg = requests.get(f"{BASE_URL}/api/campaigns/{cid}", headers=auth(manager_token), timeout=15)
        assert rg.status_code == 200
        detail = rg.json()
        touched = [t for t in detail["targets"] if t["attempts"] > 0]
        assert len(touched) >= 1
        # statuses valid
        for t in touched:
            assert t["status"] in ("called", "retry_pending")

        # If any no_answer/voicemail => retry_pending must have next_retry_at
        for t in detail["targets"]:
            if t["status"] == "retry_pending":
                assert t.get("next_retry_at") is not None

        # Store id for retry test via env-like class attr
        TestOutboundCampaigns._created_id = cid

    def test_run_batch_retry_pickup(self, manager_token):
        cid = getattr(TestOutboundCampaigns, "_created_id", None)
        if not cid:
            pytest.skip("No created campaign from previous test")
        rg = requests.get(f"{BASE_URL}/api/campaigns/{cid}",
                          headers=auth(manager_token), timeout=15)
        detail = rg.json()
        pending = sum(1 for t in detail["targets"] if t["status"] in ("pending", "retry_pending"))
        if pending == 0:
            pytest.skip("No pending or retry_pending targets to test retry")
        rr = requests.post(f"{BASE_URL}/api/campaigns/{cid}/run",
                           headers=auth(manager_token), timeout=LONG_TIMEOUT)
        assert rr.status_code == 200, rr.text
        br = rr.json()["batch_result"]
        assert len(br["processed"]) >= 1

    def test_elevenlabs_provider_returns_409(self, manager_token):
        rc = requests.get(f"{BASE_URL}/api/contacts", headers=auth(manager_token), timeout=15)
        contact_list = rc.json() if isinstance(rc.json(), list) else rc.json().get("items", [])
        cid = next((c["id"] for c in contact_list if c.get("mobile") or c.get("phone")), None)
        assert cid is not None
        payload = {
            "name": "TEST_Phase5 elevenlabs mock",
            "campaign_type": "general_checkin",
            "script_text": "Test.",
            "voice_provider": "elevenlabs",
            "contact_ids": [cid],
        }
        rcr = requests.post(f"{BASE_URL}/api/campaigns", headers=auth(manager_token),
                            json=payload, timeout=15)
        assert rcr.status_code == 201, rcr.text
        camp_id = rcr.json()["id"]
        rr = requests.post(f"{BASE_URL}/api/campaigns/{camp_id}/run",
                           headers=auth(manager_token), timeout=15)
        assert rr.status_code == 409, f"expected 409 got {rr.status_code}: {rr.text}"
        assert "MOCKED" in rr.text or "not connected" in rr.text.lower()

    def test_parse_csv(self, manager_token):
        csv_data = "phone,name\n0412 345 678,Emma Wilson\n0499 000 111,Brand New Lead\njunk,X\n"
        files = {"file": ("targets.csv", csv_data.encode("utf-8"), "text/csv")}
        r = requests.post(f"{BASE_URL}/api/campaigns/parse-csv",
                          headers={"Authorization": f"Bearer {manager_token}"},
                          files=files, timeout=15)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["total_rows"] == 3
        assert data["skipped"] == 1, f"expected 1 skipped: {data}"
        # matched can be 1 (Emma) or 0 depending on phone normalization; created also possible
        assert len(data["matched"]) + len(data["created"]) == 2
        # Emma Wilson (existing contact 0412 345 678) should match
        matched_names = [m["name"] for m in data["matched"]]
        assert any("Emma" in n for n in matched_names) or len(data["matched"]) >= 1

    def test_followup_task_exists_billing(self, super_token):
        r = requests.get(f"{BASE_URL}/api/tasks?escalation_type=billing_follow_up",
                         headers=auth(super_token), timeout=15)
        assert r.status_code == 200, r.text
        env = r.json()
        items = env.get("items", []) if isinstance(env, dict) else env
        assert len(items) >= 1, "Expected seeded billing_follow_up task from July campaign"
        # Should link back to a call
        assert any(t.get("source_call_id") for t in items)


# ---------------- WhatsApp ----------------

class TestWhatsApp:

    def test_conversations_list(self, manager_token):
        r = requests.get(f"{BASE_URL}/api/whatsapp/conversations",
                         headers=auth(manager_token), timeout=15)
        assert r.status_code == 200, r.text
        convos = r.json()
        assert isinstance(convos, list)
        assert len(convos) >= 4, f"Expected 4+ seeded conversations, got {len(convos)}"
        # Structure
        for c in convos:
            assert "opt_in" in c
            assert "phone" in c
            assert "status" in c
        # Mark Nguyen (opt-out)
        mark = [c for c in convos if (c.get("contact_name") or "").lower().find("mark") >= 0]
        assert mark, "Expected Mark Nguyen conversation"
        assert mark[0]["opt_in"] is False
        TestWhatsApp._mark_id = mark[0]["id"]
        # Emma
        emma = [c for c in convos if (c.get("contact_name") or "").lower().find("emma") >= 0]
        assert emma, "Expected Emma Wilson conversation"
        TestWhatsApp._emma_id = emma[0]["id"]

    def test_send_to_opted_out_blocked(self, manager_token):
        cid = getattr(TestWhatsApp, "_mark_id", None)
        assert cid, "run test_conversations_list first"
        r = requests.post(f"{BASE_URL}/api/whatsapp/conversations/{cid}/messages",
                          headers=auth(manager_token),
                          json={"text": "test hello"}, timeout=15)
        assert r.status_code == 409, f"expected 409 opt-out: {r.text}"

    def test_ai_suggest_reply(self, manager_token):
        cid = getattr(TestWhatsApp, "_emma_id", None)
        assert cid, "run test_conversations_list first"
        r = requests.post(f"{BASE_URL}/api/whatsapp/conversations/{cid}/suggest",
                          headers=auth(manager_token), timeout=MED_TIMEOUT)
        assert r.status_code == 200, r.text
        data = r.json()
        assert "suggestion" in data
        assert isinstance(data["suggestion"], str)
        assert len(data["suggestion"]) > 5

    def test_simulate_inbound(self, manager_token):
        payload = {"phone": "0466 000 777", "topic": "asking about GST registration"}
        r = requests.post(f"{BASE_URL}/api/whatsapp/simulate",
                          headers=auth(manager_token), json=payload, timeout=MED_TIMEOUT)
        assert r.status_code == 200, r.text
        convo = r.json()
        assert convo["phone"] == "0466 000 777" or convo.get("phone")
        assert len(convo.get("messages", [])) >= 1
        assert convo["messages"][-1]["direction"] == "inbound"
        TestWhatsApp._sim_id = convo["id"]

    def test_escalate_to_task(self, manager_token):
        cid = getattr(TestWhatsApp, "_emma_id", None)
        assert cid, "run test_conversations_list first"
        r = requests.post(f"{BASE_URL}/api/whatsapp/conversations/{cid}/escalate",
                          headers=auth(manager_token),
                          json={"title": "TEST_ Escalate Emma"}, timeout=15)
        assert r.status_code == 200, r.text
        data = r.json()
        assert "task" in data
        task = data["task"]
        assert task["escalation_type"] == "admin_follow_up"
        assert task["title"].startswith("TEST_")
        # Linked task id in conversation
        assert task["id"] in data["conversation"]["linked_task_ids"]

    def test_template_approval_enforcement(self, admin_token, manager_token):
        # Find draft template (Onboarding)
        rt = requests.get(f"{BASE_URL}/api/whatsapp/templates",
                          headers=auth(manager_token), timeout=15)
        assert rt.status_code == 200
        templates = rt.json()
        onboarding = next((t for t in templates if t["name"].lower() == "onboarding"), None)
        assert onboarding, "Expected seeded 'Onboarding' draft template"
        assert onboarding["approval_status"] == "draft"

        # Pick a valid open conversation (Emma)
        cid = getattr(TestWhatsApp, "_emma_id", None)

        # Ensure approval required (default true, but reset)
        rs = requests.put(f"{BASE_URL}/api/whatsapp/settings",
                         headers=auth(admin_token),
                         json={"require_template_approval": True}, timeout=15)
        assert rs.status_code == 200

        # Send with draft template -> 409
        r = requests.post(f"{BASE_URL}/api/whatsapp/conversations/{cid}/messages",
                          headers=auth(manager_token),
                          json={"text": "Welcome!", "template_id": onboarding["id"]}, timeout=15)
        assert r.status_code == 409, r.text

        # Turn off approval enforcement
        rs = requests.put(f"{BASE_URL}/api/whatsapp/settings",
                         headers=auth(admin_token),
                         json={"require_template_approval": False}, timeout=15)
        assert rs.status_code == 200

        # Now sending with draft template should succeed
        r2 = requests.post(f"{BASE_URL}/api/whatsapp/conversations/{cid}/messages",
                           headers=auth(manager_token),
                           json={"text": "Welcome (test)!", "template_id": onboarding["id"]}, timeout=15)
        assert r2.status_code == 200, r2.text

        # Restore setting to True
        rs = requests.put(f"{BASE_URL}/api/whatsapp/settings",
                         headers=auth(admin_token),
                         json={"require_template_approval": True}, timeout=15)
        assert rs.status_code == 200

    def test_missing_documents_task_filter(self, manager_token):
        r = requests.get(f"{BASE_URL}/api/tasks?escalation_type=missing_documents",
                         headers=auth(manager_token), timeout=15)
        assert r.status_code == 200
        env = r.json()
        items = env.get("items", []) if isinstance(env, dict) else env
        assert len(items) >= 1, "Expected seeded WhatsApp missing_documents follow-up task"

    def test_dashboard_summary_includes_wa_outbound(self, manager_token):
        r = requests.get(f"{BASE_URL}/api/dashboard/summary",
                         headers=auth(manager_token), timeout=15)
        assert r.status_code == 200
        data = r.json()
        week = data.get("week") or {}
        # keys may include whatsapp_messages / outbound_calls
        assert "whatsapp_messages" in week or "whatsapp_messages" in data, f"missing whatsapp_messages: {data}"
        assert "outbound_calls" in week or "outbound_calls" in data, f"missing outbound_calls: {data}"
        wa = week.get("whatsapp_messages", data.get("whatsapp_messages", 0))
        ob = week.get("outbound_calls", data.get("outbound_calls", 0))
        assert wa > 0, f"whatsapp_messages should be > 0, got {wa}"
        assert ob > 0, f"outbound_calls should be > 0, got {ob}"
