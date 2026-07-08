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

### Phase 2 ✅ (Calls Core: Simulate UI, Inbox, Call Detail, Task Engine, Dashboard, Notifications)
- PracticeConfig for LLM prompt now loaded from db.practices (+staff from db.users), static fallback kept (routes_calls.load_practice_config)
- Simulate Incoming Call modal: seeded-contact/unknown-caller modes, 10 presets + free text, random (random preset + 50/50 seeded-or-unknown), live "call in progress" animation, result view with badges + view-call link. Returns {call, tasks}
- Task engine (task_engine.py): suggested_actions → tasks, routing map in practice.settings.task_routing (escalations/tax→accountant with contact-assigned-accountant override; invoice→practice_admin; general→reception_manager), due dates by priority (urgent 0d/high 1d/normal 3d/low 7d)
- Notifications (channel-agnostic records, 30s polling bell): task_assigned, urgent_call (→admin+manager), call_escalated (→assignee); mark read/read-all
- Calls inbox: filters (category/outcome/priority/sentiment/direction/date range/requires_action) + search + pagination; enriched rows (contact match badge, assignee name, open task count). GET /api/calls now envelope response {items,total,page,pages}
- Call detail: mock recording player (MOCKED — labelled "Recording (simulated)"), chat transcript, badges + confidence, entities panel, editable summary, internal notes, mark reviewed, reassign, tags, export transcript .txt (client-side), link-to-client for unmatched callers, tasks section w/ quick status + create, audit history tab (call + its tasks)
- Tasks module: 8-status model, table (inline status select, filters) + kanban drag-drop (@hello-pangea/dnd) persisting via PATCH; accountant/staff limited to status+notes on own tasks
- Dashboard: today/week metric cards (missed/outbound/WhatsApp show 0 gracefully until providers), open-tasks strip, activity feed, action items panel (quick complete/reassign)
- New call fields: answered, source_provider, tags, internal_notes, reviewed
- Tested: 19/19 backend + full frontend E2E pass (test_reports/iteration_3.json)

### Phase 3 ✅ (Appointments & Calendar — completed 2026-02)
- Availability engine (availability.py): 15-min slot grid; respects per-staff weekly hours, date blocks (whole/part-day), practice public holidays, type duration + before/after buffers, existing scheduled/confirmed appointments; practice tz Australia/Sydney, all storage UTC ISO
- Appointment types CRUD (admin roles; delete deactivates when in use) — 7 seeded types w/ colors
- Staff availability model + seeds (varied: Kavitha Wed half-day, Sarah 8:30-4:30, Karthik Fri morning only, Priya part-time Tue-Thu); editor UI deferred to Settings phase (read-only grid shipped); seeded Karthik block + 2 NSW public holidays
- Appointments CRUD + lifecycle: book (409 conflict check), confirm, complete, no_show, cancel, reschedule → creates NEW appt linked via rescheduled_from (old → status rescheduled). RBAC: accountant/staff see own only
- AI booking (ai_booking.py): real slots injected into LLM prompt (max 5 offered, slot_N ids); LLM returns booked_slot_id; unknown id → fallback to first offered slot + warning log; unknown callers auto-create lead contact; appointment linked both ways (call.appointment_id / appt.source_call_id). Verified: transcript time matches calendar exactly
- Calendar providers abstraction (calendar_providers.py): InternalCalendarProvider (real, DB) + Google/Outlook MOCKED stubs; GET/POST /api/calendar/connections endpoints; "My calendar connections" cards in settings (MOCKED — "coming soon")
- Frontend: AppointmentsPage (/appointments + /calendar) — Week view default (7-day grid 7am-7pm, colored chips, robot icon for AI-booked, holiday tint) + Month + List views, staff/type/status filters, prev/today/next nav, ?appointment=<id> deep link auto-opens detail
- BookAppointmentDialog (shadcn Calendar date picker + live SlotPicker grid, repeated-cancellation warning 2+), AppointmentDetailDialog (lifecycle buttons, reschedule panel, source-call link, rescheduled-from info), AppointmentSettingsPage (types CRUD, availability grid, blocks, holidays, connection cards)
- Contact detail: Appointments tab + red cancellation badge (2+); contact GET returns cancellation_count
- Call detail: "appointment booked — view" chip; Simulate dialog: "Appointment booked in calendar" box + View-in-calendar link; Dashboard: Appointments + Cancellations cards (real metrics)
- Tested: 18/18 backend + full frontend E2E pass, zero issues (test_reports/iteration_4.json)

### Phase 4 ✅ (Knowledge Base & Scripts/Rules wired into the AI — completed 2026-02)
- KB module (routes_kb.py): categories (7 seeded), articles with markdown body + live preview (react-markdown), tags, effective_date, internal_notes (never sent to AI), ai_readable flag
- Approval workflow: draft → pending_approval → approved → archived; ANY edit to approved/pending resets to draft + clears approved_by; reception_manager creates/edits/submits, practice_admin+ approves/rejects/archives; all transitions audit-logged
- Version history: every PUT snapshots to kb_article_versions; list + view (rendered markdown) + one-click restore (creates new draft version)
- Attachments: pdf/docx/txt/csv ≤10MB to /app/backend/uploads/kb; text auto-extracted (pypdf/python-docx/plain) into extracted_text → AI-readable; download/delete endpoints; graceful attachment-only fallback with note
- KnowledgeRetriever (knowledge_retriever.py): keyword/tag scoring (tags x4, title x3, body+attachments x1) over approved+ai_readable+effective articles only; top-5 injected as [KBn] blocks with strict "answer ONLY from this, never guess" instructions; LLM reports kb_sources_used; swappable for embeddings later
- Scripts (11 seeded): CRUD + active toggle (manager roles); greeting always injected + top-2 context-matched
- Rules (10 seeded, routes_scripts.py + rule_engine.py): structured trigger (call_category/keyword/caller_type/after_hours) + action (8 types) + action_params; up/down reorder (priority_order); admin-only writes; injected as IF/THEN directives pre-call, matched post-call, and ENFORCED (forced priority via max-rank, guaranteed escalation task w/ dedup, assignment) regardless of LLM output
- Calls now store kb_sources [{id,title,used}] + rules_applied [{id,name,action}]; call detail "AI answer sources" panel (used/retrieved chips, links, amber rule chips); 2 new simulate presets (pricing / not-in-KB)
- Verified live: pricing sim quoted exact KB prices ($180/$280) citing Pricing Guide used=true + pricing rule; crypto-SMSF sim refused to guess (message_taken); complaint sim forced high priority + practice_admin task via enforcement; drafts never leak into kb_sources
- Tested: 12/12 backend + full frontend E2E pass, zero issues (test_reports/iteration_5.json)

### Phase 5 ✅ (Outbound Campaigns, WhatsApp module, Escalation formalisation — completed 2026-02)
- Outbound campaigns (routes_outbound.py + campaign_engine.py): CRUD, 10 campaign types, script from Scripts module or custom text, voice_provider (simulated real / elevenlabs+retell MOCKED → 409 on run), schedule_at (manual trigger this phase), max_attempts + retry_interval_minutes, fallback_channel (MOCKED, recorded only), follow_up_assignee
- Batch engine: 5 targets/run; ≤3 live LLM calls per batch (direction=outbound via CallSimulationPipeline + OUTBOUND_CONTEXT), rest templated variations (7 outcome templates); ~30% no-connect roll (no_answer/voicemail, never consumes LLM budget) → retry_pending w/ next_retry_at while attempts remain; per-target incremental DB persistence so UI polls live progress; calls stored with campaign_id + generation_mode
- Follow-up automation: disputed_invoice/callback_requested/escalated/follow_up_required outcomes auto-create tasks (escalation_type + priority mapped, assigned to follow_up_assignee or auto-routed) + notification
- CSV upload (POST /api/campaigns/parse-csv): maps rows by normalized phone to existing contacts, creates placeholder lead contacts for unknowns, skips invalid rows
- WhatsApp module (routes_whatsapp.py + whatsapp_ai.py) — ALL SIMULATED, clearly labelled: conversations w/ embedded messages, statuses (open/pending_ai/pending_staff/resolved), on-demand KB-grounded AI suggest (staff must review+send, same guardrails as calls), simulate-inbound (LLM-generated client msg), escalate-to-task (admin_follow_up + notification + linked_task_ids), templates CRUD w/ approval (admin-only status change), settings.whatsapp.require_template_approval toggle enforced on send (409 for unapproved), opt-out: contact.whatsapp_opt_in=false blocks outbound w/ 409 (seeded: Mark Nguyen)
- Escalation formalisation: task_engine.ESCALATION_BY_ACTION auto-sets escalation_type + preferred_contact_method (from contact) on all call-created tasks; GET /api/tasks?escalation_type= filter; taxonomy: accountant_escalation, urgent_callback, general_callback, billing_follow_up, missing_documents, admin_follow_up
- Dashboard: whatsapp_messages metric now live (aggregation over wa_conversations.messages timestamps); outbound_calls already counted
- Frontend: OutboundPage (cards w/ progress bars + outcome breakdown), CampaignDetailPage (prominent progress card, live 2s polling during batch run, running banner, batch-result panel w/ LLM/templated chips, targets table, pause/cancel/delete/edit), CampaignFormDialog (script picker, contact multi-select + CSV upload, retry settings), WhatsAppPage (two-pane inbox, bubbles, composer w/ template picker + Suggest reply + opt-out banner), WhatsAppDialogs (templates manager + approval toggle, simulate-inbound), TasksPage escalation filter + column, TaskFormDialog escalation select
- Model relaxation: CallAnalysis.transcript min_length=8 removed (outbound voicemail=1 turn / no_answer=0 legit); LLM prompt still asks 8-20 for inbound
- Seeds (seed_phase5.py, idempotent): "July invoice reminders" completed campaign (5 targets, mixed outcomes incl. disputed_invoice task) + "August appointment reminders" draft, 5 WA templates (4 approved, 1 draft), 5 WA conversations (incl. opted-out Mark Nguyen + unknown number), whatsapp settings
- Tested: 14/14 backend + full frontend E2E pass, zero product bugs (test_reports/iteration_6.json; regression suite backend/tests/test_phase5_backend.py)

## Backlog / Next Phases
- P0 (done): Phase 2 calls core ✅; Phase 3 appointments & calendar ✅; Phase 4 KB & scripts/rules ✅; Phase 5 outbound + WhatsApp + escalations ✅
- P0 next (Phase 6): Reports & Analytics, Settings UI (incl. task routing editor, per-staff availability editor), Audit Log viewer, finalize Dashboard — include kb_gap tracking on calls for unanswered questions (user-requested), revisit "weekly missed-revenue report" idea (user parked for Phase 6)
- P1: per-staff availability EDITOR UI (Settings phase), notification placeholders incl. SMS/email appointment reminders (PARKED for Phase 6 settings — real Twilio/Resend out of approved scope), embeddings-based KB retrieval upgrade path
- P1 hardening (from code review): Redis-backed rate limiter before multi-worker, IP-based lockout in addition to email, explicit practice_id param for super_admin contact creation, tighten CORS origins; _enrich → aggregation pipeline at scale
- P2: Knowledge Base ✅, Scripts & Rules ✅, Outbound ✅, WhatsApp ✅ — remaining: Reports, Integrations, Settings UI, Audit Log viewer (Phase 6/7)
- P2: real voice-provider integration through CallSimulationPipeline

## Notes for future agents
- Do NOT hardcode model names — read LLM_PROVIDER/LLM_MODEL from env
- All API routes prefixed /api; UUIDs only in API responses (never ObjectId)
- LLM simulations take ~30-70s each; use generous curl timeouts
- Auth: JWT Bearer only (no cookies). See /app/memory/auth_testing.md
- Regression tests: `pytest backend/tests/test_phase1_backend.py -v` (Phase 0 suite test_ai_receptionist_backend.py now 401s — expected, endpoints need auth)
- Legacy pre-Phase-1 records in `calls` may lack assigned_to/contact_id — seed backfills on startup
 pre-Phase-1 records in `calls` may lack assigned_to/contact_id — seed backfills on startup
