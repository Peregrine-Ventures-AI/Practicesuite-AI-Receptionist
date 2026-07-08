import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useParams, Link } from "react-router-dom";
import {
  ArrowLeft, Play, Pause, DownloadSimple, CheckCircle, Plus, LinkSimple, Robot, User, CalendarCheck,
} from "@phosphor-icons/react";
import { toast } from "sonner";
import api, { formatApiError } from "../lib/api";
import { useAuth } from "../context/AuthContext";
import { TaskFormDialog } from "../components/TaskFormDialog";
import {
  CategoryBadge, OutcomeBadge, SentimentBadge, PriorityBadge, StatusBadge, Chip, fmtDateTime, fmtDuration,
} from "../components/CallBadges";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../components/ui/tabs";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "../components/ui/select";

const selectCls = "h-8 w-full border-zinc-800 bg-zinc-900 text-xs text-zinc-200 focus:ring-0 focus:border-zinc-400";
const tabTrigger =
  "rounded-none border-b-2 border-transparent bg-transparent px-1 pb-2 text-sm text-zinc-500 shadow-none transition-colors duration-150 hover:text-zinc-300 data-[state=active]:border-white data-[state=active]:bg-transparent data-[state=active]:text-white data-[state=active]:shadow-none";

function MockPlayer({ duration }) {
  const [playing, setPlaying] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const timer = useRef(null);

  useEffect(() => {
    if (playing) {
      timer.current = setInterval(() => {
        setElapsed((e) => {
          if (e + 1 >= duration) { setPlaying(false); return duration; }
          return e + 1;
        });
      }, 1000);
    }
    return () => clearInterval(timer.current);
  }, [playing, duration]);

  const pct = duration ? Math.min(100, (elapsed / duration) * 100) : 0;
  return (
    <div className="rounded-md border border-white/10 bg-[#141416] p-4" data-testid="mock-recording-player">
      <div className="flex items-center justify-between">
        <p className="font-mono-data text-[10px] uppercase tracking-[0.15em] text-zinc-500">Recording (simulated)</p>
        <Chip tone="dim">mock — no audio</Chip>
      </div>
      <div className="mt-3 flex items-center gap-3">
        <button
          data-testid="mock-player-toggle"
          onClick={() => { if (elapsed >= duration) setElapsed(0); setPlaying((p) => !p); }}
          className="flex h-9 w-9 items-center justify-center rounded-full bg-zinc-50 text-zinc-950 transition-colors duration-150 hover:bg-white"
        >
          {playing ? <Pause size={15} weight="fill" /> : <Play size={15} weight="fill" />}
        </button>
        <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-white/10">
          <div className="h-full rounded-full bg-emerald-400 transition-[width] duration-1000 ease-linear" style={{ width: `${pct}%` }} />
        </div>
        <span className="font-mono-data text-xs text-zinc-500">{fmtDuration(elapsed)} / {fmtDuration(duration)}</span>
      </div>
    </div>
  );
}

function Panel({ title, children, testId }) {
  return (
    <div className="rounded-md border border-white/10 bg-[#141416] p-4" data-testid={testId}>
      <p className="font-mono-data text-[10px] uppercase tracking-[0.2em] text-zinc-600">{title}</p>
      <div className="mt-3">{children}</div>
    </div>
  );
}

export default function CallDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();

  const [call, setCall] = useState(null);
  const [contact, setContact] = useState(null);
  const [tasks, setTasks] = useState([]);
  const [users, setUsers] = useState([]);
  const [contacts, setContacts] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);
  const [notFound, setNotFound] = useState(false);
  const [editingSummary, setEditingSummary] = useState(false);
  const [summaryDraft, setSummaryDraft] = useState("");
  const [notesDraft, setNotesDraft] = useState("");
  const [tagInput, setTagInput] = useState("");
  const [taskFormOpen, setTaskFormOpen] = useState(false);
  const [linkPick, setLinkPick] = useState("none");
  const [aiThreshold, setAiThreshold] = useState(null);

  useEffect(() => {
    api.get("/settings/ai").then((r) => setAiThreshold(r.data.confidence_threshold)).catch(() => {});
  }, []);

  const load = useCallback(async () => {
    try {
      const { data } = await api.get(`/calls/${id}`);
      setCall(data);
      setNotesDraft(data.internal_notes || "");
      setContact(null);
      if (data.contact_id) {
        api.get(`/contacts/${data.contact_id}`).then((r) => setContact(r.data)).catch(() => {});
      }
      api.get("/tasks", { params: { source_call_id: id } }).then((r) => setTasks(r.data.items));
      api.get("/users").then((r) => setUsers(r.data.filter((u) => u.role !== "super_admin")));
      api.get("/contacts", { params: { limit: 100 } }).then((r) => setContacts(r.data.items));
      api.get(`/calls/${id}/audit`).then((r) => setAuditLogs(r.data)).catch(() => {});
    } catch (e) {
      setNotFound(true);
    }
  }, [id]);

  useEffect(() => { load(); }, [load]);

  const patch = async (payload, msg) => {
    try {
      const { data } = await api.patch(`/calls/${id}`, payload);
      setCall(data);
      if (msg) toast.success(msg);
      api.get(`/calls/${id}/audit`).then((r) => setAuditLogs(r.data)).catch(() => {});
      return data;
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Update failed");
    }
  };

  const exportTranscript = () => {
    const header = `Call transcript — ${call.caller_name || "Unknown caller"} (${call.caller_phone || "no phone"})\n${fmtDateTime(call.created_at)} · ${call.category} · ${call.outcome}\n\n`;
    const text = header + call.transcript.map((t) => `${t.speaker}: ${t.text}`).join("\n\n");
    const blob = new Blob([text], { type: "text/plain" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `call-${call.id.slice(0, 8)}-transcript.txt`;
    a.click();
    URL.revokeObjectURL(a.href);
    toast.success("Transcript downloaded");
  };

  const quickStatus = async (task, status) => {
    try {
      await api.patch(`/tasks/${task.id}`, { status });
      api.get("/tasks", { params: { source_call_id: id } }).then((r) => setTasks(r.data.items));
      toast.success("Task updated");
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Update failed");
    }
  };

  if (notFound) return <div className="px-8 py-8 text-sm text-zinc-500">Call not found (or not visible to your role).</div>;
  if (!call) return <div className="px-8 py-8 text-sm text-zinc-500">Loading…</div>;

  const entities = call.extracted_entities || {};

  return (
    <div className="px-8 py-8" data-testid="call-detail-page">
      <button data-testid="call-back-button" onClick={() => navigate("/calls")}
        className="flex items-center gap-1.5 text-xs text-zinc-500 transition-colors duration-150 hover:text-zinc-300">
        <ArrowLeft size={13} /> Back to calls
      </button>

      {/* Header */}
      <div className="mt-4 flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="font-heading text-3xl font-medium tracking-tight" data-testid="call-detail-caller">
            {call.caller_name || "Unknown caller"}
          </h1>
          <p className="mt-1 font-mono-data text-xs text-zinc-500">
            {call.caller_phone || "no phone"} · {fmtDateTime(call.created_at)} · {call.direction} · provider: {call.source_provider}
          </p>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <CategoryBadge value={call.category} />
            <OutcomeBadge value={call.outcome} />
            <SentimentBadge value={call.sentiment} />
            <PriorityBadge value={call.priority} />
            <Chip tone="dim">confidence {(call.confidence_score * 100).toFixed(0)}%</Chip>
            {aiThreshold !== null && call.confidence_score < aiThreshold && (
              <Chip tone="amber" testId="call-low-confidence-flag">low confidence — review</Chip>
            )}
            {call.reviewed && <Chip tone="emerald" testId="call-reviewed-badge">reviewed</Chip>}
            {call.tags?.map((t) => <Chip key={t} tone="zinc">#{t}</Chip>)}
            {call.appointment_id && (
              <Link
                to={`/appointments?appointment=${call.appointment_id}`}
                data-testid="call-appointment-link"
                className="inline-flex items-center gap-1 rounded-sm border border-emerald-400/30 bg-emerald-400/5 px-2 py-0.5 font-mono-data text-[10px] uppercase tracking-[0.1em] text-emerald-400 transition-colors duration-150 hover:bg-emerald-400/10"
              >
                <CalendarCheck size={11} /> appointment booked — view
              </Link>
            )}
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            data-testid="call-mark-reviewed-button"
            onClick={() => patch({ reviewed: !call.reviewed }, call.reviewed ? "Marked unreviewed" : "Marked reviewed")}
            className={`flex h-9 items-center gap-2 rounded-md border px-3 text-sm transition-colors duration-150 ${
              call.reviewed ? "border-emerald-400/40 text-emerald-400 hover:bg-emerald-400/10" : "border-white/10 text-zinc-300 hover:bg-white/5"
            }`}
          >
            <CheckCircle size={15} /> {call.reviewed ? "Reviewed" : "Mark reviewed"}
          </button>
          <button data-testid="call-export-transcript-button" onClick={exportTranscript}
            className="flex h-9 items-center gap-2 rounded-md border border-white/10 px-3 text-sm text-zinc-300 transition-colors duration-150 hover:bg-white/5">
            <DownloadSimple size={15} /> Export transcript
          </button>
          <div className="w-44">
            <Select value={call.assigned_to || "none"} onValueChange={(v) => patch({ assigned_to: v === "none" ? null : v }, "Call reassigned")}>
              <SelectTrigger data-testid="call-reassign-select" className="h-9 border-zinc-800 bg-zinc-900 text-xs text-zinc-200 focus:ring-0 focus:border-zinc-400">
                <SelectValue placeholder="Assign…" />
              </SelectTrigger>
              <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                <SelectItem value="none">Unassigned</SelectItem>
                {users.map((u) => <SelectItem key={u.id} value={u.id}>{u.name}</SelectItem>)}
              </SelectContent>
            </Select>
          </div>
        </div>
      </div>

      <div className="mt-8 grid gap-6 lg:grid-cols-3">
        {/* Left 2/3: player, transcript, summary */}
        <div className="space-y-5 lg:col-span-2">
          <MockPlayer duration={call.duration_seconds} />

          <Panel title="AI summary" testId="call-summary-panel">
            {editingSummary ? (
              <div>
                <textarea
                  data-testid="call-summary-edit-input"
                  rows={3}
                  className="w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-200 focus:border-zinc-400 focus:outline-none"
                  value={summaryDraft} onChange={(e) => setSummaryDraft(e.target.value)}
                />
                <div className="mt-2 flex justify-end gap-2">
                  <button onClick={() => setEditingSummary(false)} className="h-8 rounded-md border border-white/10 px-3 text-xs text-zinc-300 hover:bg-white/5">Cancel</button>
                  <button data-testid="call-summary-save-button"
                    onClick={async () => { await patch({ summary: summaryDraft }, "Summary updated"); setEditingSummary(false); }}
                    className="h-8 rounded-md bg-zinc-50 px-3 text-xs font-medium text-zinc-950 hover:bg-white">Save</button>
                </div>
              </div>
            ) : (
              <div>
                <p className="text-sm leading-relaxed text-zinc-300" data-testid="call-summary-text">{call.summary}</p>
                <button data-testid="call-summary-edit-button"
                  onClick={() => { setSummaryDraft(call.summary); setEditingSummary(true); }}
                  className="mt-2 text-xs text-zinc-500 transition-colors duration-150 hover:text-zinc-300">Edit summary</button>
              </div>
            )}
            {call.action_summary?.length > 0 && (
              <ul className="mt-4 space-y-1.5 border-t border-white/5 pt-3">
                {call.action_summary.map((a, i) => (
                  <li key={i} className="flex gap-2 text-sm text-zinc-400"><span className="text-emerald-400">→</span>{a}</li>
                ))}
              </ul>
            )}
          </Panel>

          <Panel title={`Transcript · ${call.transcript.length} turns`} testId="call-transcript-panel">
            <div className="max-h-[480px] space-y-3 overflow-y-auto pr-2" data-testid="call-transcript-list">
              {call.transcript.map((t, i) => (
                <div key={i} className={`flex gap-3 ${t.speaker === "Caller" ? "flex-row-reverse" : ""}`}>
                  <div className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full border ${
                    t.speaker === "AI" ? "border-emerald-400/40 bg-emerald-400/10 text-emerald-400" : "border-white/20 bg-white/5 text-zinc-400"
                  }`}>
                    {t.speaker === "AI" ? <Robot size={14} /> : <User size={14} />}
                  </div>
                  <div className={`max-w-[80%] rounded-md border px-3 py-2 ${
                    t.speaker === "AI" ? "border-white/10 bg-[#1C1C1F]" : "border-white/5 bg-white/5"
                  }`}>
                    <p className="font-mono-data text-[9px] uppercase tracking-[0.15em] text-zinc-600">{t.speaker}</p>
                    <p className="mt-1 text-sm leading-relaxed text-zinc-300">{t.text}</p>
                  </div>
                </div>
              ))}
            </div>
          </Panel>
        </div>

        {/* Right 1/3 */}
        <div className="space-y-5">
          {/* Contact card */}
          <Panel title="Matched contact" testId="call-contact-panel">
            {contact ? (
              <div>
                <Link to={`/contacts/${contact.id}`} data-testid="call-contact-link"
                  className="text-sm text-emerald-400 transition-colors duration-150 hover:text-emerald-300">
                  {`${contact.first_name || ""} ${contact.last_name || ""}`.trim() || contact.business_name}
                </Link>
                <p className="mt-1 text-xs text-zinc-500">{contact.contact_type} · {contact.client_status}</p>
                {contact.business_name && <p className="mt-1 text-xs text-zinc-500">{contact.business_name}</p>}
              </div>
            ) : (
              <div data-testid="call-link-client-picker">
                <p className="text-xs text-zinc-500">No contact matched — link this caller to a client:</p>
                <div className="mt-2 flex gap-2">
                  <Select value={linkPick} onValueChange={setLinkPick}>
                    <SelectTrigger data-testid="call-link-contact-select" className={selectCls}><SelectValue placeholder="Pick contact…" /></SelectTrigger>
                    <SelectContent className="max-h-60 border-white/10 bg-[#1C1C1F] text-zinc-200">
                      <SelectItem value="none">Pick contact…</SelectItem>
                      {contacts.map((c) => (
                        <SelectItem key={c.id} value={c.id}>
                          {`${c.first_name || ""} ${c.last_name || ""}`.trim() || c.business_name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  <button
                    data-testid="call-link-contact-button"
                    disabled={linkPick === "none"}
                    onClick={async () => { const d = await patch({ contact_id: linkPick }, "Linked to client"); if (d) load(); }}
                    className="flex h-8 shrink-0 items-center gap-1 rounded-md border border-white/10 px-2.5 text-xs text-zinc-300 transition-colors duration-150 hover:bg-white/5 disabled:opacity-40"
                  >
                    <LinkSimple size={13} /> Link
                  </button>
                </div>
              </div>
            )}
          </Panel>

          {/* Entities */}
          <Panel title="Extracted entities" testId="call-entities-panel">
            <div className="space-y-2 text-xs">
              {[["Names", entities.names], ["Phones", entities.phones], ["Emails", entities.emails],
                ["Dates", entities.dates], ["Documents", entities.documents_requested]].map(([label, arr]) => (
                <div key={label} className="flex gap-2">
                  <span className="w-20 shrink-0 font-mono-data text-[9px] uppercase tracking-[0.1em] text-zinc-600">{label}</span>
                  <span className="text-zinc-400">{arr?.length ? arr.join(", ") : "—"}</span>
                </div>
              ))}
              <div className="flex gap-2 border-t border-white/5 pt-2">
                <Chip tone={entities.appointment_intent ? "emerald" : "dim"}>appointment intent</Chip>
                <Chip tone={entities.invoice_related ? "amber" : "dim"}>invoice related</Chip>
              </div>
            </div>
          </Panel>

          {/* AI answer sources (Phase 4: KB grounding + rules) */}
          <Panel title="AI answer sources" testId="call-kb-sources-panel">
            {(!call.kb_sources || call.kb_sources.length === 0) ? (
              <p className="text-xs text-zinc-600" data-testid="kb-sources-empty">No approved knowledge base articles were retrieved for this call.</p>
            ) : (
              <div className="space-y-1.5">
                {call.kb_sources.map((s) => (
                  <div key={s.id} className="flex items-center justify-between gap-2" data-testid={`kb-source-${s.id}`}>
                    <Link to={`/knowledge-base/${s.id}`} className="truncate text-xs text-emerald-400 transition-colors duration-150 hover:text-emerald-300">
                      {s.title}
                    </Link>
                    <Chip tone={s.used ? "emerald" : "dim"}>{s.used ? "used" : "retrieved"}</Chip>
                  </div>
                ))}
              </div>
            )}
            {call.rules_applied?.length > 0 && (
              <div className="mt-3 border-t border-white/5 pt-2">
                <p className="font-mono-data text-[9px] uppercase tracking-[0.1em] text-zinc-600">Rules applied</p>
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  {call.rules_applied.map((r) => (
                    <Chip key={r.id} tone="amber" testId={`rule-applied-${r.id}`}>{r.name}</Chip>
                  ))}
                </div>
              </div>
            )}
          </Panel>

          {/* Tags + notes */}
          <Panel title="Tags & internal notes" testId="call-notes-panel">
            <div className="flex gap-2">
              <input
                data-testid="call-tag-input"
                className="h-8 flex-1 rounded-md border border-zinc-800 bg-zinc-900 px-2.5 text-xs text-zinc-200 focus:border-zinc-400 focus:outline-none"
                placeholder="Add tag + Enter"
                value={tagInput}
                onChange={(e) => setTagInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && tagInput.trim()) {
                    e.preventDefault();
                    patch({ tags: [...(call.tags || []), tagInput.trim().toLowerCase()] }, "Tag added");
                    setTagInput("");
                  }
                }}
              />
            </div>
            {call.tags?.length > 0 && (
              <div className="mt-2 flex flex-wrap gap-1.5">
                {call.tags.map((t) => (
                  <button key={t} onClick={() => patch({ tags: call.tags.filter((x) => x !== t) }, "Tag removed")}
                    className="rounded-sm border border-white/20 bg-white/5 px-2 py-0.5 font-mono-data text-[10px] uppercase tracking-[0.1em] text-zinc-300 hover:border-red-400/40 hover:text-red-400">
                    #{t} ×
                  </button>
                ))}
              </div>
            )}
            <textarea
              data-testid="call-internal-notes-input"
              rows={3}
              className="mt-3 w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs text-zinc-200 focus:border-zinc-400 focus:outline-none"
              placeholder="Internal notes (not visible to caller)…"
              value={notesDraft}
              onChange={(e) => setNotesDraft(e.target.value)}
            />
            <button
              data-testid="call-notes-save-button"
              onClick={() => patch({ internal_notes: notesDraft }, "Notes saved")}
              className="mt-2 h-8 rounded-md border border-white/10 px-3 text-xs text-zinc-300 transition-colors duration-150 hover:bg-white/5"
            >
              Save notes
            </button>
          </Panel>

          {/* Tasks + audit tabs */}
          <Tabs defaultValue="tasks">
            <TabsList className="h-auto w-full justify-start gap-5 rounded-none border-b border-white/10 bg-transparent p-0">
              <TabsTrigger data-testid="call-tab-tasks" value="tasks" className={tabTrigger}>
                Action items <span className="ml-1 font-mono-data text-[10px] text-zinc-500">{tasks.length}</span>
              </TabsTrigger>
              <TabsTrigger data-testid="call-tab-audit" value="audit" className={tabTrigger}>Audit history</TabsTrigger>
            </TabsList>
            <TabsContent value="tasks" className="mt-4 space-y-2">
              <button
                data-testid="call-create-task-button"
                onClick={() => setTaskFormOpen(true)}
                className="flex h-8 items-center gap-1.5 rounded-md border border-white/10 px-3 text-xs text-zinc-300 transition-colors duration-150 hover:bg-white/5"
              >
                <Plus size={13} /> Create task
              </button>
              {tasks.length === 0 ? (
                <p className="py-4 text-center font-mono-data text-[10px] uppercase tracking-[0.15em] text-zinc-600">// no tasks for this call</p>
              ) : (
                tasks.map((t) => (
                  <div key={t.id} className="rounded-md border border-white/10 bg-[#141416] p-3" data-testid={`call-task-${t.id}`}>
                    <div className="flex items-start justify-between gap-2">
                      <p className="text-sm text-zinc-200">{t.title}</p>
                      <PriorityBadge value={t.priority} />
                    </div>
                    <div className="mt-2 flex items-center justify-between gap-2">
                      <span className="font-mono-data text-[10px] text-zinc-600">
                        {users.find((u) => u.id === t.assigned_to)?.name || "Unassigned"} · due {t.due_date || "—"}
                      </span>
                      <div className="w-32">
                        <Select value={t.status} onValueChange={(v) => quickStatus(t, v)}>
                          <SelectTrigger data-testid={`call-task-status-${t.id}`} className="h-7 border-zinc-800 bg-zinc-900 text-[10px] text-zinc-300 focus:ring-0">
                            <SelectValue />
                          </SelectTrigger>
                          <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                            {["new", "assigned", "in_progress", "waiting_on_client", "waiting_on_staff", "completed", "closed", "cancelled"].map((s) => (
                              <SelectItem key={s} value={s}>{s.replace(/_/g, " ")}</SelectItem>
                            ))}
                          </SelectContent>
                        </Select>
                      </div>
                    </div>
                  </div>
                ))
              )}
            </TabsContent>
            <TabsContent value="audit" className="mt-4 space-y-2" data-testid="call-audit-list">
              {auditLogs.length === 0 ? (
                <p className="py-4 text-center font-mono-data text-[10px] uppercase tracking-[0.15em] text-zinc-600">// no audit events</p>
              ) : (
                auditLogs.map((l) => (
                  <div key={l.id} className="border-b border-white/5 pb-2">
                    <p className="text-xs text-zinc-300">
                      <span className="font-mono-data uppercase tracking-[0.1em] text-emerald-400/80">{l.action.replace(/_/g, " ")}</span>
                      {" — "}{l.user_email || "system"}
                    </p>
                    <p className="mt-0.5 font-mono-data text-[9px] text-zinc-600">{fmtDateTime(l.timestamp)}</p>
                  </div>
                ))
              )}
            </TabsContent>
          </Tabs>
        </div>
      </div>

      <TaskFormDialog
        open={taskFormOpen}
        onOpenChange={setTaskFormOpen}
        task={null}
        defaults={{ source_call_id: call.id, contact_id: call.contact_id, title: "", priority: call.priority }}
        onSaved={() => api.get("/tasks", { params: { source_call_id: id } }).then((r) => setTasks(r.data.items))}
      />
    </div>
  );
}
