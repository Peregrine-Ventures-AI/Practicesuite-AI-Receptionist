import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { PhoneCall, CheckCircle } from "@phosphor-icons/react";
import { toast } from "sonner";
import api, { formatApiError } from "../lib/api";
import { useAuth, MANAGER_ROLES } from "../context/AuthContext";
import { SimulateCallDialog } from "../components/SimulateCallDialog";
import {
  CategoryBadge, OutcomeBadge, PriorityBadge, MatchBadge, PRIORITY_RANK, fmtDateTime,
} from "../components/CallBadges";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "../components/ui/select";

const CARDS = [
  { key: "total_calls", label: "Total calls" },
  { key: "answered_calls", label: "Answered" },
  { key: "missed_calls", label: "Missed" },
  { key: "new_leads", label: "New leads" },
  { key: "existing_client_calls", label: "Client calls" },
  { key: "appointments_booked", label: "Appointments" },
  { key: "appointments_cancelled", label: "Cancellations" },
  { key: "callback_requests", label: "Callbacks" },
  { key: "unresolved", label: "Unresolved" },
  { key: "outbound_calls", label: "Outbound" },
  { key: "whatsapp_messages", label: "WhatsApp" },
];

export default function DashboardPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const canSimulate = MANAGER_ROLES.includes(user.role);

  const [summary, setSummary] = useState(null);
  const [period, setPeriod] = useState("today");
  const [feed, setFeed] = useState([]);
  const [actionItems, setActionItems] = useState([]);
  const [users, setUsers] = useState([]);
  const [simOpen, setSimOpen] = useState(false);

  const load = useCallback(() => {
    api.get("/dashboard/summary").then((r) => setSummary(r.data)).catch(() => {});
    api.get("/calls", { params: { limit: 10 } }).then((r) => setFeed(r.data.items)).catch(() => {});
    api.get("/tasks", { params: { open_only: true, limit: 30 } }).then((r) => setActionItems(r.data.items)).catch(() => {});
  }, []);

  useEffect(() => {
    load();
    api.get("/users").then((r) => setUsers(r.data.filter((u) => u.role !== "super_admin"))).catch(() => {});
  }, [load]);

  const completeTask = async (t) => {
    try {
      await api.patch(`/tasks/${t.id}`, { status: "completed" });
      toast.success("Task completed");
      load();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Failed");
    }
  };

  const reassignTask = async (t, uid) => {
    try {
      await api.patch(`/tasks/${t.id}`, { assigned_to: uid === "none" ? null : uid });
      toast.success("Task reassigned");
      load();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Failed");
    }
  };

  const metrics = summary ? summary[period] : null;
  const isManager = MANAGER_ROLES.includes(user.role);
  const sortedActions = [...actionItems].sort((a, b) =>
    (PRIORITY_RANK[a.priority] ?? 9) - (PRIORITY_RANK[b.priority] ?? 9) || (a.due_date || "9999").localeCompare(b.due_date || "9999"));

  return (
    <div className="px-8 py-8">
      <div className="flex items-end justify-between">
        <div>
          <h1 className="font-heading text-3xl font-medium tracking-tight">Dashboard</h1>
          <p className="mt-1 text-sm text-zinc-500">Good {new Date().getHours() < 12 ? "morning" : new Date().getHours() < 17 ? "afternoon" : "evening"}, {user.name.split(" ")[0]}.</p>
        </div>
        {canSimulate && (
          <button data-testid="dashboard-simulate-button" onClick={() => setSimOpen(true)}
            className="flex h-9 items-center gap-2 rounded-md bg-emerald-500 px-4 text-sm font-medium text-zinc-950 transition-colors duration-150 hover:bg-emerald-400">
            <PhoneCall size={15} weight="bold" /> Simulate incoming call
          </button>
        )}
      </div>

      {/* Period toggle */}
      <div className="mt-6 flex gap-1 rounded-md border border-white/10 p-1 w-fit">
        {[["today", "Today"], ["week", "This week"]].map(([p, l]) => (
          <button key={p} data-testid={`dashboard-period-${p}`} onClick={() => setPeriod(p)}
            className={`h-7 rounded px-3 text-xs transition-colors duration-150 ${period === p ? "bg-white/10 text-white" : "text-zinc-500 hover:text-zinc-300"}`}>
            {l}
          </button>
        ))}
      </div>

      {/* Summary cards */}
      <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5" data-testid="dashboard-cards">
        {CARDS.map((c) => (
          <div key={c.key} className="rounded-md border border-white/10 bg-[#141416] px-4 py-3">
            <p className="text-[10px] font-medium uppercase tracking-[0.15em] text-zinc-600">{c.label}</p>
            <p className="mt-1 font-mono-data text-2xl text-zinc-100" data-testid={`dashboard-card-${c.key}`}>
              {metrics ? metrics[c.key] : "—"}
            </p>
          </div>
        ))}
      </div>

      {/* Open tasks strip */}
      <div className="mt-3 flex items-center gap-4 rounded-md border border-amber-400/20 bg-amber-400/5 px-4 py-2.5">
        <p className="font-mono-data text-xs text-amber-400" data-testid="dashboard-open-tasks">
          {summary ? summary.open_tasks : "—"} open task{summary?.open_tasks === 1 ? "" : "s"} requiring action
        </p>
        {summary?.urgent_open_tasks > 0 && (
          <p className="font-mono-data text-xs text-red-400" data-testid="dashboard-urgent-tasks">{summary.urgent_open_tasks} urgent</p>
        )}
      </div>

      <div className="mt-8 grid gap-6 lg:grid-cols-5">
        {/* Activity feed */}
        <div className="lg:col-span-3">
          <h2 className="font-heading text-lg font-medium tracking-tight">Call activity</h2>
          <div className="mt-3 divide-y divide-white/5 rounded-md border border-white/10" data-testid="dashboard-feed">
            {feed.length === 0 ? (
              <p className="px-4 py-10 text-center text-sm text-zinc-600">No calls yet — simulate one to get started.</p>
            ) : (
              feed.map((c) => (
                <button key={c.id} data-testid={`feed-call-${c.id}`} onClick={() => navigate(`/calls/${c.id}`)}
                  className="block w-full px-4 py-3 text-left transition-colors duration-150 hover:bg-white/5">
                  <div className="flex items-center justify-between gap-3">
                    <div className="flex items-center gap-2.5">
                      <span className="text-sm text-zinc-200">{c.caller_name || "Unknown"}</span>
                      <MatchBadge contactType={c.contact_type} />
                    </div>
                    <span className="font-mono-data text-[10px] text-zinc-600">{fmtDateTime(c.created_at)}</span>
                  </div>
                  <p className="mt-1 line-clamp-1 text-xs text-zinc-500">{c.summary}</p>
                  <div className="mt-2 flex items-center gap-2">
                    <CategoryBadge value={c.category} />
                    <OutcomeBadge value={c.outcome} />
                    <PriorityBadge value={c.priority} />
                    {c.open_tasks_count > 0 && (
                      <span className="ml-auto font-mono-data text-[10px] text-amber-400">{c.open_tasks_count} open task{c.open_tasks_count === 1 ? "" : "s"}</span>
                    )}
                  </div>
                </button>
              ))
            )}
          </div>
        </div>

        {/* Action items */}
        <div className="lg:col-span-2">
          <h2 className="font-heading text-lg font-medium tracking-tight">Action items</h2>
          <div className="mt-3 space-y-2" data-testid="dashboard-action-items">
            {sortedActions.length === 0 ? (
              <p className="rounded-md border border-dashed border-white/10 px-4 py-8 text-center font-mono-data text-[10px] uppercase tracking-[0.15em] text-zinc-600">// all clear</p>
            ) : (
              sortedActions.slice(0, 8).map((t) => (
                <div key={t.id} className="rounded-md border border-white/10 bg-[#141416] p-3" data-testid={`action-item-${t.id}`}>
                  <div className="flex items-start justify-between gap-2">
                    <p className="text-sm leading-snug text-zinc-200">{t.title}</p>
                    <PriorityBadge value={t.priority} />
                  </div>
                  <div className="mt-2 flex items-center justify-between gap-2">
                    <span className="font-mono-data text-[10px] text-zinc-600">
                      {users.find((u) => u.id === t.assigned_to)?.name || "Unassigned"} · due {t.due_date || "—"}
                    </span>
                    <div className="flex items-center gap-1.5">
                      {isManager && (
                        <div className="w-28">
                          <Select value={t.assigned_to || "none"} onValueChange={(v) => reassignTask(t, v)}>
                            <SelectTrigger data-testid={`action-item-reassign-${t.id}`} className="h-6 border-zinc-800 bg-zinc-900 text-[9px] text-zinc-400 focus:ring-0">
                              <SelectValue />
                            </SelectTrigger>
                            <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                              <SelectItem value="none">Unassigned</SelectItem>
                              {users.map((u) => <SelectItem key={u.id} value={u.id}>{u.name}</SelectItem>)}
                            </SelectContent>
                          </Select>
                        </div>
                      )}
                      <button data-testid={`action-item-complete-${t.id}`} onClick={() => completeTask(t)}
                        className="flex h-6 items-center gap-1 rounded border border-emerald-400/30 px-2 text-[10px] text-emerald-400 transition-colors duration-150 hover:bg-emerald-400/10">
                        <CheckCircle size={11} /> Done
                      </button>
                    </div>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </div>

      <SimulateCallDialog open={simOpen} onOpenChange={setSimOpen} onCompleted={load} />
    </div>
  );
}
