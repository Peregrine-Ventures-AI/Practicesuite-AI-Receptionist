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

## Implemented (2026-02, Phase 0) ✅
- LLM call simulation pipeline with strict Pydantic validation + 1 retry on malformed output
- Guardrails: no personalised tax/legal advice, no guessing; complex tax question → message taken + callback from Karthik, outcome forced to escalated/message_taken
- Persistence + list/fetch endpoints, 404 handling, 422 validation
- Tested: 9/9 backend tests pass (test_reports/iteration_1.json); regression suite at /app/backend/tests/test_ai_receptionist_backend.py
- No auth yet (noted in /app/memory/test_credentials.md)

## Backlog / Next Phases
- P0 (Phase 1, expected): auth/tenancy, practice settings in DB (feed PracticeConfig from settings), call CRUD hardening, rate limiting on /api/simulate/call (currently open — spends LLM budget)
- P0 (Phase 2): "Simulate Incoming Call" UI, call log dashboard, call detail view w/ transcript
- P1: suggested_actions → task/inbox workflows, appointment booking integration
- P2: real voice-provider integration through the same CallSimulationPipeline analysis path

## Notes for future agents
- Do NOT hardcode model names — read LLM_PROVIDER/LLM_MODEL from env
- All API routes prefixed /api; UUIDs only in API responses (never ObjectId)
- LLM simulations take ~30-70s each; use generous curl timeouts
- Regression tests: `pytest backend/tests/ -v` (deselect TestLLMSimulations to skip LLM spend)
