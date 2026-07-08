import { useEffect, useState } from "react";
import { toast } from "sonner";
import api, { formatApiError } from "../lib/api";
import { useAuth, MANAGER_ROLES } from "../context/AuthContext";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter,
} from "./ui/dialog";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "./ui/select";

const inputCls =
  "h-9 w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 text-sm text-zinc-200 focus:border-zinc-400 focus:outline-none disabled:opacity-50";
const labelCls = "mb-1 block text-xs font-medium uppercase tracking-[0.12em] text-zinc-500";
const selectCls = "h-9 w-full border-zinc-800 bg-zinc-900 text-sm text-zinc-200 focus:ring-0 focus:border-zinc-400 disabled:opacity-50";

const EMPTY = {
  title: "", description: "", assigned_to: null, contact_id: null,
  due_date: "", priority: "normal", status: "new", tags: [], internal_notes: "",
  escalation_type: null,
};

export const STATUSES = ["new", "assigned", "in_progress", "waiting_on_client", "waiting_on_staff", "completed", "closed", "cancelled"];
export const ESCALATION_TYPES = ["accountant_escalation", "urgent_callback", "general_callback",
  "billing_follow_up", "missing_documents", "admin_follow_up"];

export const TaskFormDialog = ({ open, onOpenChange, task, defaults, onSaved }) => {
  const { user } = useAuth();
  const isManager = MANAGER_ROLES.includes(user.role);
  const isEdit = Boolean(task?.id);
  const restricted = isEdit && !isManager; // accountant/staff: status + notes only
  const [form, setForm] = useState(EMPTY);
  const [users, setUsers] = useState([]);
  const [contacts, setContacts] = useState([]);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (open) {
      setForm(task ? { ...EMPTY, ...task, due_date: task.due_date || "" } : { ...EMPTY, ...(defaults || {}) });
      api.get("/users").then((r) => setUsers(r.data.filter((u) => u.role !== "super_admin")));
      api.get("/contacts", { params: { limit: 100 } }).then((r) => setContacts(r.data.items));
    }
  }, [open, task, defaults]);

  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));
  const setSel = (key) => (v) => setForm((f) => ({ ...f, [key]: v === "none" ? null : v }));

  const submit = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      if (isEdit) {
        const payload = restricted
          ? { status: form.status, internal_notes: form.internal_notes || null }
          : {
              title: form.title, description: form.description || null,
              assigned_to: form.assigned_to, contact_id: form.contact_id,
              due_date: form.due_date || null, priority: form.priority,
              status: form.status, tags: form.tags, internal_notes: form.internal_notes || null,
              escalation_type: form.escalation_type,
            };
        await api.patch(`/tasks/${task.id}`, payload);
        toast.success("Task updated");
      } else {
        await api.post("/tasks", {
          ...form,
          description: form.description || null,
          due_date: form.due_date || null,
          internal_notes: form.internal_notes || null,
        });
        toast.success("Task created");
      }
      onOpenChange(false);
      onSaved?.();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Failed to save task");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] max-w-lg overflow-y-auto border-white/10 bg-[#141416] text-zinc-200">
        <DialogHeader>
          <DialogTitle className="font-heading text-lg font-medium tracking-tight">
            {isEdit ? "Edit task" : "New task"}
          </DialogTitle>
          <DialogDescription className="text-xs text-zinc-500">
            {restricted ? "You can update status and notes on your assigned tasks." : "Tasks route work from calls to your team."}
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="space-y-4" data-testid="task-form">
          <div>
            <label className={labelCls}>Title</label>
            <input data-testid="task-title-input" required disabled={restricted} className={inputCls} value={form.title} onChange={set("title")} />
          </div>
          <div>
            <label className={labelCls}>Description</label>
            <textarea
              data-testid="task-description-input"
              rows={2} disabled={restricted}
              className="w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-200 focus:border-zinc-400 focus:outline-none disabled:opacity-50"
              value={form.description || ""} onChange={set("description")}
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className={labelCls}>Assignee</label>
              <Select value={form.assigned_to || "none"} onValueChange={setSel("assigned_to")} disabled={restricted}>
                <SelectTrigger data-testid="task-assignee-select" className={selectCls}><SelectValue /></SelectTrigger>
                <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                  <SelectItem value="none">Unassigned</SelectItem>
                  {users.map((u) => (
                    <SelectItem key={u.id} value={u.id}>{u.name}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div>
              <label className={labelCls}>Contact</label>
              <Select value={form.contact_id || "none"} onValueChange={setSel("contact_id")} disabled={restricted}>
                <SelectTrigger data-testid="task-contact-select" className={selectCls}><SelectValue /></SelectTrigger>
                <SelectContent className="max-h-60 border-white/10 bg-[#1C1C1F] text-zinc-200">
                  <SelectItem value="none">None</SelectItem>
                  {contacts.map((c) => (
                    <SelectItem key={c.id} value={c.id}>
                      {`${c.first_name || ""} ${c.last_name || ""}`.trim() || c.business_name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className={labelCls}>Due date</label>
              <input data-testid="task-due-date-input" type="date" disabled={restricted} className={inputCls} value={form.due_date || ""} onChange={set("due_date")} />
            </div>
            <div>
              <label className={labelCls}>Priority</label>
              <Select value={form.priority} onValueChange={setSel("priority")} disabled={restricted}>
                <SelectTrigger data-testid="task-priority-select" className={selectCls}><SelectValue /></SelectTrigger>
                <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                  {["urgent", "high", "normal", "low"].map((v) => (
                    <SelectItem key={v} value={v}>{v}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div>
              <label className={labelCls}>Status</label>
              <Select value={form.status} onValueChange={setSel("status")}>
                <SelectTrigger data-testid="task-status-select" className={selectCls}><SelectValue /></SelectTrigger>
                <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                  {STATUSES.map((v) => (
                    <SelectItem key={v} value={v}>{v.replace(/_/g, " ")}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>
          <div>
            <label className={labelCls}>Escalation type</label>
            <Select value={form.escalation_type || "none"} onValueChange={setSel("escalation_type")} disabled={restricted}>
              <SelectTrigger data-testid="task-escalation-select" className={selectCls}><SelectValue /></SelectTrigger>
              <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                <SelectItem value="none">None</SelectItem>
                {ESCALATION_TYPES.map((v) => (
                  <SelectItem key={v} value={v}>{v.replace(/_/g, " ")}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div>
            <label className={labelCls}>Internal notes</label>
            <textarea
              data-testid="task-notes-input"
              rows={2}
              className="w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-200 focus:border-zinc-400 focus:outline-none"
              value={form.internal_notes || ""} onChange={set("internal_notes")}
            />
          </div>
          <DialogFooter>
            <button type="button" onClick={() => onOpenChange(false)}
              className="h-9 rounded-md border border-white/10 px-4 text-sm text-zinc-300 transition-colors duration-150 hover:bg-white/5">
              Cancel
            </button>
            <button
              data-testid="task-form-submit-button"
              type="submit" disabled={saving}
              className="h-9 rounded-md bg-zinc-50 px-4 text-sm font-medium text-zinc-950 transition-colors duration-150 hover:bg-white disabled:opacity-60"
            >
              {saving ? "Saving…" : isEdit ? "Save changes" : "Create task"}
            </button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
};
