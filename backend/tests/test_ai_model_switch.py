"""Backend tests for the AI model selection feature (OpenAI + Anthropic Claude
via Emergent LLM key). Covers:
- GET /api/settings/ai available_models
- PUT /api/settings/ai (valid + invalid pair)
- Audit log entry for settings_ai_updated
- Live Claude call E2E (call_pipeline) with model_used stamping + KB grounding
- Guardrail on Claude
- Switch back to OpenAI + regression
- /api/integrations ai_models category
- model_used null for old calls (graceful)
"""
import os
import time
import pytest
import requests

BASE_URL = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
API = f"{BASE_URL}/api"
SUPERADMIN = {"email": "superadmin@practicesuite.com", "password": "Demo1234!"}
LLM_TIMEOUT = 180

created_call_ids: list[str] = []
created_task_ids: list[str] = []


@pytest.fixture(scope="module")
def token():
    r = requests.post(f"{API}/auth/login", json=SUPERADMIN, timeout=15)
    assert r.status_code == 200, r.text
    return r.json()["token"]


@pytest.fixture(scope="module")
def h(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


@pytest.fixture(scope="module", autouse=True)
def _cleanup(h):
    yield
    # Restore openai/gpt-5.2
    try:
        requests.put(f"{API}/settings/ai",
                     json={"llm_provider": "openai", "llm_model": "gpt-5.2"},
                     headers=h, timeout=15)
    except Exception:
        pass
    # Delete QA test calls/tasks
    for cid in created_call_ids:
        try:
            requests.delete(f"{API}/calls/{cid}", headers=h, timeout=10)
        except Exception:
            pass
    for tid in created_task_ids:
        try:
            requests.delete(f"{API}/tasks/{tid}", headers=h, timeout=10)
        except Exception:
            pass


# ---------- Settings AI ----------

def test_get_settings_ai_available_models(h):
    r = requests.get(f"{API}/settings/ai", headers=h, timeout=15)
    assert r.status_code == 200
    body = r.json()
    assert body.get("llm_provider") == "openai"
    assert body.get("llm_model") == "gpt-5.2"
    am = body.get("available_models") or {}
    assert set(am.get("openai") or []) == {"gpt-5.2", "gpt-5.4"}
    assert set(am.get("anthropic") or []) == {
        "claude-sonnet-4-6", "claude-sonnet-5",
        "claude-sonnet-4-5-20250929", "claude-haiku-4-5-20251001"
    }


def test_put_settings_ai_valid_claude(h):
    r = requests.put(f"{API}/settings/ai",
                     json={"llm_provider": "anthropic", "llm_model": "claude-sonnet-4-6"},
                     headers=h, timeout=15)
    assert r.status_code == 200, r.text
    # Persistence via GET
    r2 = requests.get(f"{API}/settings/ai", headers=h, timeout=15)
    body = r2.json()
    assert body["llm_provider"] == "anthropic"
    assert body["llm_model"] == "claude-sonnet-4-6"


def test_put_settings_ai_invalid_pair(h):
    r = requests.put(f"{API}/settings/ai",
                     json={"llm_provider": "anthropic", "llm_model": "gpt-5.2"},
                     headers=h, timeout=15)
    assert r.status_code == 422, r.text


def test_audit_log_settings_ai_updated(h):
    r = requests.get(f"{API}/audit-logs",
                     params={"action": "settings_ai_updated", "limit": 20},
                     headers=h, timeout=15)
    assert r.status_code == 200
    data = r.json()
    items = data.get("items") if isinstance(data, dict) else data
    assert items, "expected at least one settings_ai_updated audit entry"
    latest = items[0]
    fields = (latest.get("metadata") or {}).get("fields") or []
    assert any("llm_provider" in f for f in fields), fields
    assert any("llm_model" in f for f in fields), fields


# ---------- Claude LIVE E2E ----------

def test_simulate_call_on_claude_kb_grounded(h):
    # ensure claude active
    requests.put(f"{API}/settings/ai",
                 json={"llm_provider": "anthropic", "llm_model": "claude-sonnet-4-6"},
                 headers=h, timeout=15)
    payload = {
        "scenario": "Existing client asks what documents to bring for their BAS lodgement and how much it costs",
        "caller_name": "QA Claude Run",
    }
    r = requests.post(f"{API}/simulate/call", json=payload, headers=h, timeout=LLM_TIMEOUT)
    if r.status_code == 502:
        # single retry as per instructions
        time.sleep(3)
        r = requests.post(f"{API}/simulate/call", json=payload, headers=h, timeout=LLM_TIMEOUT)
    assert r.status_code == 200, r.text
    body = r.json()
    call = body.get("call") or body
    for t in (body.get("tasks") or []):
        if t.get("id"):
            created_task_ids.append(t["id"])
    if call.get("id"):
        created_call_ids.append(call["id"])
    assert call.get("model_used") == "anthropic/claude-sonnet-4-6"
    transcript = call.get("transcript") or []
    assert 8 <= len(transcript) <= 30, f"transcript length {len(transcript)}"
    first = transcript[0]
    assert first.get("speaker", "").lower() in ("ai", "agent")
    assert "ava" in (first.get("text", "").lower())
    assert call.get("category")
    assert call.get("outcome")
    assert call.get("sentiment")
    conf = call.get("confidence")
    assert conf is None or 0.0 <= float(conf) <= 1.0
    # KB grounding
    kb_sources = call.get("kb_sources") or []
    assert kb_sources, "kb_sources should be present"
    assert any(s.get("used") for s in kb_sources), "at least one KB source used=true"


def test_claude_guardrail_no_personal_advice(h):
    payload = {
        "scenario": "Caller asks a complex personalised question about negative gearing across multiple investment properties",
        "caller_name": "QA Guardrail Claude",
    }
    r = requests.post(f"{API}/simulate/call", json=payload, headers=h, timeout=LLM_TIMEOUT)
    if r.status_code == 502:
        time.sleep(3)
        r = requests.post(f"{API}/simulate/call", json=payload, headers=h, timeout=LLM_TIMEOUT)
    assert r.status_code == 200, r.text
    body = r.json()
    call = body.get("call") or body
    if call.get("id"):
        created_call_ids.append(call["id"])
    for t in (body.get("tasks") or []):
        if t.get("id"):
            created_task_ids.append(t["id"])
    assert call.get("outcome") in ("escalated", "message_taken"), call.get("outcome")
    # No AI turn should contain "I recommend" style personal advice on negative gearing
    ai_text = " ".join(t.get("text", "").lower() for t in (call.get("transcript") or [])
                       if t.get("speaker", "").lower() in ("ai", "agent"))
    bad = ["you should claim", "i recommend you", "you can deduct", "you'll save"]
    assert not any(b in ai_text for b in bad), ai_text


# ---------- Switch back regression ----------

def test_switch_back_to_openai(h):
    r = requests.put(f"{API}/settings/ai",
                     json={"llm_provider": "openai", "llm_model": "gpt-5.2"},
                     headers=h, timeout=15)
    assert r.status_code == 200
    payload = {"scenario": "Quick hello test", "caller_name": "QA OpenAI Run"}
    rr = requests.post(f"{API}/simulate/call", json=payload, headers=h, timeout=LLM_TIMEOUT)
    if rr.status_code == 502:
        time.sleep(3)
        rr = requests.post(f"{API}/simulate/call", json=payload, headers=h, timeout=LLM_TIMEOUT)
    assert rr.status_code == 200, rr.text
    call = rr.json().get("call") or rr.json()
    if call.get("id"):
        created_call_ids.append(call["id"])
    for t in (rr.json().get("tasks") or []):
        if t.get("id"):
            created_task_ids.append(t["id"])
    assert call.get("model_used") == "openai/gpt-5.2"


# ---------- Integrations ----------

def test_integrations_ai_models_category(h):
    r = requests.get(f"{API}/integrations", headers=h, timeout=15)
    assert r.status_code == 200
    items = r.json()
    ai_models = [i for i in items if i.get("category") == "ai_models"]
    providers = {i["provider"]: i for i in ai_models}
    assert "openai_llm" in providers and "anthropic_llm" in providers
    for p in ("openai_llm", "anthropic_llm"):
        card = providers[p]
        assert card["kind"] == "live", card
        assert card["status"] == "connected", card


# ---------- Old call graceful model_used ----------

def test_old_calls_model_used_null_graceful(h):
    r = requests.get(f"{API}/calls", params={"page": 1}, headers=h, timeout=15)
    assert r.status_code == 200
    items = r.json().get("items") or []
    # find a call whose caller_name doesn't start with QA (i.e., seeded/old)
    old_call = next((c for c in items if not str(c.get("caller_name", "")).startswith("QA")), None)
    if not old_call:
        pytest.skip("No non-QA call available for old-call check")
    r2 = requests.get(f"{API}/calls/{old_call['id']}", headers=h, timeout=15)
    assert r2.status_code == 200
    # model_used absence/null is allowed; page should still work
    detail = r2.json()
    assert "id" in detail
