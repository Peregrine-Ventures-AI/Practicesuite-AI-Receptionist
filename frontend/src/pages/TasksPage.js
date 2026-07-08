import { useCallback, useEffect, useState } from "react";
import { DragDropContext, Droppable, Draggable } from "@hello-pangea/dnd";
import { Plus, Table as TableIcon, Kanban, Trash, MagnifyingGlass, ArrowSquareOut } from "@phosphor-icons/react";
import { Link, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import api, { formatApiError } from "../lib/api";
import { useAuth, MANAGER_ROLES } from "../context/AuthContext";
import { TaskFormDialog, STATUSES, ESCALATION_TYPES } from "../components/TaskFormDialog";
import { PriorityBadge, StatusBadge, PRIORITY_RANK } from "../components/CallBadges";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "../components/ui/select";

const selectCls = "h-9 w-40 border-zinc-800 bg-zinc-900 text-xs text-zinc-200 focus:ring-0 focus:border-zinc-400";
const ACTION_TYPES = ["callback", "send_email", "review_tax_question", "follow_up_invoice", "request_documents",
  "book_appointment", "escalate_to_accountant", "update_client_record", "review_urgent"];

function FilterSelect({ value, onChange, placeholder, options, testId }) {
  return (
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger data-testid={testId} className={selectCls}><SelectValue placeholder={placeholder} /></SelectTrigger>
      <SelectContent className="max-h-60 border-white/10 bg-[#1C1C1F] text-zinc-200">
        <SelectItem value="all">{placeholder}</SelectItem>
        {options.map((o) => (
          <SelectItem key={o.value || o} value={o.value || o}>{(o.label || o).replace(/_/g, " ")}</SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

export default function TasksPage() {
  const { user } = useAuth();
  const isManager = MANAGER_ROLES.includes(user.role);

  const [tasks, setTasks] = useState([]);
  const [total, setTotal] = useState(0);
  const [users, setUsers] = useState([]);
  const [view, setView] = useState("table"); // table | kanban
  const [searchParams] = useSearchParams();
  const [filters, setFilters] = useState({ status: "all", priority: "all", assigned_to: "all", action_type: "all", escalation_type: "all", search: searchParams.get("search") || "", due_from: "", due_to: "" });
  const [formOpen, setFormOpen] = useState(false);
  const [editTask, setEditTask] = useState(null);

  const setF = (key) => (v) => setFilters((f) => ({ ...f, [key]: v }));

  const load = useCallback(async () => {
    const params = { limit: 200 };
    ["status", "priority", "assigned_to", "action_type", "escalation_type"].forEach((k) => {
      if (filters[k] !== "all") params[k] = filters[k];
    });
    if (filters.search.trim()) params.search = filters.search.trim();
    if (filters.due_from) params.due_from = filters.due_from;
    if (filters.due_to) params.due_to = filters.due_to;
    const { data } = await api.get("/tasks", { params });
    setTasks(data.items);
    setTotal(data.total);
  }, [filters]);

  useEffect(() => {
    api.get("/users").then((r) => setUsers(r.data.filter((u) => u.role !== "super_admin")));
  }, []);

  useEffect(() => {
    const t = setTimeout(load, filters.search ? 300 : 0);
    return () => clearTimeout(t);
  }, [load, filters.search]);

  const userName = (uid) => users.find((u) => u.id === uid)?.name || "—";

  const changeStatus = async (task, status) => {
    const prev = tasks;
    setTasks((ts) => ts.map((t) => (t.id === task.id ? { ...t, status } : t)));
    try {
      await api.patch(`/tasks/${task.id}`, { status });
    } catch (err) {
      setTasks(prev);
      toast.error(formatApiError(err.response?.data?.detail) || "Status change failed");
    }
  };

  const onDragEnd = (result) => {
    if (!result.destination) return;
    const newStatus = result.destination.droppableId;
    const task = tasks.find((t) => t.id === result.draggableId);
    if (task && task.status !== newStatus) changeStatus(task, newStatus);
  };

  const remove = async (task) => {
    try {
      await api.delete(`/tasks/${task.id}`);
      toast.success("Task deleted");
      load();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Delete failed");
    }
  };

  const sorted = [...tasks].sort((a, b) =>
    (PRIORITY_RANK[a.priority] ?? 9) - (PRIORITY_RANK[b.priority] ?? 9) || (a.due_date || "9999").localeCompare(b.due_date || "9999"));

  return (
    <div className="px-8 py-8">
      <div className="flex items-end justify-between">
        <div>
          <h1 className="font-heading text-3xl font-medium tracking-tight">Tasks</h1>
          <p className="mt-1 text-sm text-zinc-500" data-testid="tasks-total-count">{total} task{total === 1 ? "" : "s"}</p>
        </div>
        <div className="flex gap-2">
          <div className="flex rounded-md border border-white/10">
            <button data-testid="tasks-view-table" onClick={() => setView("table")}
              className={`flex h-9 items-center gap-1.5 rounded-l-md px-3 text-xs transition-colors duration-150 ${view === "table" ? "bg-white/10 text-white" : "text-zinc-400 hover:bg-white/5"}`}>
              <TableIcon size={14} /> Table
            </button>
            <button data-testid="tasks-view-kanban" onClick={() => setView("kanban")}
              className={`flex h-9 items-center gap-1.5 rounded-r-md px-3 text-xs transition-colors duration-150 ${view === "kanban" ? "bg-white/10 text-white" : "text-zinc-400 hover:bg-white/5"}`}>
              <Kanban size={14} /> Kanban
            </button>
          </div>
          <button data-testid="tasks-new-button" onClick={() => { setEditTask(null); setFormOpen(true); }}
            className="flex h-9 items-center gap-2 rounded-md bg-zinc-50 px-4 text-sm font-medium text-zinc-950 transition-colors duration-150 hover:bg-white">
            <Plus size={15} weight="bold" /> New task
          </button>
        </div>
      </div>

      {/* Filters */}
      <div className="mt-6 flex flex-wrap items-center gap-2">
        <div className="relative w-52">
          <MagnifyingGlass size={13} className="absolute left-3 top-1/2 -translate-y-1/2 text-zinc-500" />
          <input data-testid="tasks-search-input" placeholder="Search tasks…" value={filters.search}
            onChange={(e) => setF("search")(e.target.value)}
            className="h-9 w-full rounded-md border border-zinc-800 bg-zinc-900 pl-8 pr-3 text-xs text-zinc-200 placeholder:text-zinc-600 focus:border-zinc-400 focus:outline-none" />
        </div>
        <FilterSelect testId="tasks-status-filter" value={filters.status} onChange={setF("status")} placeholder="All statuses" options={STATUSES} />
        <FilterSelect testId="tasks-priority-filter" value={filters.priority} onChange={setF("priority")} placeholder="All priorities" options={["urgent", "high", "normal", "low"]} />
        <FilterSelect testId="tasks-assignee-filter" value={filters.assigned_to} onChange={setF("assigned_to")} placeholder="All assignees"
          options={users.map((u) => ({ value: u.id, label: u.name }))} />
        <FilterSelect testId="tasks-action-type-filter" value={filters.action_type} onChange={setF("action_type")} placeholder="All action types" options={ACTION_TYPES} />
        <FilterSelect testId="tasks-escalation-filter" value={filters.escalation_type} onChange={setF("escalation_type")} placeholder="All escalations" options={ESCALATION_TYPES} />
        <input data-testid="tasks-due-from" type="date" className="h-9 rounded-md border border-zinc-800 bg-zinc-900 px-2 text-xs text-zinc-300 focus:border-zinc-400 focus:outline-none"
          value={filters.due_from} onChange={(e) => setF("due_from")(e.target.value)} />
        <input data-testid="tasks-due-to" type="date" className="h-9 rounded-md border border-zinc-800 bg-zinc-900 px-2 text-xs text-zinc-300 focus:border-zinc-400 focus:outline-none"
          value={filters.due_to} onChange={(e) => setF("due_to")(e.target.value)} />
      </div>

      {view === "table" ? (
        <div className="mt-5 overflow-x-auto rounded-md border border-white/10">
          <table className="w-full border-collapse text-sm" data-testid="tasks-table">
            <thead>
              <tr className="border-b border-white/10 bg-[#141416]">
                {["Task", "Assignee", "Action type", "Escalation", "Priority", "Status", "Due", "Call", ""].map((h, i) => (
                  <th key={i} className="whitespace-nowrap px-3 py-2.5 text-left text-[10px] font-medium uppercase tracking-[0.12em] text-zinc-500">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {sorted.length === 0 ? (
                <tr><td colSpan={9} className="px-4 py-10 text-center text-zinc-500" data-testid="tasks-empty-state">No tasks found.</td></tr>
              ) : (
                sorted.map((t) => (
                  <tr key={t.id} data-testid={`task-row-${t.id}`}
                    className="border-b border-white/5 transition-colors duration-150 hover:bg-white/5">
                    <td className="max-w-md cursor-pointer px-3 py-2" onClick={() => { setEditTask(t); setFormOpen(true); }}>
                      <p className="truncate text-zinc-200">{t.title}</p>
                      {t.description && <p className="truncate text-xs text-zinc-600">{t.description}</p>}
                    </td>
                    <td className="px-3 py-2 text-xs text-zinc-400">{userName(t.assigned_to)}</td>
                    <td className="px-3 py-2 font-mono-data text-[10px] uppercase tracking-[0.05em] text-zinc-500">{(t.action_type || "—").replace(/_/g, " ")}</td>
                    <td className="px-3 py-2" data-testid={`task-escalation-${t.id}`}>
                      {t.escalation_type ? (
                        <>
                          <span className="font-mono-data text-[10px] uppercase tracking-[0.05em] text-amber-400">{t.escalation_type.replace(/_/g, " ")}</span>
                          {t.preferred_contact_method && (
                            <p className="font-mono-data text-[9px] text-zinc-600">via {t.preferred_contact_method.replace(/_/g, " ")}</p>
                          )}
                        </>
                      ) : <span className="text-xs text-zinc-700">—</span>}
                    </td>
                    <td className="px-3 py-2"><PriorityBadge value={t.priority} /></td>
                    <td className="px-3 py-2">
                      <div className="w-36">
                        <Select value={t.status} onValueChange={(v) => changeStatus(t, v)}>
                          <SelectTrigger data-testid={`task-status-select-${t.id}`} className="h-7 border-zinc-800 bg-zinc-900 text-[10px] text-zinc-300 focus:ring-0">
                            <SelectValue />
                          </SelectTrigger>
                          <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                            {STATUSES.map((s) => <SelectItem key={s} value={s}>{s.replace(/_/g, " ")}</SelectItem>)}
                          </SelectContent>
                        </Select>
                      </div>
                    </td>
                    <td className="px-3 py-2 font-mono-data text-xs text-zinc-500">{t.due_date || "—"}</td>
                    <td className="px-3 py-2">
                      {t.source_call_id ? (
                        <Link to={`/calls/${t.source_call_id}`} data-testid={`task-call-link-${t.id}`}
                          className="inline-flex items-center gap-1 text-xs text-emerald-400 transition-colors duration-150 hover:text-emerald-300">
                          <ArrowSquareOut size={12} /> call
                        </Link>
                      ) : <span className="text-xs text-zinc-700">—</span>}
                    </td>
                    <td className="px-3 py-2">
                      {isManager && (
                        <button data-testid={`task-delete-${t.id}`} onClick={() => remove(t)}
                          className="text-zinc-600 transition-colors duration-150 hover:text-red-400">
                          <Trash size={14} />
                        </button>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      ) : (
        <DragDropContext onDragEnd={onDragEnd}>
          <div className="mt-5 flex gap-3 overflow-x-auto pb-4" data-testid="tasks-kanban">
            {STATUSES.map((status) => {
              const col = sorted.filter((t) => t.status === status);
              return (
                <Droppable droppableId={status} key={status}>
                  {(provided, snapshot) => (
                    <div
                      ref={provided.innerRef}
                      {...provided.droppableProps}
                      data-testid={`kanban-column-${status}`}
                      className={`w-64 shrink-0 rounded-md border p-2 transition-colors duration-150 ${
                        snapshot.isDraggingOver ? "border-emerald-400/40 bg-emerald-400/5" : "border-white/10 bg-[#0E0E11]"
                      }`}
                    >
                      <div className="flex items-center justify-between px-1 pb-2">
                        <StatusBadge value={status} />
                        <span className="font-mono-data text-[10px] text-zinc-600">{col.length}</span>
                      </div>
                      <div className="min-h-[60px] space-y-2">
                        {col.map((t, idx) => (
                          <Draggable draggableId={t.id} index={idx} key={t.id}>
                            {(prov, snap) => (
                              <div
                                ref={prov.innerRef}
                                {...prov.draggableProps}
                                {...prov.dragHandleProps}
                                data-testid={`kanban-card-${t.id}`}
                                onClick={() => { setEditTask(t); setFormOpen(true); }}
                                className={`cursor-grab rounded-md border bg-[#141416] p-3 transition-colors duration-150 ${
                                  snap.isDragging ? "border-emerald-400/50" : "border-white/10 hover:border-white/25"
                                }`}
                              >
                                <p className="text-xs leading-snug text-zinc-200">{t.title}</p>
                                <div className="mt-2 flex items-center justify-between">
                                  <PriorityBadge value={t.priority} />
                                  <span className="font-mono-data text-[9px] text-zinc-600">{t.due_date || ""}</span>
                                </div>
                                <p className="mt-1.5 text-[10px] text-zinc-500">{userName(t.assigned_to)}</p>
                              </div>
                            )}
                          </Draggable>
                        ))}
                        {provided.placeholder}
                      </div>
                    </div>
                  )}
                </Droppable>
              );
            })}
          </div>
        </DragDropContext>
      )}

      <TaskFormDialog open={formOpen} onOpenChange={setFormOpen} task={editTask} onSaved={load} />
    </div>
  );
}
