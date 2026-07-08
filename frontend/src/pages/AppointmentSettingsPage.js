import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowLeft, Plus, PencilSimple, Trash, GoogleLogo, MicrosoftOutlookLogo,
} from "@phosphor-icons/react";
import { toast } from "sonner";
import api, { formatApiError } from "../lib/api";
import { useAuth, ADMIN_ROLES } from "../context/AuthContext";
import { Chip } from "../components/CallBadges";
import { LOCATION_LABELS } from "../components/AppointmentBadges";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription,
} from "../components/ui/dialog";
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent,
  AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle,
} from "../components/ui/alert-dialog";

const COLORS = ["#10B981", "#3B82F6", "#F59E0B", "#8B5CF6", "#EC4899", "#14B8A6", "#EF4444", "#64748B"];
const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const inputCls =
  "h-9 w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 text-sm text-zinc-200 focus:border-zinc-400 focus:outline-none";
const labelCls = "mb-1 block text-xs font-medium uppercase tracking-[0.12em] text-zinc-500";
const thCls = "px-4 py-2.5 text-left text-[10px] font-medium uppercase tracking-[0.15em] text-zinc-600";

function TypeFormDialog({ open, onOpenChange, type, onSaved }) {
  const [form, setForm] = useState({});
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (open) {
      setForm(type ? { ...type } : {
        name: "", duration_minutes: 45, buffer_before_minutes: 0, buffer_after_minutes: 0,
        color: COLORS[0], location_options: ["phone"], description: "", active: true,
      });
    }
  }, [open, type]);

  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }));
  const toggleLocation = (l) =>
    set("location_options", form.location_options?.includes(l)
      ? form.location_options.filter((x) => x !== l)
      : [...(form.location_options || []), l]);

  const submit = async () => {
    if (!form.name?.trim()) return toast.error("Name is required");
    if (!form.location_options?.length) return toast.error("Pick at least one location option");
    setSaving(true);
    const payload = {
      name: form.name.trim(),
      duration_minutes: parseInt(form.duration_minutes, 10) || 30,
      buffer_before_minutes: parseInt(form.buffer_before_minutes, 10) || 0,
      buffer_after_minutes: parseInt(form.buffer_after_minutes, 10) || 0,
      color: form.color,
      location_options: form.location_options,
      description: form.description?.trim() || null,
      active: form.active !== false,
    };
    try {
      if (type) await api.put(`/appointment-types/${type.id}`, payload);
      else await api.post("/appointment-types", payload);
      toast.success(type ? "Type updated" : "Type created");
      onSaved();
      onOpenChange(false);
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Save failed");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-md border-white/10 bg-[#141416] text-zinc-200" data-testid="type-form-dialog">
        <DialogHeader>
          <DialogTitle className="font-heading text-lg font-medium tracking-tight">{type ? "Edit appointment type" : "New appointment type"}</DialogTitle>
          <DialogDescription className="text-xs text-zinc-500">Durations and buffers drive the 15-minute slot engine.</DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          <div>
            <label className={labelCls}>Name</label>
            <input data-testid="type-name-input" className={inputCls} value={form.name || ""} onChange={(e) => set("name", e.target.value)} placeholder="e.g. Tax Return Appointment" />
          </div>
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className={labelCls}>Duration (min)</label>
              <input data-testid="type-duration-input" type="number" min={5} className={inputCls} value={form.duration_minutes ?? ""} onChange={(e) => set("duration_minutes", e.target.value)} />
            </div>
            <div>
              <label className={labelCls}>Buffer before</label>
              <input data-testid="type-buffer-before-input" type="number" min={0} className={inputCls} value={form.buffer_before_minutes ?? ""} onChange={(e) => set("buffer_before_minutes", e.target.value)} />
            </div>
            <div>
              <label className={labelCls}>Buffer after</label>
              <input data-testid="type-buffer-after-input" type="number" min={0} className={inputCls} value={form.buffer_after_minutes ?? ""} onChange={(e) => set("buffer_after_minutes", e.target.value)} />
            </div>
          </div>
          <div>
            <label className={labelCls}>Colour</label>
            <div className="flex gap-2">
              {COLORS.map((c) => (
                <button key={c} data-testid={`type-color-${c.slice(1)}`} onClick={() => set("color", c)}
                  className={`h-7 w-7 rounded-md border-2 transition-transform duration-150 hover:scale-110 ${form.color === c ? "border-white" : "border-transparent"}`}
                  style={{ backgroundColor: c }} />
              ))}
            </div>
          </div>
          <div>
            <label className={labelCls}>Location options</label>
            <div className="flex flex-wrap gap-2">
              {Object.entries(LOCATION_LABELS).map(([l, label]) => (
                <button key={l} data-testid={`type-location-${l}`} onClick={() => toggleLocation(l)}
                  className={`h-8 rounded-md border px-3 text-xs transition-colors duration-150 ${
                    form.location_options?.includes(l) ? "border-emerald-400/50 bg-emerald-400/10 text-emerald-400" : "border-white/10 text-zinc-400 hover:bg-white/5"
                  }`}>
                  {label}
                </button>
              ))}
            </div>
          </div>
          <div>
            <label className={labelCls}>Description (optional)</label>
            <input data-testid="type-description-input" className={inputCls} value={form.description || ""} onChange={(e) => set("description", e.target.value)} />
          </div>
          {type && (
            <button data-testid="type-active-toggle" onClick={() => set("active", form.active === false)}
              className={`h-8 rounded-md border px-3 text-xs transition-colors duration-150 ${
                form.active !== false ? "border-emerald-400/50 bg-emerald-400/10 text-emerald-400" : "border-white/10 text-zinc-500"
              }`}>
              {form.active !== false ? "Active — bookable" : "Inactive — hidden from booking"}
            </button>
          )}
          <div className="flex justify-end gap-2">
            <button onClick={() => onOpenChange(false)} className="h-9 rounded-md border border-white/10 px-4 text-sm text-zinc-300 transition-colors duration-150 hover:bg-white/5">Cancel</button>
            <button data-testid="type-save-button" onClick={submit} disabled={saving}
              className="h-9 rounded-md bg-zinc-50 px-4 text-sm font-medium text-zinc-950 transition-colors duration-150 hover:bg-white disabled:opacity-50">
              {saving ? "Saving…" : "Save type"}
            </button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}

export default function AppointmentSettingsPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const isAdmin = ADMIN_ROLES.includes(user.role);

  const [types, setTypes] = useState([]);
  const [availability, setAvailability] = useState([]);
  const [users, setUsers] = useState([]);
  const [blocks, setBlocks] = useState([]);
  const [practice, setPractice] = useState(null);
  const [connections, setConnections] = useState([]);
  const [formOpen, setFormOpen] = useState(false);
  const [editType, setEditType] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);

  const load = useCallback(() => {
    api.get("/appointment-types").then((r) => setTypes(r.data)).catch(() => {});
    api.get("/availability").then((r) => setAvailability(r.data)).catch(() => {});
    api.get("/users").then((r) => setUsers(r.data)).catch(() => {});
    api.get("/availability/blocks").then((r) => setBlocks(r.data)).catch(() => {});
    api.get("/practices/current").then((r) => setPractice(r.data)).catch(() => {});
    api.get("/calendar/connections").then((r) => setConnections(r.data)).catch(() => {});
  }, []);
  useEffect(() => { load(); }, [load]);

  const doDelete = async () => {
    try {
      const { data } = await api.delete(`/appointment-types/${deleteTarget.id}`);
      toast.success(data.deactivated ? "Type is in use — deactivated instead of deleted" : "Type deleted");
      load();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Delete failed");
    }
    setDeleteTarget(null);
  };

  const connect = async (provider) => {
    try {
      const { data } = await api.post(`/calendar/connections/${provider}/connect`);
      setConnections((cs) => cs.map((c) => (c.provider === provider ? data : c)));
      if (data.status === "not_connected") toast.info(data.message || "Integration coming soon");
      else toast.success("Connected");
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Connection failed");
    }
  };

  const holidays = practice?.settings?.public_holidays || [];
  const staffName = (id) => users.find((u) => u.id === id)?.name || "—";

  return (
    <div className="px-8 py-8" data-testid="appointment-settings-page">
      <button data-testid="appt-settings-back" onClick={() => navigate("/appointments")}
        className="flex items-center gap-1.5 text-xs text-zinc-500 transition-colors duration-150 hover:text-zinc-300">
        <ArrowLeft size={13} /> Back to appointments
      </button>
      <h1 className="mt-4 font-heading text-3xl font-medium tracking-tight">Appointment settings</h1>
      <p className="mt-1 text-sm text-zinc-500">Types, staff availability, holidays and calendar connections for {practice?.name || "the practice"}.</p>

      {/* Appointment types */}
      <div className="mt-8 flex items-center justify-between">
        <h2 className="font-heading text-lg font-medium tracking-tight">Appointment types</h2>
        {isAdmin && (
          <button data-testid="type-new-button" onClick={() => { setEditType(null); setFormOpen(true); }}
            className="flex h-8 items-center gap-1.5 rounded-md bg-emerald-500 px-3 text-xs font-medium text-zinc-950 transition-colors duration-150 hover:bg-emerald-400">
            <Plus size={13} weight="bold" /> New type
          </button>
        )}
      </div>
      <div className="mt-3 overflow-x-auto rounded-md border border-white/10 bg-[#141416]" data-testid="types-table">
        <table className="w-full min-w-[760px] text-sm">
          <thead>
            <tr className="border-b border-white/10">
              <th className={thCls}>Name</th><th className={thCls}>Duration</th><th className={thCls}>Buffers</th>
              <th className={thCls}>Locations</th><th className={thCls}>Status</th>{isAdmin && <th className={thCls} />}
            </tr>
          </thead>
          <tbody>
            {types.map((t) => (
              <tr key={t.id} data-testid={`type-row-${t.id}`} className="border-b border-white/5">
                <td className="px-4 py-3">
                  <span className="flex items-center gap-2 text-zinc-200">
                    <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ backgroundColor: t.color }} />
                    {t.name}
                  </span>
                  {t.description && <p className="mt-0.5 text-xs text-zinc-600">{t.description}</p>}
                </td>
                <td className="px-4 py-3 font-mono-data text-xs text-zinc-300">{t.duration_minutes} min</td>
                <td className="px-4 py-3 font-mono-data text-xs text-zinc-500">{t.buffer_before_minutes || 0} / {t.buffer_after_minutes || 0} min</td>
                <td className="px-4 py-3 text-xs text-zinc-400">{(t.location_options || []).map((l) => LOCATION_LABELS[l] || l).join(", ")}</td>
                <td className="px-4 py-3"><Chip tone={t.active ? "emerald" : "dim"}>{t.active ? "active" : "inactive"}</Chip></td>
                {isAdmin && (
                  <td className="px-4 py-3">
                    <div className="flex justify-end gap-1.5">
                      <button data-testid={`type-edit-${t.id}`} onClick={() => { setEditType(t); setFormOpen(true); }}
                        className="flex h-7 w-7 items-center justify-center rounded-md border border-white/10 text-zinc-400 transition-colors duration-150 hover:bg-white/5 hover:text-white"><PencilSimple size={13} /></button>
                      <button data-testid={`type-delete-${t.id}`} onClick={() => setDeleteTarget(t)}
                        className="flex h-7 w-7 items-center justify-center rounded-md border border-red-500/30 text-red-400 transition-colors duration-150 hover:bg-red-500/10"><Trash size={13} /></button>
                    </div>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Staff availability (read-only this phase) */}
      <h2 className="mt-10 font-heading text-lg font-medium tracking-tight">Staff availability</h2>
      <div className="mt-3 overflow-x-auto rounded-md border border-white/10 bg-[#141416]" data-testid="availability-grid">
        <table className="w-full min-w-[760px] text-sm">
          <thead>
            <tr className="border-b border-white/10">
              <th className={thCls}>Staff</th>
              {DAYS.map((d) => <th key={d} className={thCls}>{d}</th>)}
            </tr>
          </thead>
          <tbody>
            {availability.map((a) => {
              const u = users.find((x) => x.id === a.staff_id);
              return (
                <tr key={a.id} className="border-b border-white/5" data-testid={`availability-row-${a.staff_id}`}>
                  <td className="px-4 py-2.5">
                    <p className="text-zinc-200">{u?.name || "—"}</p>
                    <p className="text-[10px] text-zinc-600">{u?.title || u?.role?.replace(/_/g, " ")}</p>
                  </td>
                  {DAYS.map((_, i) => {
                    const w = (a.weekly || {})[String(i)] || [];
                    return (
                      <td key={i} className="px-3 py-2.5 font-mono-data text-[11px] text-zinc-400">
                        {w.length ? w.map((x) => `${x.start}–${x.end}`).join(", ") : <span className="text-zinc-700">—</span>}
                      </td>
                    );
                  })}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="mt-2 text-xs text-zinc-600">Read-only for now — the full availability editor arrives with the Settings phase. The slot engine already respects these hours.</p>

      {/* Blocks + holidays */}
      <div className="mt-10 grid gap-6 lg:grid-cols-2">
        <div>
          <h2 className="font-heading text-lg font-medium tracking-tight">Date-specific blocks</h2>
          <div className="mt-3 space-y-2" data-testid="blocks-list">
            {blocks.length === 0 ? (
              <p className="rounded-md border border-dashed border-white/10 px-4 py-6 text-center font-mono-data text-[10px] uppercase tracking-[0.15em] text-zinc-600">// no blocks</p>
            ) : blocks.map((b) => (
              <div key={b.id} className="rounded-md border border-white/10 bg-[#141416] px-4 py-3" data-testid={`block-${b.id}`}>
                <div className="flex items-center justify-between">
                  <p className="text-sm text-zinc-200">{staffName(b.staff_id)}</p>
                  <span className="font-mono-data text-[10px] text-amber-400">{b.date} · {b.start_time ? `${b.start_time}–${b.end_time}` : "All day"}</span>
                </div>
                {b.reason && <p className="mt-1 text-xs text-zinc-500">{b.reason}</p>}
              </div>
            ))}
          </div>
        </div>
        <div>
          <h2 className="font-heading text-lg font-medium tracking-tight">Public holidays</h2>
          <div className="mt-3 space-y-2" data-testid="holiday-list">
            {holidays.length === 0 ? (
              <p className="rounded-md border border-dashed border-white/10 px-4 py-6 text-center font-mono-data text-[10px] uppercase tracking-[0.15em] text-zinc-600">// none configured</p>
            ) : holidays.map((h) => (
              <div key={h.date} className="flex items-center justify-between rounded-md border border-white/10 bg-[#141416] px-4 py-3" data-testid={`holiday-item-${h.date}`}>
                <p className="text-sm text-zinc-200">{h.name}</p>
                <span className="font-mono-data text-[10px] text-red-400">{h.date}</span>
              </div>
            ))}
          </div>
          <p className="mt-2 text-xs text-zinc-600">The practice is closed on these dates — no slots are offered.</p>
        </div>
      </div>

      {/* Calendar connections (MOCKED placeholders) */}
      <h2 className="mt-10 font-heading text-lg font-medium tracking-tight">My calendar connections</h2>
      <div className="mt-3 grid gap-4 sm:grid-cols-2 lg:max-w-2xl">
        {connections.map((c) => {
          const Icon = c.provider === "google" ? GoogleLogo : MicrosoftOutlookLogo;
          return (
            <div key={c.provider} className="rounded-md border border-white/10 bg-[#141416] p-5" data-testid={`calendar-card-${c.provider}`}>
              <div className="flex items-center gap-3">
                <Icon size={22} className="text-zinc-300" />
                <div className="min-w-0">
                  <p className="text-sm text-zinc-200">{c.provider === "google" ? "Google Calendar" : "Outlook Calendar"}</p>
                  <p className="font-mono-data text-[10px] uppercase tracking-[0.1em] text-zinc-500">{(c.status || "").replace(/_/g, " ")}</p>
                </div>
                <span className="ml-auto"><Chip tone="dim">coming soon</Chip></span>
              </div>
              {c.message && <p className="mt-3 text-xs text-amber-400/80">{c.message}</p>}
              <button data-testid={`calendar-connect-${c.provider}`} onClick={() => connect(c.provider)}
                className="mt-4 h-8 w-full rounded-md border border-white/10 text-xs text-zinc-300 transition-colors duration-150 hover:bg-white/5">
                Connect
              </button>
            </div>
          );
        })}
      </div>
      <p className="mt-2 text-xs text-zinc-600">Your appointments live on the built-in Practice Suite calendar. Two-way sync arrives with the Integrations phase.</p>

      <TypeFormDialog open={formOpen} onOpenChange={setFormOpen} type={editType} onSaved={load} />

      <AlertDialog open={!!deleteTarget} onOpenChange={(v) => !v && setDeleteTarget(null)}>
        <AlertDialogContent className="border-white/10 bg-[#141416] text-zinc-200">
          <AlertDialogHeader>
            <AlertDialogTitle className="font-heading">Delete "{deleteTarget?.name}"?</AlertDialogTitle>
            <AlertDialogDescription className="text-zinc-500">
              If any appointments use this type it will be deactivated instead of deleted.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel className="border-white/10 bg-transparent text-zinc-300 hover:bg-white/5 hover:text-white">Keep it</AlertDialogCancel>
            <AlertDialogAction data-testid="type-delete-confirm-button" onClick={doDelete} className="bg-red-500 text-white hover:bg-red-600">Delete</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
