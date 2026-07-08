import { useCallback, useEffect, useState } from "react";
import { Plus, PencilSimple } from "@phosphor-icons/react";
import { toast } from "sonner";
import api, { formatApiError } from "../../lib/api";
import { useAuth, ROLE_LABELS } from "../../context/AuthContext";
import { Chip } from "../CallBadges";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from "../ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "../ui/select";
import { Switch } from "../ui/switch";
import { inputCls, labelCls, selectCls, cardCls } from "./ProfileTab";

const ASSIGNABLE_ROLES = ["practice_admin", "reception_manager", "accountant", "staff"];
const EMPTY = { email: "", password: "", name: "", role: "staff", title: "" };

export const UsersTab = () => {
  const { user: me } = useAuth();
  const [users, setUsers] = useState([]);
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState(null); // null=create
  const [form, setForm] = useState(EMPTY);
  const [saving, setSaving] = useState(false);

  const load = useCallback(() => {
    api.get("/users").then((r) => setUsers(r.data.filter((u) => u.role !== "super_admin"))).catch(() => {});
  }, []);
  useEffect(() => { load(); }, [load]);

  const startCreate = () => { setEditing(null); setForm(EMPTY); setOpen(true); };
  const startEdit = (u) => { setEditing(u); setForm({ ...EMPTY, ...u, password: "" }); setOpen(true); };

  const submit = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      if (editing) {
        const payload = { name: form.name, role: form.role, title: form.title || null };
        if (form.password) payload.password = form.password;
        await api.put(`/users/${editing.id}`, payload);
        toast.success("User updated");
      } else {
        await api.post("/users", { email: form.email, password: form.password, name: form.name,
          role: form.role, title: form.title || null });
        toast.success("User created");
      }
      setOpen(false);
      load();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Save failed");
    } finally {
      setSaving(false);
    }
  };

  const toggleActive = async (u, active) => {
    try {
      await api.put(`/users/${u.id}`, { active });
      toast.success(active ? `${u.name} reactivated` : `${u.name} deactivated`);
      load();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Update failed");
    }
  };

  return (
    <div className="space-y-4" data-testid="settings-users-tab">
      <div className="flex justify-end">
        <button data-testid="users-new-button" onClick={startCreate}
          className="flex h-9 items-center gap-2 rounded-md bg-emerald-500 px-4 text-sm font-medium text-zinc-950 transition-colors duration-150 hover:bg-emerald-400">
          <Plus size={14} weight="bold" /> New user
        </button>
      </div>
      <div className={`${cardCls} p-0`}>
        <table className="w-full text-sm" data-testid="users-table">
          <thead>
            <tr className="border-b border-white/10">
              {["Name", "Email", "Role", "Title", "Active", ""].map((h, i) => (
                <th key={i} className="px-4 py-2.5 text-left text-[10px] font-medium uppercase tracking-[0.15em] text-zinc-600">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.id} data-testid={`user-row-${u.id}`} className="border-b border-white/5">
                <td className="px-4 py-2.5 text-zinc-200">{u.name}{u.id === me.id && <span className="ml-2 text-[10px] text-zinc-600">(you)</span>}</td>
                <td className="px-4 py-2.5 text-xs text-zinc-400">{u.email}</td>
                <td className="px-4 py-2.5"><Chip tone="zinc">{ROLE_LABELS[u.role] || u.role}</Chip></td>
                <td className="px-4 py-2.5 text-xs text-zinc-500">{u.title || "—"}</td>
                <td className="px-4 py-2.5">
                  <Switch data-testid={`user-active-toggle-${u.id}`} checked={u.active !== false}
                    disabled={u.id === me.id}
                    onCheckedChange={(c) => toggleActive(u, c)} className="data-[state=checked]:bg-emerald-500" />
                </td>
                <td className="px-4 py-2.5">
                  <button data-testid={`user-edit-${u.id}`} onClick={() => startEdit(u)}
                    className="text-zinc-500 transition-colors duration-150 hover:text-zinc-200"><PencilSimple size={14} /></button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-md border-white/10 bg-[#141416] text-zinc-200">
          <DialogHeader>
            <DialogTitle className="font-heading text-lg font-medium tracking-tight">{editing ? "Edit user" : "New user"}</DialogTitle>
            <DialogDescription className="text-xs text-zinc-500">
              {editing ? "Leave the password blank to keep it unchanged." : "The user signs in with this email and password."}
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={submit} className="space-y-3" data-testid="user-form">
            {!editing && (
              <div>
                <label className={labelCls}>Email</label>
                <input data-testid="user-email-input" type="email" required className={inputCls}
                  value={form.email} onChange={(e) => setForm((f) => ({ ...f, email: e.target.value }))} />
              </div>
            )}
            <div>
              <label className={labelCls}>Full name</label>
              <input data-testid="user-name-input" required className={inputCls}
                value={form.name} onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))} />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className={labelCls}>Role</label>
                <Select value={form.role} onValueChange={(v) => setForm((f) => ({ ...f, role: v }))}>
                  <SelectTrigger data-testid="user-role-select" className={selectCls}><SelectValue /></SelectTrigger>
                  <SelectContent className="border-white/10 bg-[#1C1C1F] text-zinc-200">
                    {ASSIGNABLE_ROLES.map((r) => <SelectItem key={r} value={r}>{ROLE_LABELS[r] || r}</SelectItem>)}
                  </SelectContent>
                </Select>
              </div>
              <div>
                <label className={labelCls}>Title</label>
                <input data-testid="user-title-input" className={inputCls} placeholder="e.g. Senior Accountant"
                  value={form.title || ""} onChange={(e) => setForm((f) => ({ ...f, title: e.target.value }))} />
              </div>
            </div>
            <div>
              <label className={labelCls}>{editing ? "New password (optional)" : "Password"}</label>
              <input data-testid="user-password-input" type="password" minLength={8} required={!editing} className={inputCls}
                value={form.password} onChange={(e) => setForm((f) => ({ ...f, password: e.target.value }))} />
            </div>
            <DialogFooter>
              <button type="button" onClick={() => setOpen(false)}
                className="h-9 rounded-md border border-white/10 px-4 text-sm text-zinc-300 transition-colors duration-150 hover:bg-white/5">Cancel</button>
              <button data-testid="user-form-submit" type="submit" disabled={saving}
                className="h-9 rounded-md bg-emerald-500 px-4 text-sm font-medium text-zinc-950 transition-colors duration-150 hover:bg-emerald-400 disabled:opacity-60">
                {saving ? "Saving…" : editing ? "Save changes" : "Create user"}
              </button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
};
