"""Phase 4 backend tests — KB (categories/articles/workflow/versions/attachments), Scripts, Rules, Audit logs.

Cost-conscious: exercises MAX 1 live LLM /api/simulate/call (pricing scenario).
Uses the demo seed accounts in /app/memory/test_credentials.md.
"""
import io
import os
import pytest
import requests

_BASE = os.environ.get("REACT_APP_BACKEND_URL")
if not _BASE:
    with open("/app/frontend/.env") as f:
        for line in f:
            if line.startswith("REACT_APP_BACKEND_URL="):
                _BASE = line.strip().split("=", 1)[1]
                break
BASE_URL = _BASE.rstrip("/") + "/api"
TIMEOUT = 30
LLM_TIMEOUT = 120


def _login(email, password="Demo1234!"):
    r = requests.post(f"{BASE_URL}/auth/login", json={"email": email, "password": password}, timeout=TIMEOUT)
    assert r.status_code == 200, f"Login {email} failed: {r.status_code} {r.text}"
    return r.json()["token"]


def _h(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="module")
def admin_token():
    return _login("admin@kvtax.com.au")


@pytest.fixture(scope="module")
def manager_token():
    return _login("manager@kvtax.com.au")


@pytest.fixture(scope="module")
def accountant_token():
    return _login("karthik@kvtax.com.au")


# ---------------- Seeds ----------------

def test_seed_categories(admin_token):
    r = requests.get(f"{BASE_URL}/kb/categories", headers=_h(admin_token), timeout=TIMEOUT)
    assert r.status_code == 200
    cats = r.json()
    assert len(cats) >= 7, f"expected >=7 categories, got {len(cats)}"
    assert all("name" in c and "id" in c for c in cats)


def test_seed_articles_and_filters(admin_token):
    r = requests.get(f"{BASE_URL}/kb/articles?limit=100", headers=_h(admin_token), timeout=TIMEOUT)
    assert r.status_code == 200
    data = r.json()
    assert data["total"] >= 14, f"expected >=14 articles, got {data['total']}"

    # status filter
    r = requests.get(f"{BASE_URL}/kb/articles?status=approved&limit=100", headers=_h(admin_token), timeout=TIMEOUT)
    assert r.status_code == 200
    approved = r.json()["items"]
    assert len(approved) >= 10
    assert all(a["status"] == "approved" for a in approved)

    # search filter
    r = requests.get(f"{BASE_URL}/kb/articles?search=pricing&limit=100", headers=_h(admin_token), timeout=TIMEOUT)
    assert r.status_code == 200
    items = r.json()["items"]
    assert len(items) >= 1
    assert any("pricing" in (a["title"] + a["body"]).lower() for a in items)

    # category filter
    cats = requests.get(f"{BASE_URL}/kb/categories", headers=_h(admin_token), timeout=TIMEOUT).json()
    cat_id = cats[0]["id"]
    r = requests.get(f"{BASE_URL}/kb/articles?category_id={cat_id}&limit=100", headers=_h(admin_token), timeout=TIMEOUT)
    assert r.status_code == 200
    for it in r.json()["items"]:
        assert it["category_id"] == cat_id


# ---------------- CRUD & RBAC ----------------

@pytest.fixture(scope="module")
def created_article_id(admin_token):
    payload = {"title": "TEST_ Phase4 Article", "body": "## Original\nfirst content", "tags": ["test"]}
    r = requests.post(f"{BASE_URL}/kb/articles", json=payload, headers=_h(admin_token), timeout=TIMEOUT)
    assert r.status_code == 201, r.text
    data = r.json()
    assert data["status"] == "draft"
    assert data["version"] == 1
    yield data["id"]
    # cleanup
    requests.delete(f"{BASE_URL}/kb/articles/{data['id']}", headers=_h(admin_token), timeout=TIMEOUT)


def test_rbac_accountant_cannot_create_article(accountant_token):
    r = requests.post(f"{BASE_URL}/kb/articles",
                      json={"title": "TEST_ nope", "body": "x"},
                      headers=_h(accountant_token), timeout=TIMEOUT)
    assert r.status_code == 403


def test_rbac_manager_can_create_but_not_approve(manager_token):
    r = requests.post(f"{BASE_URL}/kb/articles",
                      json={"title": "TEST_ manager draft", "body": "mgr wrote"},
                      headers=_h(manager_token), timeout=TIMEOUT)
    assert r.status_code == 201
    aid = r.json()["id"]

    # submit works
    r2 = requests.post(f"{BASE_URL}/kb/articles/{aid}/submit", headers=_h(manager_token), timeout=TIMEOUT)
    assert r2.status_code == 200
    assert r2.json()["status"] == "pending_approval"

    # approve blocked for manager
    r3 = requests.post(f"{BASE_URL}/kb/articles/{aid}/approve", headers=_h(manager_token), timeout=TIMEOUT)
    assert r3.status_code == 403

    # cleanup
    admin = _login("admin@kvtax.com.au")
    requests.delete(f"{BASE_URL}/kb/articles/{aid}", headers=_h(admin), timeout=TIMEOUT)


def test_edit_snapshots_version_and_increments(admin_token, created_article_id):
    aid = created_article_id
    r = requests.put(f"{BASE_URL}/kb/articles/{aid}", json={"body": "## Edited\nnew content"},
                     headers=_h(admin_token), timeout=TIMEOUT)
    assert r.status_code == 200
    assert r.json()["version"] == 2

    r2 = requests.get(f"{BASE_URL}/kb/articles/{aid}/versions", headers=_h(admin_token), timeout=TIMEOUT)
    assert r2.status_code == 200
    versions = r2.json()
    assert len(versions) >= 1
    # v1 snapshot must contain original content
    v1 = [v for v in versions if v["version"] == 1][0]
    assert "Original" in v1["body"]


# ---------------- Approval workflow ----------------

def test_workflow_submit_approve_reject(admin_token, created_article_id):
    aid = created_article_id
    # currently draft v2
    r = requests.post(f"{BASE_URL}/kb/articles/{aid}/submit", headers=_h(admin_token), timeout=TIMEOUT)
    assert r.status_code == 200 and r.json()["status"] == "pending_approval"

    # 409 if resubmit
    r2 = requests.post(f"{BASE_URL}/kb/articles/{aid}/submit", headers=_h(admin_token), timeout=TIMEOUT)
    assert r2.status_code == 409

    # approve
    r3 = requests.post(f"{BASE_URL}/kb/articles/{aid}/approve", headers=_h(admin_token), timeout=TIMEOUT)
    assert r3.status_code == 200 and r3.json()["status"] == "approved"
    assert r3.json()["approved_by"]

    # editing approved resets to draft, clears approved_by
    r4 = requests.put(f"{BASE_URL}/kb/articles/{aid}", json={"body": "## Edited again\nv3"},
                      headers=_h(admin_token), timeout=TIMEOUT)
    assert r4.status_code == 200
    assert r4.json()["status"] == "draft"
    assert r4.json()["approved_by"] is None

    # re-submit and reject
    requests.post(f"{BASE_URL}/kb/articles/{aid}/submit", headers=_h(admin_token), timeout=TIMEOUT)
    r5 = requests.post(f"{BASE_URL}/kb/articles/{aid}/reject", headers=_h(admin_token), timeout=TIMEOUT)
    assert r5.status_code == 200 and r5.json()["status"] == "draft"


def test_version_restore(admin_token, created_article_id):
    aid = created_article_id
    versions = requests.get(f"{BASE_URL}/kb/articles/{aid}/versions",
                            headers=_h(admin_token), timeout=TIMEOUT).json()
    v1 = [v for v in versions if v["version"] == 1][0]
    before = requests.get(f"{BASE_URL}/kb/articles/{aid}", headers=_h(admin_token), timeout=TIMEOUT).json()
    r = requests.post(f"{BASE_URL}/kb/articles/{aid}/versions/{v1['id']}/restore",
                     headers=_h(admin_token), timeout=TIMEOUT)
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "draft"
    assert data["version"] == before["version"] + 1
    assert "Original" in data["body"]


# ---------------- Attachments ----------------

def test_attachment_upload_extract_download_delete(admin_token, created_article_id):
    aid = created_article_id
    txt = b"This is a TEST attachment for extraction. Keywords: superannuation, ATO."
    files = {"file": ("TEST_note.txt", io.BytesIO(txt), "text/plain")}
    r = requests.post(f"{BASE_URL}/kb/articles/{aid}/attachments",
                     files=files, headers=_h(admin_token), timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    art = r.json()
    assert len(art["attachments"]) >= 1
    att = art["attachments"][-1]
    assert att["extracted"] is True
    assert "superannuation" in (att.get("extracted_text") or "")

    # download
    dl = requests.get(f"{BASE_URL}/kb/attachments/{att['id']}/download",
                     headers=_h(admin_token), timeout=TIMEOUT)
    assert dl.status_code == 200
    assert b"superannuation" in dl.content

    # invalid extension rejected
    bad_files = {"file": ("evil.exe", io.BytesIO(b"MZ"), "application/octet-stream")}
    r2 = requests.post(f"{BASE_URL}/kb/articles/{aid}/attachments",
                      files=bad_files, headers=_h(admin_token), timeout=TIMEOUT)
    assert r2.status_code == 422

    # oversized rejected (>10MB)
    big = b"x" * (10 * 1024 * 1024 + 100)
    big_files = {"file": ("big.txt", io.BytesIO(big), "text/plain")}
    r3 = requests.post(f"{BASE_URL}/kb/articles/{aid}/attachments",
                     files=big_files, headers=_h(admin_token), timeout=60)
    assert r3.status_code == 413

    # delete attachment
    r4 = requests.delete(f"{BASE_URL}/kb/articles/{aid}/attachments/{att['id']}",
                        headers=_h(admin_token), timeout=TIMEOUT)
    assert r4.status_code == 200
    remaining_ids = [a["id"] for a in r4.json()["attachments"]]
    assert att["id"] not in remaining_ids


# ---------------- Scripts ----------------

def test_scripts_seed_and_crud_and_rbac(manager_token, accountant_token):
    r = requests.get(f"{BASE_URL}/scripts", headers=_h(manager_token), timeout=TIMEOUT)
    assert r.status_code == 200
    scripts = r.json()
    assert len(scripts) >= 11, f"expected >=11 scripts, got {len(scripts)}"

    # RBAC: accountant cannot create
    r_acc = requests.post(f"{BASE_URL}/scripts",
                         json={"name": "TEST_x", "script_text": "hi"},
                         headers=_h(accountant_token), timeout=TIMEOUT)
    assert r_acc.status_code == 403

    # Manager creates + updates + deletes
    r_c = requests.post(f"{BASE_URL}/scripts",
                       json={"name": "TEST_manager script", "script_text": "Hello caller"},
                       headers=_h(manager_token), timeout=TIMEOUT)
    assert r_c.status_code == 201
    sid = r_c.json()["id"]

    r_u = requests.put(f"{BASE_URL}/scripts/{sid}", json={"status": "inactive"},
                       headers=_h(manager_token), timeout=TIMEOUT)
    assert r_u.status_code == 200 and r_u.json()["status"] == "inactive"

    r_d = requests.delete(f"{BASE_URL}/scripts/{sid}", headers=_h(manager_token), timeout=TIMEOUT)
    assert r_d.status_code == 200


# ---------------- Rules ----------------

def test_rules_seed_and_reorder_and_rbac(admin_token, manager_token):
    r = requests.get(f"{BASE_URL}/rules", headers=_h(admin_token), timeout=TIMEOUT)
    assert r.status_code == 200
    rules = r.json()
    assert len(rules) >= 10, f"expected >=10 rules, got {len(rules)}"
    orders = [r["priority_order"] for r in rules]
    assert orders == sorted(orders)

    # RBAC: manager cannot create rule
    r_m = requests.post(f"{BASE_URL}/rules",
                       json={"name": "TEST_m", "trigger_type": "keyword",
                             "trigger_value": "test", "action": "take_message"},
                       headers=_h(manager_token), timeout=TIMEOUT)
    assert r_m.status_code == 403

    # Reorder: reverse and check
    original_ids = [r["id"] for r in rules]
    reversed_ids = list(reversed(original_ids))
    rr = requests.post(f"{BASE_URL}/rules/reorder",
                      json={"ordered_ids": reversed_ids},
                      headers=_h(admin_token), timeout=TIMEOUT)
    assert rr.status_code == 200
    new_order = [r["id"] for r in rr.json()]
    assert new_order == reversed_ids

    # Persist: refetch and verify
    rr2 = requests.get(f"{BASE_URL}/rules", headers=_h(admin_token), timeout=TIMEOUT)
    assert [r["id"] for r in rr2.json()] == reversed_ids

    # Restore original order
    requests.post(f"{BASE_URL}/rules/reorder",
                 json={"ordered_ids": original_ids},
                 headers=_h(admin_token), timeout=TIMEOUT)


# ---------------- Audit logs (via mongo) ----------------

def test_audit_logs_written(admin_token, created_article_id):
    # We just performed many mutations; verify at least one audit row per action type exists
    # via a mongo-side query. Do this by importing the DB inside a small helper.
    import asyncio
    from database import db as _db

    async def counts():
        actions = ["kb_article_created", "kb_article_updated", "kb_article_approved",
                   "kb_article_submitted", "kb_article_rejected", "kb_attachment_uploaded",
                   "rules_reordered"]
        out = {}
        for a in actions:
            out[a] = await _db.audit_logs.count_documents({"action": a})
        return out
    result = asyncio.get_event_loop().run_until_complete(counts()) if False else asyncio.run(counts())
    for k, v in result.items():
        assert v >= 1, f"expected audit entry for {k}, got {v}"


# ---------------- Retrieval via 1 LLM call ----------------

def test_ai_pricing_uses_kb_and_rules(admin_token):
    """MAX ONE LLM call — pricing scenario. Verify kb_sources + rules_applied wiring."""
    payload = {
        "scenario": "Caller asks how much it costs to get an individual tax return done",
        "caller_name": "TEST Pricer",
        "caller_phone": "0400 111 222",
    }
    r = requests.post(f"{BASE_URL}/simulate/call", json=payload,
                     headers=_h(admin_token), timeout=LLM_TIMEOUT)
    assert r.status_code == 200, r.text
    data = r.json()
    call = data["call"]
    transcript_text = " ".join(t["text"] for t in call["transcript"]).lower()

    # transcript should contain a pricing figure from the Pricing Guide (from $180 std individual)
    assert "180" in transcript_text or "$180" in transcript_text or "from $180" in transcript_text, \
        f"expected 180 in transcript, got: {transcript_text[:400]}"

    # kb_sources populated and pricing guide used
    assert len(call["kb_sources"]) >= 1
    used_titles = [s["title"] for s in call["kb_sources"] if s.get("used")]
    assert any("pricing" in t.lower() for t in used_titles), \
        f"expected Pricing Guide in used sources, got: {used_titles}"

    # No draft/pending article leaked into sources
    all_titles = [s["title"].lower() for s in call["kb_sources"]]
    assert not any("xero migration" in t for t in all_titles), \
        f"draft article leaked into KB sources: {all_titles}"
    assert not any("draft" in t for t in all_titles), \
        f"draft article leaked into KB sources: {all_titles}"

    # rules_applied includes a pricing rule
    rule_names = [r["name"].lower() for r in call["rules_applied"]]
    assert any("pricing" in n for n in rule_names), \
        f"expected pricing rule to fire, got: {rule_names}"
