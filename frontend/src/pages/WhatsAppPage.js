import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  MagnifyingGlass, PaperPlaneRight, Sparkle, Warning, ChatCircleDots,
  ArrowBendUpRight, Files, WhatsappLogo,
} from "@phosphor-icons/react";
import { toast } from "sonner";
import api, { formatApiError } from "../lib/api";
import { useAuth, MANAGER_ROLES, ADMIN_ROLES } from "../context/AuthContext";
import { Chip } from "../components/CallBadges";
import { TemplatesDialog, SimulateInboundDialog } from "../components/WhatsAppDialogs";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "../components/ui/select";

const CONVO_STATUS_TONE = { open: "emerald", pending_ai: "amber", pending_staff: "amber", resolved: "dim" };
const STATUS_FILTERS = [["all", "All"], ["pending_staff", "Needs reply"], ["open", "Open"], ["resolved", "Resolved"]];

const fmtWhen = (iso) => {
  if (!iso) return "";
  const d = new Date(iso);
  const today = new Date().toDateString() === d.toDateString();
  return today
    ? d.toLocaleTimeString("en-AU", { hour: "2-digit", minute: "2-digit" })
    : d.toLocaleDateString("en-AU", { day: "numeric", month: "short" });
};

export default function WhatsAppPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const isManager = MANAGER_ROLES.includes(user.role);
  const isAdmin = ADMIN_ROLES.includes(user.role);

  const [convos, setConvos] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [statusFilter, setStatusFilter] = useState("all");
  const [search, setSearch] = useState("");
  const [templates, setTemplates] = useState([]);
  const [composer, setComposer] = useState("");
  const [templateId, setTemplateId] = useState(null);
  const [aiDraft, setAiDraft] = useState(false);
  const [suggesting, setSuggesting] = useState(false);
  const [sending, setSending] = useState(false);
  const [tplOpen, setTplOpen] = useState(false);
  const [simOpen, setSimOpen] = useState(false);
  const bottomRef = useRef(null);

  const loadTemplates = useCallback(() => {
    api.get("/whatsapp/templates").then((r) => setTemplates(r.data)).catch(() => {});
  }, []);

  const load = useCallback(() => {
    const params = {};
    if (statusFilter !== "all") params.status = statusFilter;
    if (search.trim()) params.search = search.trim();
    api.get("/whatsapp/conversations", { params }).then((r) => setConvos(r.data)).catch(() => {});
  }, [statusFilter, search]);

  useEffect(() => { loadTemplates(); }, [loadTemplates]);
  useEffect(() => {
    const t = setTimeout(load, search ? 300 : 0);
    return () => clearTimeout(t);
  }, [load, search]);

  const selected = useMemo(() => convos.find((c) => c.id === selectedId) || null, [convos, selectedId]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [selectedId, selected?.messages?.length]);

  const replaceConvo = (updated) =>
    setConvos((cs) => {
      const exists = cs.some((c) => c.id === updated.id);
      const next = exists ? cs.map((c) => (c.id === updated.id ? updated : c)) : [updated, ...cs];
      return [...next].sort((a, b) => (b.last_message_at || "").localeCompare(a.last_message_at || ""));
    });

  const displayName = (c) => c.contact_name || c.phone;

  const pickTemplate = (tid) => {
    if (tid === "none") { setTemplateId(null); return; }
    const t = templates.find((x) => x.id === tid);
    if (!t) return;
    const first = (selected?.contact_name || "").split(" ")[0] || "there";
    setComposer(t.body.replace(/\{name\}/g, first));
    setTemplateId(tid);
    setAiDraft(false);
  };

  const send = async () => {
    if (!composer.trim() || !selected) return;
    setSending(true);
    try {
      const { data } = await api.post(`/whatsapp/conversations/${selected.id}/messages`, {
        text: composer.trim(), template_id: templateId,
      });
      replaceConvo(data);
      setComposer("");
      setTemplateId(null);
      setAiDraft(false);
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Send failed");
    } finally {
      setSending(false);
    }
  };

  const suggest = async () => {
    if (!selected) return;
    setSuggesting(true);
    try {
      const { data } = await api.post(`/whatsapp/conversations/${selected.id}/suggest`);
      setComposer(data.suggestion);
      setTemplateId(null);
      setAiDraft(true);
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "AI suggestion failed");
    } finally {
      setSuggesting(false);
    }
  };

  const escalate = async () => {
    if (!selected) return;
    try {
      const { data } = await api.post(`/whatsapp/conversations/${selected.id}/escalate`, {});
      replaceConvo(data.conversation);
      toast.success("Escalated — follow-up task created", {
        action: { label: "View tasks", onClick: () => navigate("/tasks") },
      });
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Escalation failed");
    }
  };

  const setStatus = async (status) => {
    if (!selected) return;
    try {
      const { data } = await api.patch(`/whatsapp/conversations/${selected.id}`, { status });
      replaceConvo(data);
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Update failed");
    }
  };

  return (
    <div className="flex h-[calc(100vh-64px)] flex-col" data-testid="whatsapp-page">
      {/* Page header */}
      <div className="flex flex-wrap items-center gap-3 border-b border-white/10 px-6 py-3.5">
        <WhatsappLogo size={20} className="text-emerald-400" />
        <h1 className="font-heading text-xl font-medium tracking-tight">WhatsApp inbox</h1>
        <Chip tone="amber" testId="whatsapp-simulated-badge">SIMULATED — not connected to WhatsApp Business API</Chip>
        <div className="ml-auto flex gap-2">
          <button data-testid="wa-templates-button" onClick={() => setTplOpen(true)}
            className="flex h-8 items-center gap-1.5 rounded-md border border-white/10 px-3 text-xs text-zinc-300 transition-colors duration-150 hover:bg-white/5">
            <Files size={13} /> Templates
          </button>
          {isManager && (
            <button data-testid="wa-simulate-button" onClick={() => setSimOpen(true)}
              className="flex h-8 items-center gap-1.5 rounded-md bg-emerald-500 px-3 text-xs font-medium text-zinc-950 transition-colors duration-150 hover:bg-emerald-400">
              <ChatCircleDots size={13} weight="bold" /> Simulate inbound
            </button>
          )}
        </div>
      </div>

      <div className="grid min-h-0 flex-1 grid-cols-[330px_1fr]">
        {/* Left pane */}
        <div className="flex min-h-0 flex-col border-r border-white/10 bg-[#0E0E11]">
          <div className="space-y-2.5 border-b border-white/10 p-3">
            <div className="relative">
              <MagnifyingGlass size={13} className="absolute left-3 top-1/2 -translate-y-1/2 text-zinc-600" />
              <input data-testid="wa-search-input" className="h-8 w-full rounded-md border border-zinc-800 bg-zinc-900 pl-8 pr-3 text-xs text-zinc-200 placeholder:text-zinc-600 focus:border-zinc-400 focus:outline-none"
                placeholder="Search name or phone…" value={search} onChange={(e) => setSearch(e.target.value)} />
            </div>
            <div className="flex gap-1">
              {STATUS_FILTERS.map(([v, l]) => (
                <button key={v} data-testid={`wa-filter-${v}`} onClick={() => setStatusFilter(v)}
                  className={`h-6 rounded px-2 text-[10px] transition-colors duration-150 ${statusFilter === v ? "bg-white/10 text-white" : "text-zinc-500 hover:text-zinc-300"}`}>
                  {l}
                </button>
              ))}
            </div>
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto" data-testid="wa-conversation-list">
            {convos.length === 0 ? (
              <p className="px-4 py-10 text-center text-xs text-zinc-600">No conversations.</p>
            ) : (
              convos.map((c) => {
                const last = c.messages[c.messages.length - 1];
                return (
                  <button key={c.id} data-testid={`wa-convo-${c.id}`} onClick={() => { setSelectedId(c.id); setComposer(""); setTemplateId(null); setAiDraft(false); }}
                    className={`block w-full border-b border-white/5 px-4 py-3 text-left transition-colors duration-150 ${selectedId === c.id ? "bg-white/5" : "hover:bg-white/5"}`}>
                    <div className="flex items-center justify-between gap-2">
                      <p className="truncate text-sm text-zinc-200">{displayName(c)}</p>
                      <span className="shrink-0 font-mono-data text-[9px] text-zinc-600">{fmtWhen(c.last_message_at)}</span>
                    </div>
                    <p className="mt-0.5 truncate text-xs text-zinc-500">
                      {last ? `${last.direction === "inbound" ? "" : "You: "}${last.text}` : "—"}
                    </p>
                    <div className="mt-1.5 flex items-center gap-1.5">
                      <Chip tone={CONVO_STATUS_TONE[c.status] || "zinc"}>{c.status.replace(/_/g, " ")}</Chip>
                      {!c.opt_in && <Chip tone="red">opted out</Chip>}
                      {!c.contact_id && <Chip tone="dim">unknown</Chip>}
                    </div>
                  </button>
                );
              })
            )}
          </div>
        </div>

        {/* Right pane */}
        {!selected ? (
          <div className="flex items-center justify-center" data-testid="wa-empty-state">
            <div className="text-center">
              <ChatCircleDots size={32} className="mx-auto text-zinc-700" />
              <p className="mt-3 text-sm text-zinc-500">Select a conversation to read and reply.</p>
            </div>
          </div>
        ) : (
          <div className="flex min-h-0 flex-col">
            {/* Thread header */}
            <div className="flex flex-wrap items-center gap-3 border-b border-white/10 px-5 py-3" data-testid="wa-thread-header">
              <div>
                <p className="text-sm font-medium text-zinc-100">{displayName(selected)}</p>
                <p className="font-mono-data text-[10px] text-zinc-600">{selected.phone}{selected.assigned_to_name ? ` · assigned to ${selected.assigned_to_name}` : ""}</p>
              </div>
              {!selected.opt_in && <Chip tone="red">opted out</Chip>}
              <div className="ml-auto flex items-center gap-2">
                <div className="w-36">
                  <Select value={selected.status} onValueChange={setStatus}>
                    <SelectTrigger data-testid="wa-status-select" className="h-8 border-zinc-800 bg-zinc-900 text-xs text-zinc-300 focus:ring-0">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                      {["open", "pending_staff", "pending_ai", "resolved"].map((s) => (
                        <SelectItem key={s} value={s}>{s.replace(/_/g, " ")}</SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <button data-testid="wa-escalate-button" onClick={escalate}
                  className="flex h-8 items-center gap-1.5 rounded-md border border-amber-400/30 px-3 text-xs text-amber-400 transition-colors duration-150 hover:bg-amber-400/10">
                  <ArrowBendUpRight size={13} /> Escalate to task
                </button>
              </div>
            </div>

            {/* Messages */}
            <div className="min-h-0 flex-1 space-y-3 overflow-y-auto px-5 py-4" data-testid="wa-message-thread">
              {selected.messages.map((m) => (
                <div key={m.id} className={`flex ${m.direction === "outbound" ? "justify-end" : "justify-start"}`}>
                  <div className={`max-w-[70%] rounded-lg px-3.5 py-2 ${
                    m.direction === "outbound"
                      ? "rounded-br-sm border border-emerald-400/20 bg-emerald-400/10"
                      : "rounded-bl-sm border border-white/10 bg-[#18181B]"
                  }`}>
                    <p className="whitespace-pre-wrap text-sm leading-relaxed text-zinc-200">{m.text}</p>
                    <p className="mt-1 text-right font-mono-data text-[9px] text-zinc-600">
                      {m.direction === "outbound" ? `${m.sender} · ` : ""}{fmtWhen(m.timestamp)} · simulated
                    </p>
                  </div>
                </div>
              ))}
              <div ref={bottomRef} />
            </div>

            {/* Composer */}
            {!selected.opt_in ? (
              <div className="flex items-center gap-2.5 border-t border-red-400/20 bg-red-400/5 px-5 py-4" data-testid="wa-optout-banner">
                <Warning size={16} className="text-red-400" />
                <p className="text-sm text-red-400">This contact has opted out of WhatsApp — outbound messaging is blocked.</p>
              </div>
            ) : (
              <div className="border-t border-white/10 px-5 py-3.5">
                {aiDraft && (
                  <p className="mb-2 flex items-center gap-1.5 font-mono-data text-[10px] uppercase tracking-[0.12em] text-emerald-400" data-testid="wa-ai-draft-hint">
                    <Sparkle size={11} /> AI draft — review and edit before sending. Nothing is sent automatically.
                  </p>
                )}
                <div className="flex items-end gap-2">
                  <div className="w-44 shrink-0">
                    <Select value={templateId || "none"} onValueChange={pickTemplate}>
                      <SelectTrigger data-testid="wa-template-select" className="h-9 border-zinc-800 bg-zinc-900 text-xs text-zinc-400 focus:ring-0">
                        <SelectValue placeholder="Template…" />
                      </SelectTrigger>
                      <SelectContent className="max-h-60 border-white/10 bg-[#1C1C1F] text-zinc-200">
                        <SelectItem value="none">No template</SelectItem>
                        {templates.map((t) => (
                          <SelectItem key={t.id} value={t.id}>
                            {t.name}{t.approval_status !== "approved" ? " (draft)" : ""}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>
                  <textarea data-testid="wa-composer-input" rows={2}
                    className="min-h-[36px] flex-1 resize-none rounded-md border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-200 placeholder:text-zinc-600 focus:border-zinc-400 focus:outline-none"
                    placeholder="Type a reply…" value={composer}
                    onChange={(e) => { setComposer(e.target.value); if (aiDraft) setAiDraft(true); }}
                    onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } }} />
                  <button data-testid="wa-suggest-button" onClick={suggest} disabled={suggesting}
                    className="flex h-9 items-center gap-1.5 rounded-md border border-emerald-400/30 px-3 text-xs text-emerald-400 transition-colors duration-150 hover:bg-emerald-400/10 disabled:opacity-50">
                    <Sparkle size={13} /> {suggesting ? "Thinking…" : "Suggest reply"}
                  </button>
                  <button data-testid="wa-send-button" onClick={send} disabled={sending || !composer.trim()}
                    className="flex h-9 items-center gap-1.5 rounded-md bg-emerald-500 px-3.5 text-sm font-medium text-zinc-950 transition-colors duration-150 hover:bg-emerald-400 disabled:opacity-50">
                    <PaperPlaneRight size={14} weight="bold" /> Send
                  </button>
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      <TemplatesDialog open={tplOpen} onOpenChange={setTplOpen} isAdmin={isAdmin} onChanged={loadTemplates} />
      <SimulateInboundDialog open={simOpen} onOpenChange={setSimOpen}
        onDone={(convo) => { replaceConvo(convo); setSelectedId(convo.id); }} />
    </div>
  );
}
