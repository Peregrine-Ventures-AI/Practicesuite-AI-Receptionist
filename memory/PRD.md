# Practice Suite AI Receptionist — PRD & Memory

## Original Problem Statement
Production-grade AI Receptionist module for accounting practices (web SaaS, FARM stack: FastAPI + React + MongoDB), built over 7 phases. AI receptionist for "KV Tax & Accounting" handles simulated phone calls, producing structured output (transcript, summary, category, outcome, sentiment, priority, entities, suggested actions).

## User Choices (Phase 0)
- LLM: OpenAI gpt-5.2 via Emergent LLM key (model name in .env config: LLM_PROVIDER/LLM_MODEL)
- Frontend: placeholder only until Phase 2
- Practice config (static for now, later from DB): KV Tax & Accounting, Sydney NSW; Mon–Fri 8:30am–5:30pm AEST; services: individual & business tax returns, BAS lodgement, bookkeeping, payroll, SMSF compliance, ASIC company compliance, ATO debt assistance, new client onboarding; staff: Karthik (Accountant/Advisor), Priya (Bookkeeper), Sarah (Client Services Officer), Practice Admin; AU terminology (ATO, BAS, ABN, SMSF, lodgement, ASIC).

## Architecture
- `/app/backend/models.py` — Pydantic schemas: CallAnalysis (strict LLM output), CallRecord (persisted, UUID id), enums (CallCategory 16 values, CallOutcome, Sentiment, Priority, ActionType)
- `/app/backend/practice_config.py` — PracticeConfig model + DEFAULT_PRACTICE (to be DB-fed per-tenant later)
- `/app/backend/call_pipeline.py` — CallSimulationPipeline service class (voice-provider-agnostic layer): builds prompts w/ guardrails, calls LLM via emergentintegrations LlmChat, extracts/validates JSON, retries once on malformed output
- `/app/backend/server.py` — FastAPI, OpenAPI at /api/openapi.json, docs at /api/docs. Routes: POST /api/simulate/call, GET /api/calls, GET /api/calls/{id}
- Mongo collection: `calls` (UUID ids, created_at ISO string)
- Env (backend/.env): EMERGENT_LLM_KEY, LLM_PROVIDER=openai, LLM_MODEL=gpt-5.2

## Implemented (2026-02)

### Phase 0 ✅
- LLM call simulation pipeline with strict Pydantic validation + 1 retry on malformed output
- Guardrails: no personalised tax/legal advice, no guessing; complex tax question → message taken + callback from Karthik, outcome forced to escalated/message_taken
- Persistence + list/fetch endpoints, 404 handling, 422 validation
- Tested: 9/9 backend tests pass (test_reports/iteration_1.json)

### Phase 1 ✅ (Foundation: Auth, RBAC, Multi-Tenancy, Seed, App Shell, Contacts)
- Multi-tenant model: `practices` collection; practice_id on users/contacts/calls/audit_logs
- Auth: JWT Bearer (24h TTL, localStorage `ps_token`), bcrypt, brute-force lockout (5 fails/15min per email). Playbook-based. Docs: /app/memory/auth_testing.md
- RBAC enforced at API level (auth.py require_roles/practice_scope): staff 403 on practice settings, accountant 403 on user creation, simulate restricted to admin/manager roles + rate limit 10/min/user (in-memory)
- Calls visibility: admins/managers see all practice calls; accountant/staff only assigned_to==self
- Seed (idempotent, on startup, backend/seed.py): KV Tax practice, 5 users (Demo1234!), 26 contacts (aligned with Phase 0 callers, 2 spouse pairs, fake-format ABNs), Phase 0 calls backfilled with practice_id/contact_id/assigned_to
- Contact matching service (contact_matching.py): phone (AU normalization +61→0) > email > name; GET /api/contacts/match
- Audit logging foundation (audit.py): login_success/failed, logout, user_created, practice_updated, contact CRUD, call_simulated
- Frontend: dark Linear/Karbon shell (Outfit/Manrope/IBM Plex Mono, obsidian palette per /app/design_guidelines.json), 14-item sidebar with role-based visibility (Integrations/Settings/Audit Logs admin-only), topbar (search placeholder + user menu + role badge + logout), login page with demo account prefill, Contacts module (dense table, search/filters/pagination, create/edit dialog, detail page with profile panel + Recent Calls/Appointments/Tasks/Notes tabs), coming-soon placeholders
- Tested: 31/31 backend + full frontend E2E pass (test_reports/iteration_2.json)

## Backlog / Next Phases
- P0 (Phase 2): "Simulate Incoming Call" UI, call log page, call detail view w/ transcript; feed PracticeConfig for the LLM prompt from db.practices.settings instead of static DEFAULT_PRACTICE
- P1: Tasks module (suggested_actions → tasks), Appointments/Calendar
- P1 hardening (from code review): Redis-backed rate limiter before multi-worker, IP-based lockout in addition to email, explicit practice_id param for super_admin contact creation, tighten CORS origins
- P2: Knowledge Base, Scripts & Rules, Outbound, WhatsApp, Reports (Phase 6 — note: user parked the "weekly missed-revenue report" idea for Phase 6 discussion), Integrations, Settings UI, Audit Log viewer
- P2: real voice-provider integration through CallSimulationPipeline

## Notes for future agents
- Do NOT hardcode model names — read LLM_PROVIDER/LLM_MODEL from env
- All API routes prefixed /api; UUIDs only in API responses (never ObjectId)
- LLM simulations take ~30-70s each; use generous curl timeouts
- Auth: JWT Bearer only (no cookies). See /app/memory/auth_testing.md
- Regression tests: `pytest backend/tests/test_phase1_backend.py -v` (Phase 0 suite test_ai_receptionist_backend.py now 401s — expected, endpoints need auth)
- Legacy pre-Phase-1 records in `calls` may lack assigned_to/contact_id — seed backfills on startup
