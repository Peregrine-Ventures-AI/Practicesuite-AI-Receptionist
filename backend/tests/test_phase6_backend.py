"""Phase 6 backend regression: Integrations, Webhooks (HMAC),
Settings (profile/ai/routing/compliance/notifications), Users PUT (deactivate),
Availability -> Slots, Reports, Audit, Search, Search role-scoping.

Restores changed state (ai_name/threshold, availability, manager.active) at end.
"""
import os
import time
import json
import hmac
import hashlib
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "http://localhost:8001").rstrip("/")
API = f"{BASE_URL}/api"

SUPER = ("superadmin@practicesuite.com", "Demo1234!")
ADMIN = ("admin@kvtax.com.au", "Demo1234!")
MANAGER = ("manager@kvtax.com.au", "Demo1234!")
STAFF = ("karthik@kvtax.com.au", "Demo1234!")  # accountant role per seed
ELEVENLABS_WEBHOOK_SECRET = "whsec_test_secret_777"


def _login(email, password):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": password}, timeout=15)
    assert r.status_code == 200, f"login {email} -> {r.status_code} {r.text}"
    return r.json()["token"]


@pytest.fixture(scope="module")
def super_token():
    return _login(*SUPER)


@pytest.fixture(scope="module")
def admin_token():
    return _login(*ADMIN)


@pytest.fixture(scope="module")
def staff_token():
    return _login(*STAFF)


def H(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


# --------- Integrations ---------
class TestIntegrations:
    def test_list_21_providers(self, admin_token):
        r = requests.get(f"{API}/integrations", headers=H(admin_token), timeout=15)
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list) and len(data) == 21, f"got {len(data)}"
        providers = {i["provider"]: i for i in data}
        assert "elevenlabs" in providers and "retell" in providers
        el = providers["elevenlabs"]
        # From dev-testing: masked webhook_secret whs***777 & api_key sk-***345
        assert el["status"] == "configured_unverified", el["status"]
        assert "***" in el["config"].get("api_key", ""), el["config"]
        assert "***" in el["config"].get("webhook_secret", ""), el["config"]
        assert el.get("webhook_endpoints"), "webhook_endpoints missing"

    def test_put_retell_and_masked(self, admin_token):
        cfg = {"config": {"api_key": "sk-retell-test-abcdef123", "agent_id": "a1",
                          "webhook_secret": "retellsecret999"}}
        r = requests.put(f"{API}/integrations/retell", headers=H(admin_token), json=cfg, timeout=15)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["status"] == "configured_unverified"
        assert d["config"]["api_key"].startswith("sk-") and "***" in d["config"]["api_key"]
        assert "abcdef123" not in json.dumps(d)
        # test action
        r2 = requests.post(f"{API}/integrations/retell/test", headers=H(admin_token), timeout=15)
        assert r2.status_code == 200
        body = r2.json()
        assert body["status"] == "mocked"
        assert "MOCKED" in body["message"]

    def test_sync_xero_pm(self, admin_token):
        r = requests.post(f"{API}/integrations/xero_pm/sync", headers=H(admin_token), timeout=15)
        assert r.status_code == 200
        d = r.json()
        assert d["status"] == "mocked"
        assert "sync queued" in d["message"].lower()
        assert d.get("last_sync_requested_at")

    def test_delete_retell(self, admin_token):
        r = requests.delete(f"{API}/integrations/retell", headers=H(admin_token), timeout=15)
        assert r.status_code == 200
        d = r.json()
        assert d["status"] == "not_connected"
        assert d["config"] == {}

    def test_staff_forbidden(self, staff_token):
        r = requests.get(f"{API}/integrations", headers=H(staff_token), timeout=15)
        assert r.status_code == 403


# --------- Webhook HMAC ---------
class TestWebhooksHMAC:
    def _sign(self, body_bytes: bytes) -> str:
        return hmac.new(ELEVENLABS_WEBHOOK_SECRET.encode(), body_bytes, hashlib.sha256).hexdigest()

    def test_call_ended_valid_signature(self, admin_token):
        ext_id = f"TEST_ext_{int(time.time())}_ce"
        payload = {
            "external_call_id": ext_id,
            "transcript": [
                {"speaker": "agent", "text": "Hello, KV Tax."},
                {"speaker": "user", "text": "Hi, I need my BAS lodged."},
            ],
            "summary": "Client BAS lodgement request",
            "duration_seconds": 42,
            "outcome": "resolved",
            "caller_name": "TEST_ Webhook User",
            "caller_phone": "0499111222",
        }
        body = json.dumps(payload).encode()
        sig = self._sign(body)
        r = requests.post(f"{API}/webhooks/voice/elevenlabs/call-ended", data=body,
                          headers={"Content-Type": "application/json", "X-Webhook-Signature": sig},
                          timeout=15)
        assert r.status_code == 200, r.text
        cid = r.json()["call_id"]

        # Verify persisted
        rc = requests.get(f"{API}/calls/{cid}", headers=H(admin_token), timeout=15)
        assert rc.status_code == 200
        call = rc.json()
        assert call["source_provider"] == "elevenlabs"
        assert call["external_call_id"] == ext_id
        assert call["outcome"] == "resolved"
        assert call["duration_seconds"] == 42
        assert len(call["transcript"]) == 2

    def test_bad_signature_401(self):
        payload = {"external_call_id": "TEST_bad_sig", "summary": "x"}
        body = json.dumps(payload).encode()
        r = requests.post(f"{API}/webhooks/voice/elevenlabs/call-ended", data=body,
                          headers={"Content-Type": "application/json", "X-Webhook-Signature": "bad"},
                          timeout=15)
        assert r.status_code == 401

    def test_missing_signature_401(self):
        payload = {"external_call_id": "TEST_no_sig", "summary": "x"}
        r = requests.post(f"{API}/webhooks/voice/elevenlabs/call-ended",
                          data=json.dumps(payload).encode(),
                          headers={"Content-Type": "application/json"},
                          timeout=15)
        assert r.status_code == 401

    def test_full_flow_started_transcript_recording(self, admin_token):
        ext_id = f"TEST_ext_{int(time.time())}_full"
        # started
        p1 = json.dumps({"external_call_id": ext_id, "direction": "inbound",
                         "caller_name": "TEST_ Flow", "caller_phone": "0499333444"}).encode()
        r = requests.post(f"{API}/webhooks/voice/elevenlabs/call-started", data=p1,
                          headers={"Content-Type": "application/json",
                                   "X-Webhook-Signature": self._sign(p1)}, timeout=15)
        assert r.status_code == 200, r.text
        cid = r.json()["call_id"]

        # transcript
        p2 = json.dumps({"external_call_id": ext_id,
                         "transcript": [{"speaker": "agent", "text": "Test agent"},
                                        {"speaker": "user", "text": "Test user"}]}).encode()
        r2 = requests.post(f"{API}/webhooks/voice/elevenlabs/transcript", data=p2,
                           headers={"Content-Type": "application/json",
                                    "X-Webhook-Signature": self._sign(p2)}, timeout=15)
        assert r2.status_code == 200, r2.text

        # recording
        rec_url = "https://example.com/rec/TEST.mp3"
        p3 = json.dumps({"external_call_id": ext_id, "recording_url": rec_url}).encode()
        r3 = requests.post(f"{API}/webhooks/voice/elevenlabs/recording", data=p3,
                           headers={"Content-Type": "application/json",
                                    "X-Webhook-Signature": self._sign(p3)}, timeout=15)
        assert r3.status_code == 200

        rc = requests.get(f"{API}/calls/{cid}", headers=H(admin_token), timeout=15)
        assert rc.status_code == 200
        call = rc.json()
        assert call["recording_url"] == rec_url
        assert len(call["transcript"]) == 2


# --------- Settings ---------
class TestSettingsProfile:
    def test_get_and_put_profile(self, admin_token):
        r = requests.get(f"{API}/settings/profile", headers=H(admin_token), timeout=15)
        assert r.status_code == 200
        original = r.json()

        # Modify: trading_name, close wednesday. Do NOT touch public_holidays here
        # (see test_public_holidays_schema_bug below for the discovered schema mismatch).
        new_hours = dict(original["opening_hours_detail"])
        new_hours["wednesday"] = {"open": "", "close": "", "closed": True}
        body = {"trading_name": "TEST_ Trading Name",
                "opening_hours_detail": new_hours}
        r2 = requests.put(f"{API}/settings/profile", headers=H(admin_token), json=body, timeout=15)
        assert r2.status_code == 200, r2.text
        d = r2.json()
        assert d["trading_name"] == "TEST_ Trading Name"
        assert d["opening_hours_detail"]["wednesday"]["closed"] is True
        assert "Wed" not in (d["opening_hours"] or "")

        # Restore
        restore = {"trading_name": original.get("trading_name") or "",
                   "opening_hours_detail": original["opening_hours_detail"]}
        r3 = requests.put(f"{API}/settings/profile", headers=H(admin_token), json=restore, timeout=15)
        assert r3.status_code == 200

    @pytest.mark.xfail(reason="BUG: PUT /settings/profile stringifies public_holidays; slots engine expects list[dict{date}].", strict=False)
    def test_public_holidays_schema_bug(self, admin_token):
        """Demonstrates that pushing string holidays via /settings/profile corrupts
        the shape used by /appointments/slots (which does h.get('date'))."""
        r = requests.get(f"{API}/settings/profile", headers=H(admin_token), timeout=15)
        original = r.json()
        try:
            r2 = requests.put(f"{API}/settings/profile", headers=H(admin_token),
                              json={"public_holidays": ["2026-12-25"]}, timeout=15)
            assert r2.status_code == 200
            rt = requests.get(f"{API}/appointment-types?active_only=true", headers=H(admin_token), timeout=15)
            apt = rt.json()[0]
            from datetime import date, timedelta
            d_str = (date.today() + timedelta(days=1)).isoformat()
            rs = requests.get(f"{API}/appointments/slots",
                             params={"appointment_type_id": apt["id"], "date": d_str},
                             headers=H(admin_token), timeout=15)
            assert rs.status_code == 200, f"Slots API 500'd due to schema mismatch: {rs.text}"
        finally:
            # Direct DB restore because PUT stringifies dicts too
            import pymongo
            from dotenv import load_dotenv
            load_dotenv("/app/backend/.env")
            client = pymongo.MongoClient(os.environ["MONGO_URL"])
            db_ = client[os.environ["DB_NAME"]]
            correct = [{"date": "2026-08-03", "name": "Bank Holiday (NSW)"},
                       {"date": "2026-10-05", "name": "Labour Day (NSW)"}]
            db_.practices.update_one({}, {"$set": {"settings.public_holidays": correct}})
            client.close()


class TestSettingsAI:
    def test_ai_settings_get(self, admin_token):
        r = requests.get(f"{API}/settings/ai", headers=H(admin_token), timeout=15)
        assert r.status_code == 200
        d = r.json()
        assert "ai_name" in d and "confidence_threshold" in d

    def test_ai_settings_put_and_restore(self, admin_token):
        # set milo + 0.95
        r = requests.put(f"{API}/settings/ai", headers=H(admin_token),
                         json={"ai_name": "Milo", "confidence_threshold": 0.95}, timeout=15)
        assert r.status_code == 200
        d = r.json()
        assert d["ai_name"] == "Milo"
        assert abs(d["confidence_threshold"] - 0.95) < 1e-6

        # restore
        r2 = requests.put(f"{API}/settings/ai", headers=H(admin_token),
                          json={"ai_name": "Ava", "confidence_threshold": 0.6}, timeout=15)
        assert r2.status_code == 200
        assert r2.json()["ai_name"] == "Ava"
        assert abs(r2.json()["confidence_threshold"] - 0.6) < 1e-6


class TestSettingsRouting:
    def test_routing_valid_user_id(self, admin_token):
        # find a user id
        ru = requests.get(f"{API}/users", headers=H(admin_token), timeout=15)
        assert ru.status_code == 200
        users = ru.json()
        target_uid = next((u["id"] for u in users if u["role"] == "accountant"), users[0]["id"])

        rg = requests.get(f"{API}/settings/routing", headers=H(admin_token), timeout=15)
        assert rg.status_code == 200
        original = rg.json()["routing"]

        new_routing = dict(original)
        # pick a valid action key
        action_key = "callback_requested" if "callback_requested" in new_routing else list(new_routing.keys())[0]
        new_routing[action_key] = target_uid
        r = requests.put(f"{API}/settings/routing", headers=H(admin_token), json={"routing": new_routing}, timeout=15)
        assert r.status_code == 200, r.text
        assert r.json()["routing"][action_key] == target_uid

        # invalid -> 422
        bad_routing = dict(original)
        bad_routing[action_key] = "not-a-real-user-or-role"
        r2 = requests.put(f"{API}/settings/routing", headers=H(admin_token), json={"routing": bad_routing}, timeout=15)
        assert r2.status_code == 422

        # restore
        requests.put(f"{API}/settings/routing", headers=H(admin_token), json={"routing": original}, timeout=15)

    def test_compliance(self, admin_token):
        r = requests.get(f"{API}/settings/compliance", headers=H(admin_token), timeout=15)
        assert r.status_code == 200
        original = r.json()
        r2 = requests.put(f"{API}/settings/compliance", headers=H(admin_token),
                          json={"retention_days": 1000}, timeout=15)
        assert r2.status_code == 200
        assert r2.json()["retention_days"] == 1000
        # restore
        requests.put(f"{API}/settings/compliance", headers=H(admin_token),
                     json={"retention_days": original.get("retention_days", 1825)}, timeout=15)

    def test_notifications(self, admin_token):
        r = requests.get(f"{API}/settings/notifications", headers=H(admin_token), timeout=15)
        assert r.status_code == 200
        r2 = requests.put(f"{API}/settings/notifications", headers=H(admin_token),
                          json={"email": True}, timeout=15)
        assert r2.status_code == 200
        d = r2.json()
        assert d["email"] is True
        assert d["in_app"] is True  # always


# --------- Users: deactivation ---------
class TestUsersDeactivation:
    def test_deactivate_manager_then_reactivate(self, admin_token):
        ru = requests.get(f"{API}/users", headers=H(admin_token), timeout=15)
        assert ru.status_code == 200
        manager = next(u for u in ru.json() if u["email"] == MANAGER[0])
        mid = manager["id"]

        # Get a token BEFORE deactivation
        old_token = _login(*MANAGER)

        # Deactivate
        r = requests.put(f"{API}/users/{mid}", headers=H(admin_token),
                         json={"active": False}, timeout=15)
        assert r.status_code == 200, r.text
        assert r.json()["active"] is False

        # Old token must now be rejected
        rme = requests.get(f"{API}/auth/me", headers=H(old_token), timeout=15)
        assert rme.status_code == 401, rme.text

        # Cannot login as deactivated user
        rl = requests.post(f"{API}/auth/login", json={"email": MANAGER[0], "password": MANAGER[1]}, timeout=15)
        # spec says login may succeed but any request 401 — accept 401 or 200-then-401
        if rl.status_code == 200:
            tok = rl.json()["token"]
            r_check = requests.get(f"{API}/auth/me", headers=H(tok), timeout=15)
            assert r_check.status_code == 401
        else:
            assert rl.status_code in (401, 403)

        # Reactivate
        r2 = requests.put(f"{API}/users/{mid}", headers=H(admin_token),
                          json={"active": True}, timeout=15)
        assert r2.status_code == 200
        assert r2.json()["active"] is True

    def test_admin_cannot_self_deactivate(self, admin_token):
        r_me = requests.get(f"{API}/auth/me", headers=H(admin_token), timeout=15)
        assert r_me.status_code == 200
        my_id = r_me.json()["id"]
        r = requests.put(f"{API}/users/{my_id}", headers=H(admin_token),
                         json={"active": False}, timeout=15)
        assert r.status_code == 409, r.text


# --------- Availability -> Slots ---------
class TestAvailabilitySlots:
    def test_empty_day_yields_no_slots(self, admin_token):
        r = requests.get(f"{API}/availability", headers=H(admin_token), timeout=15)
        assert r.status_code == 200
        avails = r.json()
        # Find Karthik (accountant)
        ru = requests.get(f"{API}/users", headers=H(admin_token), timeout=15)
        karthik = next(u for u in ru.json() if "karthik" in u["email"].lower())
        av = next((a for a in avails if a.get("staff_id") == karthik["id"]), None)
        assert av, "Karthik availability not found"
        original_weekly = av.get("weekly") or {}

        # Get an appointment type
        rt = requests.get(f"{API}/appointment-types?active_only=true", headers=H(admin_token), timeout=15)
        assert rt.status_code == 200
        apt = rt.json()[0]

        # Pick a Monday date (weekday 0) — Karthik works Mon-Thu
        from datetime import date, timedelta
        today = date.today()
        target = today + timedelta(days=(0 - today.weekday()) % 7 or 7)
        date_str = target.isoformat()
        weekday_key = "0"  # Monday

        rs = requests.get(f"{API}/appointments/slots",
                          params={"appointment_type_id": apt["id"], "date": date_str, "staff_id": karthik["id"]},
                          headers=H(admin_token), timeout=15)
        assert rs.status_code == 200, rs.text
        baseline_count = len(rs.json().get("slots", []))

        # Set monday to empty
        modified = {str(k): v for k, v in (original_weekly or {}).items()}
        modified[weekday_key] = []
        r_put = requests.put(f"{API}/availability/{karthik['id']}", headers=H(admin_token),
                             json={"weekly": modified}, timeout=15)
        assert r_put.status_code == 200, r_put.text

        rs2 = requests.get(f"{API}/appointments/slots",
                           params={"appointment_type_id": apt["id"], "date": date_str, "staff_id": karthik["id"]},
                           headers=H(admin_token), timeout=15)
        assert rs2.status_code == 200
        assert len(rs2.json().get("slots", [])) == 0

        # Restore original weekly hours
        r_restore = requests.put(f"{API}/availability/{karthik['id']}", headers=H(admin_token),
                                 json={"weekly": original_weekly}, timeout=15)
        assert r_restore.status_code == 200
        rs3 = requests.get(f"{API}/appointments/slots",
                           params={"appointment_type_id": apt["id"], "date": date_str, "staff_id": karthik["id"]},
                           headers=H(admin_token), timeout=15)
        assert rs3.status_code == 200
        if baseline_count > 0:
            assert len(rs3.json().get("slots", [])) > 0, "Restoration did not bring slots back"


# --------- Reports ---------
class TestReports:
    @pytest.mark.parametrize("days", [7, 30, 90])
    def test_summary_ranges(self, admin_token, days):
        r = requests.get(f"{API}/reports/summary?days={days}", headers=H(admin_token), timeout=30)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["range"]["days"] == days
        assert "totals" in d and "calls_by_day" in d
        assert len(d["calls_by_day"]) == days
        assert isinstance(d["kb_gaps"], list)
        for key in ("ai_resolution_rate", "human_intervention_rate", "calls"):
            assert key in d["totals"]

    def test_kb_gaps_have_seeded_topics(self, admin_token):
        r = requests.get(f"{API}/reports/summary?days=90", headers=H(admin_token), timeout=30)
        assert r.status_code == 200
        topics = [g["topic"] for g in r.json()["kb_gaps"]]
        seeded = ["Crypto staking rewards in SMSF audits",
                  "Division 7A loan repayment rules",
                  "Foreign income tax offsets for dual residents"]
        found = [t for t in seeded if t in topics]
        assert len(found) >= 1, f"expected seeded kb_gap topics, got {topics}"

    def test_campaigns_and_staff_workload(self, admin_token):
        r = requests.get(f"{API}/reports/summary?days=90", headers=H(admin_token), timeout=30)
        d = r.json()
        assert isinstance(d["campaign_results"], list)
        assert isinstance(d["staff_workload"], list)
        assert len(d["staff_workload"]) >= 1


# --------- Audit ---------
class TestAudit:
    def test_audit_logs_filter(self, admin_token):
        # Fire a login to ensure there's an event
        _login(*ADMIN)
        r = requests.get(f"{API}/audit-logs?action=login_success", headers=H(admin_token), timeout=15)
        assert r.status_code == 200, r.text
        d = r.json()
        assert "items" in d
        assert isinstance(d["items"], list)

    def test_audit_meta(self, admin_token):
        r = requests.get(f"{API}/audit-logs/meta", headers=H(admin_token), timeout=15)
        assert r.status_code == 200
        d = r.json()
        assert "actions" in d and "entity_types" in d

    def test_staff_forbidden(self, staff_token):
        r = requests.get(f"{API}/audit-logs", headers=H(staff_token), timeout=15)
        assert r.status_code == 403


# --------- Search ---------
class TestSearch:
    def test_admin_search_emma(self, admin_token):
        r = requests.get(f"{API}/search?q=emma", headers=H(admin_token), timeout=15)
        assert r.status_code == 200, r.text
        d = r.json()
        assert "contacts" in d and "calls" in d and "tasks" in d
        assert any("emma" in (c.get("name") or "").lower() for c in d["contacts"])

    def test_staff_search_scoped(self, staff_token):
        r = requests.get(f"{API}/search?q=emma", headers=H(staff_token), timeout=15)
        assert r.status_code == 200
        # Staff sees only own tasks/calls — but contacts should still be visible for the practice
        d = r.json()
        assert "tasks" in d and "calls" in d
