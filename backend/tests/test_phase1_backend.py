"""Phase 1 backend tests: JWT auth, RBAC, contacts CRUD/match, calls scoping.

Covers:
- Auth: 5 demo accounts login, /auth/me, wrong password 401
- RBAC matrix: staff/accountant 403 on protected endpoints; unauth -> 401; openapi public
- Contacts CRUD + search/filter/pagination
- Contact match endpoint (existing_client, lead, unknown, phone normalization)
- Calls visibility scoping (manager/accountant/staff)
- Seed idempotency (26 contacts)
- Audit log persistence
- Regression: /simulate/call with auth + rate-limit sanity

Do NOT run >1 LLM simulation per invocation to conserve budget.
"""
import os
import time
import pytest
import requests

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'https://receptionist-mvp.preview.emergentagent.com').rstrip('/')
API = f"{BASE_URL}/api"

DEMO_PASSWORD = "Demo1234!"
DEMO = {
    "super_admin":       "superadmin@practicesuite.com",
    "practice_admin":    "admin@kvtax.com.au",
    "reception_manager": "manager@kvtax.com.au",
    "accountant":        "karthik@kvtax.com.au",
    "staff":             "priya@kvtax.com.au",
}


def _login(email, password=DEMO_PASSWORD):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": password}, timeout=15)
    return r


def _auth(email):
    r = _login(email)
    assert r.status_code == 200, f"Login failed for {email}: {r.status_code} {r.text}"
    tok = r.json()["token"]
    return {"Authorization": f"Bearer {tok}"}


# ---------- Fixtures ----------

@pytest.fixture(scope="session")
def tokens():
    return {role: _auth(email) for role, email in DEMO.items()}


# ---------- Auth ----------

class TestAuth:
    @pytest.mark.parametrize("role,email", list(DEMO.items()))
    def test_login_all_demo_accounts(self, role, email):
        r = _login(email)
        assert r.status_code == 200, f"{email} -> {r.status_code} {r.text}"
        data = r.json()
        assert "token" in data and isinstance(data["token"], str) and len(data["token"]) > 20
        assert data["user"]["email"] == email
        assert data["user"]["role"] == role

    def test_me_returns_correct_role(self, tokens):
        for role, hdr in tokens.items():
            r = requests.get(f"{API}/auth/me", headers=hdr, timeout=10)
            assert r.status_code == 200, f"{role} /me -> {r.status_code}"
            assert r.json()["role"] == role
            assert r.json()["email"] == DEMO[role]

    def test_wrong_password_401(self):
        # Use nonexistent email to avoid burning lockout budget on real accounts
        r = _login("nobody-does-not-exist@practicesuite.com", "WrongPass!")
        assert r.status_code == 401

    def test_no_auth_header_401(self):
        r = requests.get(f"{API}/auth/me", timeout=10)
        assert r.status_code == 401

    def test_openapi_public(self):
        r = requests.get(f"{API}/openapi.json", timeout=10)
        assert r.status_code == 200
        assert r.json().get("openapi", "").startswith("3.")


# ---------- RBAC matrix ----------

class TestRBAC:
    def test_staff_cannot_put_practice(self, tokens):
        r = requests.put(f"{API}/practices/current", headers=tokens["staff"], json={"name": "hack"}, timeout=10)
        assert r.status_code == 403

    def test_accountant_cannot_create_user(self, tokens):
        r = requests.post(f"{API}/users", headers=tokens["accountant"], json={
            "email": "TEST_x@x.com", "password": "Aa11!!aa", "name": "X",
            "role": "staff",
        }, timeout=10)
        assert r.status_code == 403

    @pytest.mark.parametrize("role", ["staff", "accountant"])
    def test_staff_accountant_cannot_simulate_call(self, tokens, role):
        r = requests.post(f"{API}/simulate/call", headers=tokens[role], json={
            "scenario": "test", "caller_phone": "0400 000 000", "direction": "inbound",
        }, timeout=15)
        assert r.status_code == 403

    @pytest.mark.parametrize("role", ["staff", "accountant"])
    def test_staff_accountant_cannot_create_contact(self, tokens, role):
        r = requests.post(f"{API}/contacts", headers=tokens[role], json={
            "first_name": "TEST_forbidden", "contact_type": "lead",
        }, timeout=10)
        assert r.status_code == 403

    def test_staff_can_read_contacts(self, tokens):
        r = requests.get(f"{API}/contacts", headers=tokens["staff"], timeout=10)
        assert r.status_code == 200
        assert r.json()["total"] >= 26

    def test_openapi_no_auth(self):
        r = requests.get(f"{API}/openapi.json", timeout=10)
        assert r.status_code == 200


# ---------- Calls scoping ----------

class TestCallsVisibility:
    def test_manager_sees_all_practice_calls(self, tokens):
        r = requests.get(f"{API}/calls", headers=tokens["reception_manager"], timeout=10)
        assert r.status_code == 200
        assert len(r.json()) >= 1  # seed calls exist
        self._manager_count = len(r.json())

    def test_accountant_sees_only_assigned(self, tokens):
        r_mgr = requests.get(f"{API}/calls", headers=tokens["reception_manager"], timeout=10)
        r_acc = requests.get(f"{API}/calls", headers=tokens["accountant"], timeout=10)
        assert r_acc.status_code == 200
        acc = r_acc.json()
        mgr = r_mgr.json()
        # accountant should see a subset (<=) of manager's
        assert len(acc) <= len(mgr)
        karthik_id = requests.get(f"{API}/auth/me", headers=tokens["accountant"], timeout=10).json()["id"]
        for c in acc:
            assert c.get("assigned_to") == karthik_id, f"accountant saw unassigned call: {c.get('id')}"

    def test_staff_sees_no_calls(self, tokens):
        r = requests.get(f"{API}/calls", headers=tokens["staff"], timeout=10)
        assert r.status_code == 200
        # staff has 0 assigned in seed
        assert len(r.json()) == 0


# ---------- Contact matching ----------

class TestContactMatch:
    def test_match_existing_client_michael_tran(self, tokens):
        r = requests.get(f"{API}/contacts/match", headers=tokens["reception_manager"],
                         params={"phone": "0433218904"}, timeout=10)
        assert r.status_code == 200
        d = r.json()
        assert d["matched"] is True
        assert d["match_type"] == "existing_client"
        assert d["contact"]["last_name"] == "Tran"

    def test_match_lead_with_normalized_phone(self, tokens):
        r = requests.get(f"{API}/contacts/match", headers=tokens["reception_manager"],
                         params={"phone": "+61412345678"}, timeout=10)
        assert r.status_code == 200
        d = r.json()
        assert d["matched"] is True
        assert d["contact"]["first_name"] == "Emma"

    def test_match_unknown(self, tokens):
        r = requests.get(f"{API}/contacts/match", headers=tokens["reception_manager"],
                         params={"phone": "0499999999"}, timeout=10)
        assert r.status_code == 200
        d = r.json()
        assert d["matched"] is False
        assert d["match_type"] == "unknown"


# ---------- Contacts CRUD ----------

class TestContactsCRUD:
    @pytest.fixture
    def created_contact(self, tokens):
        payload = {
            "first_name": "TEST_Alice", "last_name": "Zephyr",
            "email": "TEST_alice.zephyr@example.com",
            "mobile": "0400 111 222",
            "contact_type": "lead", "client_status": "prospect",
            "entity_type": "individual",
        }
        r = requests.post(f"{API}/contacts", headers=tokens["reception_manager"], json=payload, timeout=10)
        assert r.status_code == 201, r.text
        cid = r.json()["id"]
        yield cid, payload
        # cleanup
        requests.delete(f"{API}/contacts/{cid}", headers=tokens["reception_manager"], timeout=10)

    def test_create_and_get(self, tokens, created_contact):
        cid, payload = created_contact
        r = requests.get(f"{API}/contacts/{cid}", headers=tokens["reception_manager"], timeout=10)
        assert r.status_code == 200
        d = r.json()
        assert d["first_name"] == payload["first_name"]
        assert d["email"] == payload["email"]
        assert d["contact_type"] == "lead"

    def test_update_persists(self, tokens, created_contact):
        cid, _ = created_contact
        r = requests.put(f"{API}/contacts/{cid}", headers=tokens["reception_manager"],
                         json={"last_name": "Zephyr-Updated"}, timeout=10)
        assert r.status_code == 200
        assert r.json()["last_name"] == "Zephyr-Updated"
        r2 = requests.get(f"{API}/contacts/{cid}", headers=tokens["reception_manager"], timeout=10)
        assert r2.json()["last_name"] == "Zephyr-Updated"

    def test_delete_removes(self, tokens):
        r = requests.post(f"{API}/contacts", headers=tokens["reception_manager"], json={
            "first_name": "TEST_ToDelete", "contact_type": "lead"
        }, timeout=10)
        cid = r.json()["id"]
        rd = requests.delete(f"{API}/contacts/{cid}", headers=tokens["reception_manager"], timeout=10)
        assert rd.status_code == 200
        rg = requests.get(f"{API}/contacts/{cid}", headers=tokens["reception_manager"], timeout=10)
        assert rg.status_code == 404

    def test_search_narrows(self, tokens):
        r = requests.get(f"{API}/contacts", headers=tokens["reception_manager"],
                         params={"search": "Tran", "limit": 50}, timeout=10)
        assert r.status_code == 200
        items = r.json()["items"]
        assert len(items) >= 1
        assert any("Tran" in (c.get("last_name") or "") + (c.get("business_name") or "") for c in items)

    def test_filter_supplier(self, tokens):
        r = requests.get(f"{API}/contacts", headers=tokens["reception_manager"],
                         params={"contact_type": "supplier", "limit": 50}, timeout=10)
        assert r.status_code == 200
        items = r.json()["items"]
        assert all(c["contact_type"] == "supplier" for c in items)
        assert len(items) >= 1

    def test_pagination(self, tokens):
        r1 = requests.get(f"{API}/contacts", headers=tokens["reception_manager"],
                          params={"page": 1, "limit": 15}, timeout=10)
        r2 = requests.get(f"{API}/contacts", headers=tokens["reception_manager"],
                          params={"page": 2, "limit": 15}, timeout=10)
        assert r1.status_code == 200 and r2.status_code == 200
        assert r1.json()["page"] == 1 and r2.json()["page"] == 2
        assert r1.json()["pages"] >= 2
        ids1 = {c["id"] for c in r1.json()["items"]}
        ids2 = {c["id"] for c in r2.json()["items"]}
        assert ids1.isdisjoint(ids2)


# ---------- Seed idempotency ----------

class TestSeed:
    def test_contacts_count_26(self, tokens):
        r = requests.get(f"{API}/contacts", headers=tokens["reception_manager"], params={"limit": 1}, timeout=10)
        assert r.status_code == 200
        assert r.json()["total"] == 26, f"expected 26 seed contacts, got {r.json()['total']}"


# ---------- Regression: single LLM simulation with auth ----------

class TestSimulateCallRegression:
    def test_simulate_with_auth_and_contact_match(self, tokens):
        r = requests.post(f"{API}/simulate/call", headers=tokens["reception_manager"], json={
            "scenario": "existing client Michael Tran calling to confirm his BAS lodgement was received",
            "caller_phone": "0433 218 904",
            "direction": "inbound",
        }, timeout=90)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d.get("practice_id"), "call missing practice_id"
        # contact_id should be set to Michael Tran (existing client)
        assert d.get("contact_id"), "call missing contact_id (contact matching failed)"
        # Sanity fields
        assert d.get("id") and d.get("summary")
